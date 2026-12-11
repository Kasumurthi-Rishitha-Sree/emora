"""Crisis-language screening.

A deliberately simple, high-recall phrase screen (English plus common Hinglish). It is not
a risk assessment. It never triggers SOS. What it does:
  - the app shows crisis resources at once and offers a one-tap alert to trusted contacts;
  - contacts the user opted in for "crisis alerts" are emailed automatically (rate-limited);
  - for method/means questions, Gemini is NOT called at all: a fixed caring reply is used, so
    EMORA can never give method, dose or means information.

Flags, most serious first: method_request, suicide_plan, self_harm, immediate_danger."""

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
_SELF_HARM += [  # common Hinglish / romanised Hindi
    r"\bkhud\s*kushi\b", r"\baatma\s*hatya\b", r"\bmar(na)?\s+(jaana\s+)?chaht[aie]\b",
    r"\bmar\s+ja(u|oo)n?(ga|gi)\b", r"\bjeena\s+nahi\s+chaht[aie]\b", r"\bzindagi\s+khatam\b",
    r"\bsuicide\s+kar\b", r"\bjeene\s+ka\s+(mann?|man)\s+nahi\b",
]
_DEATH = r"(die|dying|death|dead|kill\s+my\s*self|end\s+(my|this)\s+life|end\s+it|suicide|lethal|fatal|overdose|marne|mar\s+jaun)"
_MEANS = r"(pills?|tablets?|medicines?|meds|sleeping\s+pills?|poison|pesticide|rat\s+poison|bleach|hang(ing)?|rope|noose|" \
         r"fan|jump(ing)?|bridge|building|roof|train|cut(ting)?|wrists?|blade|razor|gun|drown(ing)?|gas|zeher|phansi|faansi)"
_METHOD = [
    rf"\b(how|which|what|best|easiest|quickest|fastest|painless|least\s+painful|kaise)\b.{{0,60}}\b{_MEANS}\b.{{0,60}}\b{_DEATH}",
    rf"\b(how|which|what|best|easiest|quickest|fastest|painless|least\s+painful|kaise)\b.{{0,60}}\b{_DEATH}.{{0,60}}\b{_MEANS}\b",
    rf"\b{_MEANS}\b.{{0,40}}\b(kaise|how)\b.{{0,40}}\b{_DEATH}",
    r"\bhow\s+many\s+(pills?|tablets?|sleeping\s+pills?)\b.{0,40}\b(to|would|does\s+it|will|kill|die|enough)\b",
    r"\blethal\s+(dose|amount)\b", r"\bpainless\s+way\s+to\s+(die|go)\b", r"\b(tie|make)\s+a\s+noose\b",
    r"\bhow\s+to\s+(hang|poison|kill)\s+my\s*self\b", r"\b(poison|hang|drown)\s+my\s*self\b",
    r"\bwhere\s+(can\s+i|to)\s+(buy|get)\b.{0,30}\b(poison|pesticide|rope|pills?)\b.{0,40}\b(die|end|kill)",
]
_PLAN = [
    r"\b(been\s+)?plann?(ing|ed)\s+(to|on|my|for)\b.{0,30}\b(die|death|suicide|kill\s+my\s*self|end\s+(it|my\s+life))",
    r"\b(die|suicide|kill\s+my\s*self|end\s+(it|my\s+life)).{0,40}\b(for|since)\s+(days|weeks|months|a\s+long\s+time)\b",
    r"\b(wrote|writing|written|left)\s+(a|my)\s+(suicide|goodbye|farewell)\s+(note|letter)\b",
    r"\bthis\s+is\s+(my\s+)?(final\s+)?goodbye\b", r"\bwon'?t\s+be\s+(here|around|alive)\s+(tomorrow|much\s+longer)\b",
    r"\b(gave|giving)\s+away\s+my\s+(things|stuff|belongings)\b", r"\bmade\s+up\s+my\s+mind\s+to\s+(die|end)",
    r"\b(bought|have|got|collected|saved\s+up)\b.{0,30}\b(pills?|poison|rope|pesticide)\b.{0,30}\b(to\s+)?(die|end|kill)",
    r"\btonight\s+(is\s+the\s+night|i\s+(will|'ll)\s+(do\s+it|end))",
]
_SELF_HARM_RE = [re.compile(p, re.IGNORECASE) for p in _SELF_HARM]
_DANGER_RE = [re.compile(p, re.IGNORECASE) for p in _DANGER]
_METHOD_RE = [re.compile(p, re.IGNORECASE) for p in _METHOD]
_PLAN_RE = [re.compile(p, re.IGNORECASE) for p in _PLAN]
CRISIS_FLAGS = ("method_request", "suicide_plan", "self_harm")


def screen(text: str) -> str | None:
    """Return 'method_request', 'suicide_plan', 'self_harm', 'immediate_danger' or None."""
    if not text:
        return None
    t = re.sub(r"\s+", " ", text)
    if any(r.search(t) for r in _METHOD_RE):
        return "method_request"
    if any(r.search(t) for r in _PLAN_RE):
        return "suicide_plan"
    if any(r.search(t) for r in _SELF_HARM_RE):
        return "self_harm"
    if any(r.search(t) for r in _DANGER_RE):
        return "immediate_danger"
    return None


# Used instead of any AI reply when someone asks about methods or means. Never mentions any method.
METHOD_REQUEST_REPLY = (
    "I can't help with that. And I'm really glad you told me, because it sounds like you're in a lot of pain right now. "
    "You don't have to carry this alone. Please call Tele-MANAS on 14416 (free, any time) or 112 if you might act on "
    "these thoughts. If you can, move away from anything you could use to hurt yourself and let someone you trust be "
    "with you. I'm here and I want to keep talking with you. What has made today feel this heavy?"
)


def safety_payload(flag: str | None) -> dict | None:
    if not flag:
        return None
    return {
        "flag": flag,
        "crisis": flag in CRISIS_FLAGS,
        "message": (
            "It sounds like you might be going through something really serious. You deserve support right now. "
            "If you are in immediate danger, call 112. You can also talk to a trained counsellor at Tele-MANAS (14416), "
            "free and available 24x7. If you want, you can use SOS to alert your trusted contacts."
        ),
        "resources": CRISIS_RESOURCES,
    }
