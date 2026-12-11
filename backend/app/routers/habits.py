from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.db import get_db
from app.deps import get_current_user
from app.models import HabitLog, User
from app.services import gamification as game
from app.services import habits as habit_svc

router = APIRouter(prefix="/api/habits", tags=["habits"])


class LogIn(BaseModel):
    kind: Literal["water", "sleep", "exercise", "caffeine", "steps"]
    value: float = Field(ge=0)
    label: str | None = Field(None, max_length=40)
    day: str | None = Field(None, description="YYYY-MM-DD, today or up to 7 days back")


class GoalsIn(BaseModel):
    water: int | None = Field(None, ge=1000, le=4000)
    exercise: int | None = Field(None, ge=10, le=120)
    steps: int | None = Field(None, ge=2000, le=20000)


@router.get("/today")
def today(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return habit_svc.today_summary(db, user)


@router.get("")
def trends(days: int = Query(30, ge=7, le=365), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return habit_svc.series(db, user, days)


@router.post("", status_code=201)
def log_habit(body: LogIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"habit:{user.id}", limit=120, window_seconds=3600)
    spec = habit_svc.KINDS[body.kind]
    if body.value > spec["max_log"]:
        raise APIError(422, "value_too_large", f"That is more than one entry can hold ({spec['max_log']} {spec['unit']}).")
    if body.value == 0 and body.kind != "caffeine":
        raise APIError(422, "value_zero", "Enter an amount above zero.")
    try:
        day = habit_svc.parse_day(user, body.day)
    except ValueError as exc:
        raise APIError(422, "bad_day", str(exc)) from exc
    db.add(HabitLog(user_id=user.id, kind=body.kind, value=body.value, label=body.label, day=day))
    db.flush()
    gained = game.recompute_habit_day(db, user, day)
    db.commit()
    return {**habit_svc.today_summary(db, user), "xp_gained": gained}


@router.delete("/{log_id}")
def delete_log(log_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(HabitLog, log_id)
    if not row or row.user_id != user.id:
        raise not_found("Habit entry")
    day = row.day
    db.delete(row)
    db.flush()
    game.recompute_habit_day(db, user, day)
    db.commit()
    return habit_svc.today_summary(db, user)


@router.put("/goals")
def set_goals(body: GoalsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.habit_goals = {**(user.habit_goals or {}), **body.model_dump(exclude_none=True)}
    db.flush()
    game.recompute_habit_day(db, user, habit_svc.local_today(user).isoformat())
    db.commit()
    return habit_svc.goals(user)
