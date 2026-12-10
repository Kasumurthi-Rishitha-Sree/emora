"""Crisis-language screening.

This is a deliberately simple, high-recall phrase screen. It never triggers SOS by
itself; it only makes the app show crisis resources and makes the companion
respond with emergency guidance. It is not a risk assessment."""

import re

CRISIS_RESOURCES = [
    {"name": "Emergency services (India)", "phone": "112", "note": "Immediate danger to you or someone else"},
    {"name": "Tele-MANAS (national mental health helpline)", "phone": "14416",
     "note": "Free, 24x7, in 20+ languages. Also 1-800-891-4416"},
]

_SELF_HARM = [
    r"\bkill(ing)?\s+my\s*self\b", r"\bsuicid(e|al)\b", r"\bend(ing)?\s+(my|this)\s+life\b",
    r"\btake\s+my\s+(own\s+)?life\b", r"\bwant(ed)?\s+to\s+die\b", r"\bwish\s+i\s+(was|were)\s+dead\b",
    r"\bbetter\s+off\s+dead\b", r"\bno\s+reason\s+to\s+(live|go\s+on)\b", r"\bself[\s-]?harm\b",
    r"\b(hurt|cut|harm)(ing)?\s+my\s*self\b", r"\boverdos(e|ing)\b", r"\bend\s+it\s+all\b",
    r"\bcan'?t\s+go\s+on\b", r"\bdon'?t\s+want\s+to\s+(live|be\s+alive|exist)\b",
]
_DANGER = [
    r"\b(someone|somebody|he|she|they)\s+(is|are)\s+(hurting|attacking|threatening)\s+me\b",
    r"\bi'?m\s+(in\s+danger|not\s+safe|unsafe)\b", r"\bgoing\s+to\s+(hurt|kill)\s+(me|someone|him|her|them)\b",
]
_SELF_HARM_RE = [re.compile(p, re.IGNORECASE) for p in _SELF_HARM]
_DANGER_RE = [re.compile(p, re.IGNORECASE) for p in _DANGER]


def screen(text: str) -> str | None:
    """Return 'self_harm', 'immediate_danger' or None."""
    if not text:
        return None
    if any(r.search(text) for r in _SELF_HARM_RE):
        return "self_harm"
    if any(r.search(text) for r in _DANGER_RE):
        return "immediate_danger"
    return None


def safety_payload(flag: str | None) -> dict | None:
    if not flag:
        return None
    return {
        "flag": flag,
        "message": (
            "It sounds like you might be going through something really serious. You deserve support right now. "
            "If you are in immediate danger, call 112. You can also talk to a trained counsellor at Tele-MANAS (14416), "
            "free and available 24x7. If you want, you can use SOS to alert your trusted contacts."
        ),
        "resources": CRISIS_RESOURCES,
    }
