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


# Telugu and Hindi versions of the same standard replies (same meaning, simple spoken language).
_LOCAL = {
    "te": {
        "crisis": ("ఇప్పుడు నా AI కి కనెక్ట్ అవ్వడంలో ఇబ్బంది ఉంది, కానీ మీరు రాసింది చాలా ముఖ్యం. దయచేసి వెంటనే "
                   "Tele-MANAS 14416 (ఉచితం, ఎప్పుడైనా) కి లేదా ప్రమాదం ఉంటే 112 కి కాల్ చేయండి. వీలైతే మీరు నమ్మే "
                   "ఎవరినైనా మీ దగ్గర ఉండమని అడగండి, లేదా SOS నొక్కి మీ నమ్మకమైన వ్యక్తులకు తెలియజేయండి. నేను ఇక్కడే ఉన్నాను."),
        "danger": ("ఇప్పుడు నా AI కి కనెక్ట్ అవ్వడంలో ఇబ్బంది ఉంది. మీరు ప్రమాదంలో ఉంటే వెంటనే 112 కి కాల్ చేయండి, "
                   "లేదా SOS నొక్కి మీ లొకేషన్‌తో మీ నమ్మకమైన వ్యక్తులకు తెలియజేయండి."),
        "stress": ("నా AI కి కనెక్ట్ అవ్వడానికి కొంచెం సమయం పడుతోంది. ఈలోగా ఇది ప్రయత్నించండి: 4 సెకన్లు శ్వాస "
                   "లోపలికి తీసుకోండి, 4 సెకన్లు ఆపండి, 6 సెకన్లు నెమ్మదిగా వదలండి. ఇలా మూడు సార్లు చేయండి. తర్వాత "
                   "ఇప్పుడు మీకు ఏది ఎక్కువ బరువుగా అనిపిస్తోందో చెప్పండి."),
        "low": ("నా AI కి కనెక్ట్ అవ్వడానికి కొంచెం సమయం పడుతోంది, కానీ నేను వింటున్నాను. ఇప్పుడు కష్టంగా ఉన్నట్టు "
                "అనిపిస్తోంది. ఈ రోజు ఎవరికైనా ఒక చిన్న మెసేజ్ పంపగలరా? \"నిన్ను గుర్తు చేసుకున్నా\" అని పంపినా చాలు. "
                "ఏం జరుగుతోందో నాకు చెబుతూ ఉండండి."),
        "default": ("నా AI కి కనెక్ట్ అవ్వడానికి కొంచెం సమయం పడుతోంది. మీ మెసేజ్ సేవ్ అయింది, త్వరలో సరిగ్గా జవాబు "
                    "ఇస్తాను. ఈలోగా, ఇప్పుడు మీకు ఎలా అనిపిస్తోంది? ఒక్క మాటలో చెప్పండి."),
        "cut": "\n\n(కనెక్షన్ ఒక్క క్షణం పోయింది, కానీ నేను ఇక్కడే ఉన్నాను. ఇంకొంచెం చెప్పగలరా?)",
    },
    "hi": {
        "crisis": ("अभी मुझे अपने AI से जुड़ने में दिक्कत हो रही है, लेकिन आपने जो लिखा वह बहुत मायने रखता है। कृपया अभी "
                   "Tele-MANAS 14416 (मुफ़्त, कभी भी) पर या ख़तरा हो तो 112 पर कॉल करें। हो सके तो किसी भरोसेमंद इंसान को "
                   "अपने पास बुलाएँ, या SOS दबाकर अपने भरोसेमंद लोगों को बताएँ। मैं यहीं हूँ।"),
        "danger": ("अभी मुझे अपने AI से जुड़ने में दिक्कत हो रही है। अगर आप ख़तरे में हैं तो तुरंत 112 पर कॉल करें, या SOS "
                   "दबाकर अपनी लोकेशन के साथ अपने भरोसेमंद लोगों को बताएँ।"),
        "stress": ("मुझे अपने AI से जुड़ने में थोड़ा समय लग रहा है। तब तक यह आज़माएँ: 4 सेकंड साँस अंदर लें, 4 सेकंड रोकें, "
                   "6 सेकंड में धीरे-धीरे छोड़ें। ऐसा तीन बार करें। फिर बताइए कि अभी सबसे भारी क्या लग रहा है।"),
        "low": ("मुझे अपने AI से जुड़ने में थोड़ा समय लग रहा है, लेकिन मैं सुन रहा हूँ। लगता है अभी सब मुश्किल लग रहा है। "
                "क्या आज किसी को एक छोटा सा मैसेज भेज सकते हैं? \"तुम्हारी याद आई\" भी काफ़ी है। जो चल रहा है, मुझे बताते रहिए।"),
        "default": ("मुझे अपने AI से जुड़ने में थोड़ा समय लग रहा है। आपका मैसेज सेव हो गया है, जल्द ही ठीक से जवाब दूँगा। "
                    "तब तक, अभी आप कैसा महसूस कर रहे हैं, एक शब्द में?"),
        "cut": "\n\n(कनेक्शन एक पल के लिए टूट गया, लेकिन मैं यहीं हूँ। थोड़ा और बताएँगे?)",
    },
}
_ENGLISH = {"crisis": _CRISIS, "danger": _DANGER, "stress": _STRESS, "low": _LOW, "default": _DEFAULT, "cut": CUT_OFF_NOTE}


def kind_of(text: str, safety_flag: str | None) -> str:
    if safety_flag in ("suicide_plan", "self_harm", "method_request"):
        return "crisis"
    if safety_flag == "immediate_danger":
        return "danger"
    if _STRESS_RE.search(text or ""):
        return "stress"
    if _LOW_RE.search(text or ""):
        return "low"
    return "default"


def localized_reply(text: str, safety_flag: str | None, language: str | None) -> str:
    return _LOCAL.get(language or "", _ENGLISH)[kind_of(text, safety_flag)]


def cut_off_note(language: str | None) -> str:
    return _LOCAL.get(language or "", _ENGLISH)["cut"]
