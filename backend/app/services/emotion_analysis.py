"""Gemini-based interpretation of journal entries.

The model is asked for structured JSON; the output is then validated:
emotion labels must come from a fixed vocabulary, numbers must be in range,
and every evidence quote must actually appear in the user's writing (so the AI
cannot invent evidence). Results are interpretations, never diagnoses."""

import re

from pydantic import BaseModel, Field, field_validator

from app.services.gemini import GeminiService

PROMPT_VERSION = "journal-v1"

EMOTION_VOCABULARY = [
    "happy", "joyful", "content", "calm", "relieved", "grateful", "hopeful", "proud", "excited", "loved",
    "sad", "lonely", "disappointed", "grieving", "hurt",
    "anxious", "worried", "afraid", "overwhelmed", "stressed", "nervous",
    "angry", "frustrated", "irritated", "resentful",
    "ashamed", "guilty", "embarrassed",
    "confused", "numb", "tired", "bored", "neutral",
]
_SYNONYMS = {
    "happiness": "happy", "joy": "joyful", "contentment": "content", "relief": "relieved", "gratitude": "grateful",
    "hope": "hopeful", "pride": "proud", "excitement": "excited", "love": "loved", "sadness": "sad",
    "loneliness": "lonely", "disappointment": "disappointed", "grief": "grieving", "anxiety": "anxious",
    "worry": "worried", "fear": "afraid", "fearful": "afraid", "scared": "afraid", "stress": "stressed",
    "anger": "angry", "frustration": "frustrated", "irritation": "irritated", "annoyed": "irritated",
    "resentment": "resentful", "shame": "ashamed", "guilt": "guilty", "embarrassment": "embarrassed",
    "confusion": "confused", "exhausted": "tired", "exhaustion": "tired", "fatigue": "tired",
    "boredom": "bored", "overwhelm": "overwhelmed", "nervousness": "nervous", "upset": "sad",
}
_VOCAB = set(EMOTION_VOCABULARY)


def normalize_emotion(label: str) -> str | None:
    key = (label or "").strip().lower()
    key = _SYNONYMS.get(key, key)
    return key if key in _VOCAB else None


class GeminiJournalRaw(BaseModel):
    """Shape requested from Gemini (kept simple so it maps onto Gemini's schema support)."""

    primary_emotion: str
    secondary_emotions: list[str]
    expressed_emotions: list[str]
    inferred_emotions: list[str]
    intensity: float
    confidence: float
    evidence: list[str]
    possible_concerns: list[str]
    interpretation: str
    reflection_question: str
    response: str
    is_ambiguous: bool
    uncertainty: str | None = None


class JournalAnalysisResult(BaseModel):
    primary_emotion: str
    secondary_emotions: list[str] = Field(default_factory=list)
    expressed_emotions: list[str] = Field(default_factory=list)
    inferred_emotions: list[str] = Field(default_factory=list)
    intensity: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    evidence: list[str] = Field(default_factory=list)
    possible_concerns: list[str] = Field(default_factory=list)
    interpretation: str = Field(min_length=1, max_length=1500)
    reflection_question: str = Field(min_length=1, max_length=400)
    response: str = Field(min_length=1, max_length=1500)
    is_ambiguous: bool = False
    uncertainty: str | None = None

    @field_validator("primary_emotion")
    @classmethod
    def _primary(cls, v: str) -> str:
        n = normalize_emotion(v)
        if not n:
            raise ValueError(f"unknown emotion '{v}'")
        return n

    @field_validator("secondary_emotions", "expressed_emotions", "inferred_emotions")
    @classmethod
    def _labels(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for item in v:
            n = normalize_emotion(item)
            if n and n not in out:
                out.append(n)
        return out[:6]

    @field_validator("possible_concerns")
    @classmethod
    def _concerns(cls, v: list[str]) -> list[str]:
        return [c.strip()[:200] for c in v if c and c.strip()][:4]


SYSTEM = f"""You help users of EMORA, an emotional-wellness journaling app, reflect on what they wrote.
You are not a clinician. Never diagnose, never name mental disorders, never claim certainty about someone's inner state.

Analyse ONLY the journal entry provided. Return JSON with these fields:
- primary_emotion: the single most prominent emotion.
- secondary_emotions: other emotions present (mixed feelings are normal; include them).
- expressed_emotions: emotions the writer explicitly names or clearly states.
- inferred_emotions: emotions you infer that the writer did not state.
- intensity: 0 to 1, how strong the emotion seems in the writing.
- confidence: 0 to 1, how confident you are in this reading. Use lower values for short, vague or ambiguous entries.
- evidence: up to 4 short quotes copied EXACTLY, word for word, from the entry that support your reading.
- possible_concerns: up to 3 things that may be weighing on the writer, phrased tentatively ("possibly ...").
- interpretation: 2-4 warm sentences describing what the entry suggests, using tentative language ("it sounds like", "it may be").
- reflection_question: one gentle, specific question that invites further reflection.
- response: a short, kind, natural reply to the writer (2-3 sentences, no lecturing, no generic platitudes).
- is_ambiguous: true if the emotional content is unclear.
- uncertainty: a short note about what is uncertain, or null.

All emotion labels MUST be chosen from this list: {", ".join(EMOTION_VOCABULARY)}.
If the entry mentions wanting to die or self-harm, acknowledge it with care in `response` and encourage reaching out to
emergency services (112 in India) or the Tele-MANAS helpline (14416)."""


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def verify_evidence(quotes: list[str], text: str) -> tuple[list[str], int]:
    """Keep only quotes that really occur in the entry. Returns (kept, dropped_count)."""
    haystack = _norm_ws(text)
    kept: list[str] = []
    dropped = 0
    for q in quotes:
        cleaned = q.strip().strip('"“”\'')
        if cleaned and _norm_ws(cleaned) in haystack:
            kept.append(cleaned[:300])
        else:
            dropped += 1
    return kept[:4], dropped


def analyze_entry(gemini: GeminiService, title: str, content: str) -> tuple[JournalAnalysisResult, str]:
    prompt = f"Journal entry title: {title or '(untitled)'}\n\nJournal entry:\n<<<\n{content}\n>>>"
    result, used_model = gemini.generate_json(system=SYSTEM, prompt=prompt, schema=GeminiJournalRaw,
                                              validate=JournalAnalysisResult, temperature=0.3, return_model=True)
    kept, dropped = verify_evidence(result.evidence, content)
    result.evidence = kept
    if dropped:
        note = f"{dropped} suggested quote(s) were removed because they did not match your writing."
        result.uncertainty = f"{result.uncertainty} {note}".strip() if result.uncertainty else note
    # Secondary must not repeat primary.
    result.secondary_emotions = [e for e in result.secondary_emotions if e != result.primary_emotion]
    return result, used_model
