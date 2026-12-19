"""EMORA API entry point.  Run:  uvicorn app.main:app --reload --port 8000"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.routers import (
    face_lab,
    assessments,
    auth,
    chat,
    checkins,
    contacts,
    dashboard,
    health,
    reach_out,
    voice_agent,
    sos,
    speech,
    users,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("emora")


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.is_production and settings.jwt_secret == "dev-only-insecure-secret-change-me-in-env":
        raise RuntimeError("JWT_SECRET must be set in production.")
    app = FastAPI(title="EMORA API", version="2.0.0",
                  docs_url="/docs" if not settings.is_production else None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    install_error_handlers(app)
    # Prototype build: login, dashboard with check-ins, live session (with companion chat), trusted contacts and SOS.
    for r in (health, auth, users, dashboard, checkins, chat, assessments, speech, contacts, sos, reach_out, voice_agent, face_lab):
        app.include_router(r.router)
    return app


app = create_app()
