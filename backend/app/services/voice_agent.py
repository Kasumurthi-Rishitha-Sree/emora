"""ElevenLabs voice agent (voice-agent-v1): a natural-sounding spoken companion.

How it fits EMORA's safety rules:
- The ElevenLabs API key never leaves the server. The browser gets a short-lived signed URL.
- Every sentence the person says is sent back to EMORA, saved in the conversation, and run through
  the same crisis screen as typed chat; automatic crisis alerts work exactly as before.
- If ElevenLabs is not configured or fails, the app keeps the built-in browser voice.
"""

from __future__ import annotations

import logging

import httpx

from app.core.config import get_settings

log = logging.getLogger("emora.voice_agent")

SIGNED_PATH = "/v1/convai/conversation/get-signed-url"
LANG_CODES = {"en": "en", "te": "te", "hi": "hi"}
LANG_NAMES = {"en": "English", "te": "Telugu", "hi": "Hindi"}

# Paste this into the agent's System prompt in the ElevenLabs dashboard (it is also sent as an override when
# ELEVENLABS_OVERRIDES is on). {{user_name}} and {{language}} are filled in by EMORA for each call.
AGENT_PROMPT = """You are EMORA, a warm, calm companion on a voice call with {{user_name}}. Speak like a kind friend:
short sentences, one question at a time, no lists, no lectures. Speak in {{language}}; if the person mixes in
English, you may too.

You support everyday stress, low mood and loneliness. You are not a doctor or therapist: never diagnose,
never name medicines or doses, and never give information about ways or means of self-harm.

Gently encourage real human connection: suggest messaging or calling a friend or family member when it fits.

If the person talks about wanting to die, hurting themselves, or being in danger: stay calm and caring, tell them
they do not have to carry this alone, and ask them to call Tele-MANAS on 14416 (free, any time) or 112 in an
emergency, and to let someone they trust be with them. Keep listening."""

FIRST_MESSAGE = {
    "en": "Hi {name}, I'm here. How are you feeling right now?",
    "te": "హాయ్ {name}, నేను ఇక్కడే ఉన్నాను. ఇప్పుడు మీకు ఎలా అనిపిస్తోంది?",
    "hi": "हाय {name}, मैं यहीं हूँ। अभी आप कैसा महसूस कर रहे हैं?",
}


class VoiceAgentError(Exception):
    pass


def configured() -> bool:
    s = get_settings()
    return bool(s.elevenlabs_api_key and s.elevenlabs_agent_id)


def signed_url() -> str:
    s = get_settings()
    if not configured():
        raise VoiceAgentError("not_configured")
    try:
        r = httpx.get(s.elevenlabs_base_url.rstrip('/') + SIGNED_PATH, params={"agent_id": s.elevenlabs_agent_id},
                      headers={"xi-api-key": s.elevenlabs_api_key or ""}, timeout=10.0)
    except httpx.HTTPError as exc:
        log.warning("elevenlabs signed url failed: %s", type(exc).__name__)
        raise VoiceAgentError("unreachable") from exc
    if r.status_code != 200:
        log.warning("elevenlabs signed url status %s", r.status_code)
        raise VoiceAgentError(f"status_{r.status_code}")
    url = (r.json() or {}).get("signed_url")
    if not url:
        raise VoiceAgentError("no_url")
    return url


def session_config(name: str, language: str) -> dict:
    lang = language if language in LANG_NAMES else "en"
    out: dict = {"dynamic_variables": {"user_name": name, "language": LANG_NAMES[lang]}}
    if get_settings().elevenlabs_overrides:
        out["overrides"] = {"agent": {"prompt": {"prompt": AGENT_PROMPT.replace("{{user_name}}", name)
                                                 .replace("{{language}}", LANG_NAMES[lang])},
                                      "firstMessage": FIRST_MESSAGE[lang].format(name=name),
                                      "language": LANG_CODES[lang]}}
    return out
