import asyncio
import json
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.ratelimit import limiter
from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.services.live import broker

router = APIRouter(prefix="/api/live", tags=["live"])

TICKET_SECONDS = 60
PING_SECONDS = 20


def make_ticket(user_id: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(seconds=TICKET_SECONDS)
    return jwt.encode({"sub": user_id, "exp": exp, "typ": "live"}, get_settings().jwt_secret, algorithm="HS256")


def read_ticket(ticket: str) -> str | None:
    try:
        p = jwt.decode(ticket, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return p.get("sub") if p.get("typ") == "live" else None


@router.post("/ticket")
def ticket(user: User = Depends(get_current_user)):
    """A one-minute ticket to open the event stream (EventSource cannot send an Authorization header)."""
    return {"ticket": make_ticket(user.id), "expires_in": TICKET_SECONDS}


@router.get("/stream")
async def stream(request: Request, ticket: str = Query(..., min_length=10)):
    user_id = read_ticket(ticket)
    if not user_id:
        raise APIError(401, "invalid_ticket", "Live updates need a fresh ticket.")
    sub = broker.subscribe(user_id)

    async def events():
        try:
            yield "event: ready\ndata: {}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(sub.queue.get(), timeout=PING_SECONDS)
                    yield f"data: {json.dumps(ev)}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            broker.unsubscribe(sub)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class TypingIn(BaseModel):
    username: str = Field(min_length=1, max_length=24)


@router.post("/typing", status_code=204)
def typing(body: TypingIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.routers.messages import _is_close
    from app.routers.social import _by_username

    limiter.check(f"typing:{user.id}", limit=60, window_seconds=60)
    other = _by_username(db, body.username)
    if _is_close(db, user.id, other.id):  # only people who can message each other
        broker.publish(other.id, {"type": "typing", "from": user.username})


@router.get("/presence")
def presence(usernames: str = Query("", max_length=1000), user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    """Online status, only for close friends (people you can message)."""
    from sqlalchemy import select

    from app.routers.messages import _is_close

    names = [n for n in usernames.split(",") if n][:50]
    if not names:
        return {"online": {}}
    rows = db.scalars(select(User).where(User.username.in_(names))).all()
    return {"online": {u.username: broker.online(u.id) for u in rows if _is_close(db, user.id, u.id)}}
