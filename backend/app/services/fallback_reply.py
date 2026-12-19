"""Standard replies used when every Gemini model is busy or unreachable.

These are fixed, human-written messages, not AI output. They are saved with model "offline-fallback"
and the app labels them, so the person always knows the AI did not write them. They never pretend
to have understood details; they acknowledge, offer one small next step, and keep the door open.
"""

from __future__ import annotations

import re

FALLBACK_MODEL = "offline-fallback"

CUT_OFF_NOTE = "\n\n(I lost my connection for a moment, but I'm still here. Could you tell me a little more?)"

_CRISIS = (
    "I'm having trouble reaching my AI right now, but what you wrote matters and I don't want you to wait. "
    "Please call Tele-MANAS on 14416 (free, any time) or 112 if you might act on these thoughts. "
    "If you can, let someone you trust be with you, or use SOS to alert your trusted contacts. I'm still here."
)
_DANGER = (
    "I'm having trouble reaching my AI right now. If you are in danger, please call 112 immediately, "
    "or use SOS to alert your trusted contacts with your location."
)
_STRESS = (
    "I'm having trouble reaching my AI for a moment, so here is something simple while I reconnect: "
    "breathe in for 4 seconds, hold for 4, and breathe out for 6. Do that three times. "
    "Then tell me what feels heaviest right now."
)
_LOW = (
    "I'm having trouble reaching my AI for a moment, but I'm listening. It sounds like things feel hard. "
    "Is there one person you could send a short message to today? Even \"thinking of you\" counts. "
    "You can also keep telling me what's going on."
)
_DEFAULT = (
    "I'm having trouble reaching my AI for a moment. Your message is saved, and I'll be able to reply properly "
    "shortly. Meanwhile, how are you feeling right now, in one word?"
)

_STRESS_RE = re.compile(r"\b(stress|pressure|overwhelm|exam|deadline|anxious|anxiety|panic|tense|worried)", re.I)
_LOW_RE = re.compile(r"\b(sad|lonely|alone|no one|nobody|cry|crying|empty|hopeless|tired of|depress)", re.I)


def offline_reply(text: str, safety_flag: str | None) -> str:
    if safety_flag in ("suicide_plan", "self_harm", "method_request"):
        return _CRISIS
    if safety_flag == "immediate_danger":
        return _DANGER
    if _STRESS_RE.search(text or ""):
        return _STRESS
    if _LOW_RE.search(text or ""):
        return _LOW
    return _DEFAULT


# Errors that deserve a standard reply. Configuration problems (missing or invalid key) still surface as errors,
# so they get fixed instead of hidden.
FALLBACK_CODES = {"timeout", "rate_limited", "quota_exceeded", "upstream_error", "invalid_output", "blocked"}
