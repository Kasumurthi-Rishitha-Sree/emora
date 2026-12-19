from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.security import verify_password
from app.core.timeutil import iso, valid_timezone
from app.db import get_db
from app.deps import get_current_user
from app.models import (
    AssessmentSession,
    AuditLog,
    CheckIn,
    CloseFriendship,
    CirclePost,
    ConnectionAction,
    ListenerMessage,
    MeetupRsvp,
    ScreeningResult,
    DirectMessage,
    Conversation,
    EmergencyEvent,
    Follow,
    HabitLog,
    InterventionInteraction,
    JournalEntry,
    StressAssessment,
    TrustedContact,
    User,
    UserBadge,
    WellbeingAlert,
    XPEvent,
)
from app.routers.auth import UserOut, user_out
from app.services.audit import audit

router = APIRouter(prefix="/api/users", tags=["users"])


class PreferencesIn(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=80)
    timezone: str | None = None
    ai_context_enabled: bool | None = None
    nudges_enabled: bool | None = None
    max_nudges_per_day: int | None = Field(None, ge=0, le=10)
    quiet_hours_start: int | None = Field(None, ge=0, le=23)
    quiet_hours_end: int | None = Field(None, ge=0, le=23)
    sos_message: str | None = Field(None, max_length=500)
    language: Literal["en", "te", "hi"] | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        if v is not None and not valid_timezone(v):
            raise ValueError("Unknown timezone")
        return v


class DeleteAccountIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


@router.patch("/me", response_model=UserOut)
def update_me(body: PreferencesIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    if "display_name" in data and data["display_name"] is not None:
        data["display_name"] = data["display_name"].strip()
    for k, v in data.items():
        if v is None and k != "sos_message":
            continue
        setattr(user, k, v)
    audit(db, user.id, "preferences_updated", fields=sorted(data.keys()))
    db.commit()
    return user_out(user)


@router.get("/me/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything EMORA stores about the user, as JSON."""

    def rows(model, order):
        return list(db.scalars(select(model).where(model.user_id == user.id).order_by(order)))

    journals = []
    for e in rows(JournalEntry, JournalEntry.created_at):
        journals.append({
            "id": e.id, "title": e.title, "content": e.content, "status": e.status,
            "created_at": iso(e.created_at), "updated_at": iso(e.updated_at),
            "analyses": [
                {"id": a.id, "status": a.status, "model": a.model, "prompt_version": a.prompt_version,
                 "result": a.result, "created_at": iso(a.created_at),
                 "corrections": [{"verdict": c.verdict, "primary_emotion": c.primary_emotion,
                                  "secondary_emotions": c.secondary_emotions, "note": c.note,
                                  "created_at": iso(c.created_at)} for c in a.corrections]}
                for a in e.analyses
            ],
        })
    conversations = [
        {"id": c.id, "title": c.title, "created_at": iso(c.created_at),
         "messages": [{"role": m.role, "content": m.content, "status": m.status, "created_at": iso(m.created_at)}
                      for m in c.messages]}
        for c in rows(Conversation, Conversation.created_at)
    ]
    data = {
        "user": user_out(user).model_dump(),
        "journal_entries": journals,
        "checkins": [{"emotions": c.emotions, "intensity": c.intensity, "note": c.note, "created_at": iso(c.created_at)}
                     for c in rows(CheckIn, CheckIn.created_at)],
        "conversations": conversations,
        "assessments": [
            {"id": s.id, "status": s.status, "assessment_version": s.assessment_version,
             "consolidated": s.consolidated, "started_at": iso(s.started_at), "completed_at": iso(s.completed_at),
             "modalities": [{"modality": p.modality, "status": p.status, "probabilities": p.probabilities,
                             "confidence": p.confidence, "transcript": p.transcript, "model_version": p.model_version,
                             "created_at": iso(p.created_at)} for p in s.predictions]}
            for s in rows(AssessmentSession, AssessmentSession.started_at)
        ],
        "stress_assessments": [{"model_version": s.model_version, "output": s.output, "created_at": iso(s.created_at)}
                               for s in rows(StressAssessment, StressAssessment.created_at)],
        "interventions": [{"activity_id": i.activity_id, "action": i.action, "source": i.source,
                           "reason": i.reason, "created_at": iso(i.created_at)}
                          for i in rows(InterventionInteraction, InterventionInteraction.created_at)],
        "screening_results": [{"kind": r.kind, "answers": r.answers, "score": r.score, "severity": r.severity,
                               "created_at": iso(r.created_at)} for r in rows(ScreeningResult, ScreeningResult.created_at)],
        "circle_posts": [{"circle_id": p.circle_id, "body": p.body, "status": p.status, "created_at": iso(p.created_at)}
                         for p in rows(CirclePost, CirclePost.created_at)],
        "meetup_rsvps": [{"meetup_id": r.meetup_id, "status": r.status, "checked_in_at": iso(r.checked_in_at),
                          "home_safe_at": iso(r.home_safe_at)} for r in rows(MeetupRsvp, MeetupRsvp.created_at)],
        "listener_messages_sent": [{"chat_id": m.chat_id, "body": m.body, "created_at": iso(m.created_at)}
                                   for m in db.scalars(select(ListenerMessage).where(ListenerMessage.sender_id == user.id)
                                                       .order_by(ListenerMessage.created_at))],
        "connection_actions": [{"kind": a.kind, "step": a.step, "person": a.person, "created_at": iso(a.created_at)}
                               for a in rows(ConnectionAction, ConnectionAction.created_at)],
        "trusted_contacts": [{"name": c.name, "email": c.email, "relationship": c.relationship_label,
                              "priority": c.priority, "notify_enabled": c.notify_enabled,
                              "verification_status": c.verification_status}
                             for c in rows(TrustedContact, TrustedContact.priority)],
        "emergency_events": [
            {"id": e.id, "status": e.status, "created_at": iso(e.created_at), "location_status": e.location_status,
             "notifications": [{"contact_email": a.contact_email, "kind": a.kind, "status": a.status,
                                "delivery_status": a.delivery_status, "attempts": a.attempt_count}
                               for a in e.attempts]}
            for e in rows(EmergencyEvent, EmergencyEvent.created_at)
        ],
        "community": {
            "username": user.username, "bio": user.bio, "habit_audience": user.habit_audience,
            "mood_for_close": user.mood_for_close, "leaderboard_opt_in": user.leaderboard_opt_in,
            "following": [{"user_id": f.followee_id, "status": f.status} for f in db.scalars(
                select(Follow).where(Follow.follower_id == user.id))],
            "followers": [{"user_id": f.follower_id, "status": f.status} for f in db.scalars(
                select(Follow).where(Follow.followee_id == user.id))],
            "close_friends": [{"user_id": c.user_b if c.user_a == user.id else c.user_a, "status": c.status}
                              for c in db.scalars(select(CloseFriendship).where(
                                  (CloseFriendship.user_a == user.id) | (CloseFriendship.user_b == user.id)))],
        },
        "messages": [{"with": m.recipient_id if m.sender_id == user.id else m.sender_id,
                      "sent_by_you": m.sender_id == user.id, "body": m.body, "at": iso(m.created_at)}
                     for m in db.scalars(select(DirectMessage).where(
                         (DirectMessage.sender_id == user.id) | (DirectMessage.recipient_id == user.id))
                         .order_by(DirectMessage.created_at))],
        "habits": [{"kind": h.kind, "value": h.value, "label": h.label, "day": h.day, "created_at": iso(h.created_at)}
                   for h in rows(HabitLog, HabitLog.created_at)],
        "xp": [{"source": x.source, "amount": x.amount, "day": x.day} for x in rows(XPEvent, XPEvent.created_at)],
        "badges": [{"badge": b.badge, "earned_at": iso(b.earned_at)} for b in rows(UserBadge, UserBadge.earned_at)],
    }
    audit(db, user.id, "data_exported")
    db.commit()
    return data


@router.delete("/me", status_code=204)
def delete_account(body: DeleteAccountIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.password, user.password_hash):
        raise APIError(403, "invalid_password", "Password is incorrect.")
    uid = user.id
    # Child tables cascade via FK; ORM delete keeps it portable across SQLite/Postgres.
    for model in (JournalEntry, CheckIn, Conversation, AssessmentSession, StressAssessment,
                  InterventionInteraction, EmergencyEvent, TrustedContact):
        for obj in db.scalars(select(model).where(model.user_id == uid)):
            db.delete(obj)
    db.execute(delete(DirectMessage).where((DirectMessage.sender_id == uid) | (DirectMessage.recipient_id == uid)))
    db.execute(delete(CloseFriendship).where((CloseFriendship.user_a == uid) | (CloseFriendship.user_b == uid)))
    for model in (HabitLog, XPEvent, UserBadge, WellbeingAlert):
        db.execute(delete(model).where(model.user_id == uid))
    db.execute(delete(Follow).where((Follow.follower_id == uid) | (Follow.followee_id == uid)))
    db.execute(delete(AuditLog).where(AuditLog.user_id == uid))
    db.delete(user)
    db.add(AuditLog(user_id=None, action="account_deleted", detail=None))
    db.commit()
