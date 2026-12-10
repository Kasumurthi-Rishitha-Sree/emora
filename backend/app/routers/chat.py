from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.models import ChatMessage, Conversation, User, utcnow
from app.services.companion import build_context_block, build_system, history_contents, suggested_actions
from app.services.gemini import GeminiError, GeminiService, gemini_http_error, get_gemini_service
from app.services.safety import safety_payload, screen

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    mode: Literal["support", "listen"] = "support"
    use_context: bool | None = None


def _msg_out(m: ChatMessage) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "status": m.status,
            "safety_flag": m.safety_flag, "created_at": iso(m.created_at)}


def _get_conv(db: Session, user: User, conv_id: str) -> Conversation:
    c = db.get(Conversation, conv_id)
    if not c or c.user_id != user.id:
        raise not_found("Conversation")
    return c


@router.post("")
def send_message(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                 gemini: GeminiService = Depends(get_gemini_service)):
    text = body.message.strip()
    if not text:
        raise APIError(422, "empty_message", "Message is empty.")
    limiter.check(f"chat:{user.id}", limit=40, window_seconds=600)

    if body.conversation_id:
        conv = _get_conv(db, user, body.conversation_id)
    else:
        conv = Conversation(user_id=user.id, title=text[:60])
        db.add(conv)
        db.flush()

    flag = screen(text)
    user_msg = ChatMessage(conversation_id=conv.id, user_id=user.id, role="user", content=text, safety_flag=flag)
    db.add(user_msg)
    conv.updated_at = utcnow()
    db.commit()  # the user's words are saved before calling the AI
    db.refresh(conv)

    use_ctx = user.ai_context_enabled if body.use_context is None else (body.use_context and user.ai_context_enabled)
    context = build_context_block(db, user) if use_ctx else None
    system = build_system(user, body.mode, context, flag)
    contents = history_contents(conv.messages)
    safety = safety_payload(flag)
    try:
        reply, used_model = gemini.generate_text(system=system, contents=contents, temperature=0.85,
                                                 return_model=True)
    except GeminiError as exc:
        err = gemini_http_error(exc)
        err.details = {"conversation_id": conv.id, "user_message": _msg_out(user_msg), "safety": safety}
        raise err
    bot = ChatMessage(conversation_id=conv.id, user_id=user.id, role="assistant", content=reply, model=used_model)
    db.add(bot)
    db.commit()
    return {
        "conversation_id": conv.id,
        "user_message": _msg_out(user_msg),
        "assistant_message": _msg_out(bot),
        "safety": safety,
        "context_used": bool(context),
        "suggested_actions": suggested_actions(text, flag),
        "source": "ai_generated",
    }


@router.get("/conversations")
def list_conversations(limit: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    rows = db.scalars(select(Conversation).where(Conversation.user_id == user.id)
                      .order_by(Conversation.updated_at.desc()).limit(limit)).all()
    return {"items": [{"id": c.id, "title": c.title, "created_at": iso(c.created_at),
                       "updated_at": iso(c.updated_at)} for c in rows]}


@router.get("/conversations/{conv_id}")
def get_conversation(conv_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _get_conv(db, user, conv_id)
    return {"id": c.id, "title": c.title, "messages": [_msg_out(m) for m in c.messages]}


@router.delete("/conversations/{conv_id}", status_code=204)
def delete_conversation(conv_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_get_conv(db, user, conv_id))
    db.commit()
