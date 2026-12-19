import json
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError, not_found
from app.core.ratelimit import limiter
from app.core.timeutil import iso
from app.core.config import get_settings
from app.db import SessionLocal, get_db
from app.deps import get_current_user
from app.models import ChatMessage, Conversation, User, utcnow
from app.services.companion import build_context_block, build_system, history_contents, suggested_actions
from app.services.gemini import GeminiError, GeminiService, gemini_http_error, get_chat_gemini_service
from app.services import wellbeing
from app.services.fallback_reply import FALLBACK_CODES, FALLBACK_MODEL, cut_off_note, localized_reply
from app.services.safety import METHOD_REQUEST_REPLY, safety_payload, screen

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    mode: Literal["support", "listen"] = "support"
    use_context: bool | None = None
    voice: bool = False  # spoken conversation: shorter, plain replies
    language: Literal["en", "te", "hi"] | None = None  # defaults to the user's saved language


def _msg_out(m: ChatMessage) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "status": m.status,
            "safety_flag": m.safety_flag, "model": m.model, "created_at": iso(m.created_at)}


def _get_conv(db: Session, user: User, conv_id: str) -> Conversation:
    c = db.get(Conversation, conv_id)
    if not c or c.user_id != user.id:
        raise not_found("Conversation")
    return c


def _crisis_alert(db: Session, user: User, flag: str | None, source: str, background: BackgroundTasks) -> dict | None:
    """Automatic crisis alert to opted-in contacts (rate-limited). Returns what the user is told."""
    if not flag:
        return None
    alert = wellbeing.maybe_crisis_auto(db, user, flag, source)
    if not alert:
        return None
    background.add_task(wellbeing.deliver, alert.id)
    return wellbeing.alert_out(alert)


def _note_alert(p: dict, alert: dict | None) -> None:
    """Tell the companion what really happened, so it can mention it truthfully."""
    if alert:
        names = ", ".join(r["name"] for r in alert["recipients"])
        p["system"] += (f"\nFACT: EMORA has just emailed the person's trusted contact(s) ({names}) asking them to reach "
                        f"out to the person now. You may gently mention this. Do not claim anything else was sent.")


def _prepare(body: "ChatIn", user: User, db: Session) -> dict:
    """Validates, saves the user's message (before any AI call) and builds the prompt."""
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
    db.commit()
    db.refresh(conv)
    use_ctx = user.ai_context_enabled if body.use_context is None else (body.use_context and user.ai_context_enabled)
    context = build_context_block(db, user) if use_ctx else None
    return {
        "conv": conv, "user_msg": user_msg, "text": text, "flag": flag, "context": context,
        "system": build_system(user, body.mode, context, flag, voice=body.voice, language=body.language),
        "contents": history_contents(conv.messages), "safety": safety_payload(flag),
        "lang": body.language or user.language or "en",
    }


@router.post("")
def send_message(body: ChatIn, background: BackgroundTasks, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db), gemini: GeminiService = Depends(get_chat_gemini_service)):
    p = _prepare(body, user, db)
    crisis_alert = _crisis_alert(db, user, p["flag"], "chat", background)
    _note_alert(p, crisis_alert)
    if p["flag"] == "method_request":  # never sent to the AI; fixed caring reply
        bot = ChatMessage(conversation_id=p["conv"].id, user_id=user.id, role="assistant",
                          content=METHOD_REQUEST_REPLY, model="safety-template")
        db.add(bot)
        db.commit()
        return {"conversation_id": p["conv"].id, "user_message": _msg_out(p["user_msg"]),
                "assistant_message": _msg_out(bot), "safety": p["safety"], "crisis_alert": crisis_alert,
                "context_used": False, "suggested_actions": suggested_actions(p["text"], p["flag"]),
                "source": "safety_template"}
    try:
        reply, used_model = gemini.generate_text(system=p["system"], contents=p["contents"], temperature=0.85,
                                                 return_model=True, thinking=get_settings().gemini_chat_thinking)
    except GeminiError as exc:
        if not (get_settings().chat_offline_fallback and exc.code in FALLBACK_CODES):
            err = gemini_http_error(exc)
            err.details = {"conversation_id": p["conv"].id, "user_message": _msg_out(p["user_msg"]),
                           "safety": p["safety"]}
            raise err
        reply, used_model = localized_reply(p["text"], p["flag"], p["lang"]), FALLBACK_MODEL
    bot = ChatMessage(conversation_id=p["conv"].id, user_id=user.id, role="assistant", content=reply, model=used_model)
    db.add(bot)
    db.commit()
    return {
        "conversation_id": p["conv"].id,
        "user_message": _msg_out(p["user_msg"]),
        "assistant_message": _msg_out(bot),
        "safety": p["safety"],
        "crisis_alert": crisis_alert,
        "context_used": bool(p["context"]),
        "suggested_actions": suggested_actions(p["text"], p["flag"]),
        "source": "fallback" if used_model == FALLBACK_MODEL else "ai_generated",
    }


@router.post("/stream")
def stream_message(body: ChatIn, background: BackgroundTasks, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db), gemini: GeminiService = Depends(get_chat_gemini_service)):
    """Same as POST /api/chat, but the reply arrives as it is generated (newline-delimited JSON):
    {"type":"start",...} {"type":"delta","text":...}... then {"type":"done",...} or {"type":"error",...}."""
    p = _prepare(body, user, db)
    conv_id, user_id = p["conv"].id, user.id
    crisis_alert = _crisis_alert(db, user, p["flag"], "chat", background)
    _note_alert(p, crisis_alert)
    head = {"type": "start", "conversation_id": conv_id, "user_message": _msg_out(p["user_msg"]),
            "safety": p["safety"], "crisis_alert": crisis_alert, "context_used": bool(p["context"])}
    st = get_settings()
    thinking = st.gemini_voice_thinking if body.voice else st.gemini_chat_thinking

    def template_events():
        yield json.dumps(head) + "\n"
        yield json.dumps({"type": "delta", "text": METHOD_REQUEST_REPLY}) + "\n"
        sdb = SessionLocal()
        try:
            bot = ChatMessage(conversation_id=conv_id, user_id=user_id, role="assistant", content=METHOD_REQUEST_REPLY,
                              model="safety-template")
            sdb.add(bot)
            sdb.commit()
            done = {"type": "done", "assistant_message": _msg_out(bot), "model": "safety-template",
                    "suggested_actions": suggested_actions(p["text"], p["flag"])}
        finally:
            sdb.close()
        yield json.dumps(done) + "\n"

    if p["flag"] == "method_request":  # never sent to the AI
        return StreamingResponse(template_events(), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
                                 background=background)

    def events():
        yield json.dumps(head) + "\n"
        parts: list[str] = []
        used_model = gemini.model
        cut_off = False
        try:
            for kind, value in gemini.stream_text(system=p["system"], contents=p["contents"], temperature=0.85,
                                                  thinking=thinking):
                if kind == "model":
                    used_model = value
                else:
                    parts.append(value)
                    yield json.dumps({"type": "delta", "text": value}) + "\n"
        except GeminiError as exc:
            if not (st.chat_offline_fallback and exc.code in FALLBACK_CODES):
                err = gemini_http_error(exc)
                yield json.dumps({"type": "error", "status": err.status_code, "code": err.code,
                                  "message": err.message, "partial": bool(parts)}) + "\n"
                return
            if parts:  # cut off mid-reply: keep what arrived and say so
                note = cut_off_note(p["lang"])
                parts.append(note)
                yield json.dumps({"type": "delta", "text": note}) + "\n"
                cut_off = True
            else:  # nothing arrived from any model: a labelled standard reply
                text = localized_reply(p["text"], p["flag"], p["lang"])
                parts.append(text)
                used_model = FALLBACK_MODEL
                yield json.dumps({"type": "delta", "text": text}) + "\n"
        reply = "".join(parts).strip()
        sdb = SessionLocal()  # the request's session may already be closed while streaming
        try:
            bot = ChatMessage(conversation_id=conv_id, user_id=user_id, role="assistant", content=reply,
                              model=used_model)
            sdb.add(bot)
            sdb.commit()
            done = {"type": "done", "assistant_message": _msg_out(bot),
                    "suggested_actions": suggested_actions(p["text"], p["flag"]), "model": used_model,
                    "fallback": used_model == FALLBACK_MODEL, "cut_off": cut_off}
        finally:
            sdb.close()
        yield json.dumps(done) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}, background=background)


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
