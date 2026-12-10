import logging

from sqlalchemy.orm import Session

from app.models import AuditLog

log = logging.getLogger("emora.audit")


def audit(db: Session, user_id: str | None, action: str, **detail) -> None:
    """Record a security-relevant action. Never pass private content (journal text, messages)."""
    db.add(AuditLog(user_id=user_id, action=action, detail=detail or None))
    log.info("audit action=%s user=%s", action, user_id)
