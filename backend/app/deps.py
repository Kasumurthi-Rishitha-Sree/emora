from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.security import decode_access_token
from app.db import get_db
from app.models import User


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise APIError(401, "unauthorized", "Please log in.")
    user_id = decode_access_token(token)
    if not user_id:
        raise APIError(401, "session_expired", "Your session has expired. Please log in again.")
    user = db.get(User, user_id)
    if not user:
        raise APIError(401, "unauthorized", "Account not found. Please log in again.")
    return user
