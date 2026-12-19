from datetime import datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.ratelimit import client_ip, limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.core.timeutil import iso, valid_timezone
from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.services.audit import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    timezone: str | None = None
    username: str | None = None

    @field_validator("username")
    @classmethod
    def _username(cls, v: str | None) -> str | None:
        from app.routers.social import validate_username

        return validate_username(v) if v else None

    @field_validator("display_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Display name is required")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    display_name: str
    username: str | None = None
    created_at: str
    timezone: str
    ai_context_enabled: bool
    nudges_enabled: bool
    max_nudges_per_day: int
    quiet_hours_start: int
    quiet_hours_end: int
    sos_message: str | None
    language: str = "en"


class AuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: str
    user: UserOut


def user_out(u: User) -> UserOut:
    return UserOut(
        id=u.id,
        email=u.email,
        display_name=u.display_name,
        username=u.username,
        created_at=iso(u.created_at) or "",
        timezone=u.timezone,
        ai_context_enabled=u.ai_context_enabled,
        nudges_enabled=u.nudges_enabled,
        max_nudges_per_day=u.max_nudges_per_day,
        quiet_hours_start=u.quiet_hours_start,
        quiet_hours_end=u.quiet_hours_end,
        sos_message=u.sos_message,
        language=u.language or "en",
    )


def _auth_response(user: User) -> AuthOut:
    token, expires = create_access_token(user.id)
    return AuthOut(access_token=token, expires_at=iso(expires) or "", user=user_out(user))


@router.post("/register", response_model=AuthOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(f"register:{client_ip(request)}", limit=10, window_seconds=3600)
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise APIError(409, "email_taken", "An account with this email already exists. Please log in.")
    tz = body.timezone if body.timezone and valid_timezone(body.timezone) else "Asia/Kolkata"
    from app.routers.social import suggest_username, username_taken

    if body.username and username_taken(db, body.username):
        raise APIError(409, "username_taken", "That username is taken. Try another.")
    username = body.username or suggest_username(db, email.split("@")[0])
    user = User(email=email, password_hash=hash_password(body.password), display_name=body.display_name, timezone=tz,
                username=username)
    db.add(user)
    db.flush()
    audit(db, user.id, "register")
    db.commit()
    return _auth_response(user)


@router.post("/login", response_model=AuthOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.lower()
    limiter.check(f"login:{client_ip(request)}", limit=20, window_seconds=600)
    limiter.check(f"login-email:{email}", limit=8, window_seconds=600)
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(body.password, user.password_hash):
        audit(db, user.id if user else None, "login_failed")
        db.commit()
        raise APIError(401, "invalid_credentials", "Incorrect email or password.")
    audit(db, user.id, "login")
    db.commit()
    return _auth_response(user)


@router.post("/logout", status_code=204)
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Tokens are stateless; the client discards its token. Recorded for the audit trail.
    audit(db, user.id, "logout")
    db.commit()


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_out(user)
