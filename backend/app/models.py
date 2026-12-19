"""Database entities. Every user-owned record carries user_id and a timestamp."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false as sa_false,
    true as sa_true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


def _uid_fk() -> Mapped[str]:
    return mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    # preferences
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    ai_context_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    nudges_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    max_nudges_per_day: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    quiet_hours_start: Mapped[int] = mapped_column(Integer, default=22, nullable=False)  # local hour 0-23
    quiet_hours_end: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    sos_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # app and companion language: en | te | hi
    language: Mapped[str] = mapped_column(String(5), default="en", server_default="en", nullable=False)
    # community
    username: Mapped[str | None] = mapped_column(String(24), unique=True, index=True, nullable=True)
    bio: Mapped[str | None] = mapped_column(String(160), nullable=True)
    # who sees each habit: followers | close | private   (XP, level, streaks and badges are public)
    habit_audience: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    mood_for_close: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true(), nullable=False)
    leaderboard_opt_in: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true(), nullable=False)
    habit_goals: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class HabitLog(Base):
    """One logged amount: water (ml), sleep (hours), exercise (minutes), caffeine (mg), steps."""

    __tablename__ = "habit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    day: Mapped[str] = mapped_column(String(10), nullable=False)  # local date YYYY-MM-DD it counts for
    label: Mapped[str | None] = mapped_column(String(40), nullable=True)  # e.g. "coffee", "walk"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (Index("ix_habit_user_day", "user_id", "day"),)


class Follow(Base):
    """follower asks to follow followee; followee accepts."""

    __tablename__ = "follows"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    follower_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    followee_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)  # pending | accepted
    close: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false(), nullable=False)  # unused (see CloseFriendship)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("follower_id", "followee_id", name="uq_follow_pair"),)


class CloseFriendship(Base):
    """Mutual close friends: one person asks, the other accepts. Stored once per pair (user_a < user_b)."""

    __tablename__ = "close_friendships"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_a: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    user_b: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    requested_by: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)  # pending | accepted
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("user_a", "user_b", name="uq_close_pair"),)


class DirectMessage(Base):
    """A message between two close friends. Stored on the EMORA server (not end-to-end encrypted)."""

    __tablename__ = "direct_messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    sender_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recipient_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class XPEvent(Base):
    """XP ledger. `key` makes awards idempotent (e.g. checkin:2026-12-11)."""

    __tablename__ = "xp_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    key: Mapped[str] = mapped_column(String(80), nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    day: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_xp_user_key"), Index("ix_xp_user_day", "user_id", "day"))


class ConnectionAction(Base):
    """A step the person took towards another human (reach-out-v1): a message sent from a
    "Help me say it" draft, a courage-ladder step, or acting on a reconnect nudge. Self-reported."""

    __tablename__ = "connection_actions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # message | ladder | reconnect
    step: Mapped[int | None] = mapped_column(Integer, nullable=True)  # ladder step 1-5
    person: Mapped[str | None] = mapped_column(String(100), nullable=True)  # a name the user typed or picked
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (Index("ix_connection_user_time", "user_id", "created_at"),)


def _fk(table: str) -> Mapped[str]:
    return mapped_column(String(36), ForeignKey(f"{table}.id", ondelete="CASCADE"), index=True, nullable=False)


# ---- circles: small moderated groups (circles-v1) ---------------------------------------------
class Circle(Base):
    __tablename__ = "circles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    topic: Mapped[str] = mapped_column(String(24), nullable=False)
    language: Mapped[str] = mapped_column(String(5), default="en", nullable=False)
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by: Mapped[str] = _uid_fk()
    max_members: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CircleMember(Base):
    __tablename__ = "circle_members"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    circle_id: Mapped[str] = _fk("circles")
    user_id: Mapped[str] = _uid_fk()
    role: Mapped[str] = mapped_column(String(12), default="member", nullable=False)  # member | moderator
    alias: Mapped[str] = mapped_column(String(40), nullable=False)  # anonymous name inside the circle
    show_name: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("circle_id", "user_id", name="uq_circle_member"),)


class CirclePost(Base):
    __tablename__ = "circle_posts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    circle_id: Mapped[str] = _fk("circles")
    user_id: Mapped[str] = _uid_fk()
    body: Mapped[str] = mapped_column(String(1000), nullable=False)
    safety_flag: Mapped[str | None] = mapped_column(String(24), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="visible", nullable=False)  # visible | hidden
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CircleReport(Base):
    __tablename__ = "circle_reports"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    post_id: Mapped[str] = _fk("circle_posts")
    reporter_id: Mapped[str] = _uid_fk()
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("post_id", "reporter_id", name="uq_circle_report"),)


# ---- peer listeners (listeners-v1) --------------------------------------------------------------
class ListenerProfile(Base):
    __tablename__ = "listener_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True,
                                         nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="training", nullable=False)  # training | active | paused
    languages: Mapped[list | None] = mapped_column(JSON, nullable=True)
    topics: Mapped[list | None] = mapped_column(JSON, nullable=True)
    bio: Mapped[str | None] = mapped_column(String(200), nullable=True)
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ListenerChat(Base):
    __tablename__ = "listener_chats"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    seeker_id: Mapped[str] = _uid_fk()
    listener_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True,
                                             nullable=False)
    topic: Mapped[str | None] = mapped_column(String(24), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="open", nullable=False)  # open | ended
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ListenerMessage(Base):
    __tablename__ = "listener_messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    chat_id: Mapped[str] = _fk("listener_chats")
    sender_id: Mapped[str] = _uid_fk()
    body: Mapped[str] = mapped_column(String(2000), nullable=False)
    safety_flag: Mapped[str | None] = mapped_column(String(24), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ListenerRating(Base):
    __tablename__ = "listener_ratings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    chat_id: Mapped[str] = mapped_column(String(36), ForeignKey("listener_chats.id", ondelete="CASCADE"), unique=True,
                                         nullable=False)
    listener_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True,
                                             nullable=False)
    heard: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-5 "did you feel heard?"
    kind: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-5 "were they kind?"
    again: Mapped[bool] = mapped_column(Boolean, nullable=False)  # "would you talk to them again?"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ListenerReport(Base):
    __tablename__ = "listener_reports"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    chat_id: Mapped[str] = _fk("listener_chats")
    reporter_id: Mapped[str] = _uid_fk()
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---- safe group meetups (meetups-v1) ------------------------------------------------------------
class Meetup(Base):
    __tablename__ = "meetups"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    host_id: Mapped[str] = _uid_fk()
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    area: Mapped[str] = mapped_column(String(80), nullable=False)  # shown to everyone
    venue: Mapped[str] = mapped_column(String(120), nullable=False)  # exact place: host and accepted people only
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    min_people: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    max_people: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    women_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="open", nullable=False)  # open | cancelled | paused
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MeetupRsvp(Base):
    __tablename__ = "meetup_rsvps"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    meetup_id: Mapped[str] = _fk("meetups")
    user_id: Mapped[str] = _uid_fk()
    status: Mapped[str] = mapped_column(String(12), default="requested", nullable=False)  # requested|accepted|declined|cancelled
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    home_safe_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    overdue_alert_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("meetup_id", "user_id", name="uq_meetup_rsvp"),)


class MeetupReport(Base):
    __tablename__ = "meetup_reports"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    meetup_id: Mapped[str] = _fk("meetups")
    reporter_id: Mapped[str] = _uid_fk()
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# ---- standard screening questionnaires (screening-v1) -------------------------------------------
class ScreeningResult(Base):
    __tablename__ = "screening_results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    kind: Mapped[str] = mapped_column(String(8), nullable=False)  # phq9 | gad7
    answers: Mapped[list] = mapped_column(JSON, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class UserBadge(Base):
    __tablename__ = "user_badges"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    badge: Mapped[str] = mapped_column(String(32), nullable=False)
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "badge", name="uq_user_badge"),)


class JournalEntry(Base):
    __tablename__ = "journal_entries"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)  # draft | saved
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    analyses: Mapped[list["JournalAnalysis"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan", order_by="JournalAnalysis.created_at"
    )
    __table_args__ = (Index("ix_journal_user_created", "user_id", "created_at"),)


class JournalAnalysis(Base):
    """One AI interpretation of one version of an entry. Never overwritten."""

    __tablename__ = "journal_analyses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    entry_id: Mapped[str] = mapped_column(String(36), ForeignKey("journal_entries.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = _uid_fk()
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # completed | failed
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    entry: Mapped[JournalEntry] = relationship(back_populates="analyses")
    corrections: Mapped[list["EmotionCorrection"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", order_by="EmotionCorrection.created_at"
    )


class EmotionCorrection(Base):
    """User feedback on an analysis, stored separately from the AI prediction."""

    __tablename__ = "emotion_corrections"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    analysis_id: Mapped[str] = mapped_column(String(36), ForeignKey("journal_analyses.id", ondelete="CASCADE"), index=True)
    entry_id: Mapped[str] = mapped_column(String(36), ForeignKey("journal_entries.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = _uid_fk()
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)  # confirmed | corrected | inaccurate
    primary_emotion: Mapped[str | None] = mapped_column(String(40), nullable=True)
    secondary_emotions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    analysis: Mapped[JournalAnalysis] = relationship(back_populates="corrections")


class CheckIn(Base):
    __tablename__ = "checkins"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    emotions: Mapped[list] = mapped_column(JSON, nullable=False)
    intensity: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1..5
    note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (Index("ix_checkin_user_created", "user_id", "created_at"),)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    title: Mapped[str] = mapped_column(String(120), default="Conversation", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="ChatMessage.created_at"
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = _uid_fk()
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="ok", nullable=False)  # ok | failed
    safety_flag: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class AssessmentSession(Base):
    __tablename__ = "assessment_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)  # active | completed
    assessment_version: Mapped[str] = mapped_column(String(32), nullable=False)
    consolidated: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    predictions: Mapped[list["ModalityPrediction"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="ModalityPrediction.created_at"
    )


class ModalityPrediction(Base):
    __tablename__ = "modality_predictions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("assessment_sessions.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = _uid_fk()
    modality: Mapped[str] = mapped_column(String(16), nullable=False)  # face | voice | speech
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # ok | no_face | low_quality | unavailable | error
    probabilities: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(80), nullable=True)
    message: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    session: Mapped[AssessmentSession] = relationship(back_populates="predictions")


class StressAssessment(Base):
    """Results of Stress Evaluator V2. Only written when a real model produced a result."""

    __tablename__ = "stress_assessments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    output: Mapped[dict] = mapped_column(JSON, nullable=False)
    warnings: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class InterventionInteraction(Base):
    __tablename__ = "intervention_interactions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    activity_id: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False)  # nudge | wellness | chat
    action: Mapped[str] = mapped_column(String(16), nullable=False)  # shown | started | completed | dismissed | snoozed
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    snooze_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (Index("ix_intervention_user_created", "user_id", "created_at"),)


class TrustedContact(Base):
    __tablename__ = "trusted_contacts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    relationship_label: Mapped[str | None] = mapped_column("relationship", String(60), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    notify_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # per contact: gentle check-in when strain stays high (opt-in) / immediate crisis alert (on unless turned off)
    notify_on_strain: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false(), nullable=False)
    notify_on_crisis: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true(), nullable=False)
    # unverified -> pending (email sent) -> verified
    verification_status: Mapped[str] = mapped_column(String(16), default="unverified", nullable=False)
    verification_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    verification_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "email", name="uq_contact_user_email"),)


class WellbeingAlert(Base):
    """A message EMORA sent to trusted contacts outside SOS: a gentle strain check-in, or a crisis alert
    (manual one-tap, or automatic for contacts the user opted in). Stores no message content."""

    __tablename__ = "wellbeing_alerts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    kind: Mapped[str] = mapped_column(String(24), nullable=False)  # strain_checkin | crisis_manual | crisis_auto
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # sending | sent | partially_sent | failed
    recipients: Mapped[list | None] = mapped_column(JSON, nullable=True)  # [{contact_id, name, status, error}]
    trigger: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # e.g. {"flag": "suicide_plan"} or strain summary
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EmergencyEvent(Base):
    __tablename__ = "emergency_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = _uid_fk()
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # notifying | notified | partially_notified | failed | no_contacts | cancelled | resolved
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    location_status: Mapped[str] = mapped_column(String(16), default="not_provided", nullable=False)
    location_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    attempts: Mapped[list["NotificationAttempt"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", order_by="NotificationAttempt.created_at"
    )
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key", name="uq_event_idempotency"),)


class NotificationAttempt(Base):
    """One notification to one contact for one event (retries update attempt_count)."""

    __tablename__ = "notification_attempts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(String(36), ForeignKey("emergency_events.id", ondelete="CASCADE"), index=True)
    contact_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("trusted_contacts.id", ondelete="SET NULL"), nullable=True)
    contact_name: Mapped[str] = mapped_column(String(100), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), default="alert", nullable=False)  # alert | cancellation | resolved
    channel: Mapped[str] = mapped_column(String(16), default="email", nullable=False)
    # queued | sending | provider_accepted | failed | not_sent
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    # unknown | delivered | bounced (only set if the provider reports it)
    delivery_status: Mapped[str] = mapped_column(String(16), default="unknown", nullable=False)
    provider: Mapped[str | None] = mapped_column(String(24), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    event: Mapped[EmergencyEvent] = relationship(back_populates="attempts")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
