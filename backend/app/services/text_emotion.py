"""Speech-text emotion for live sessions (text-emotion-v1).

Gemini rates one spoken sentence on the same five labels the face and voice models use. This is
the 'text' modality (weight 0.2) in the strain estimate. If Gemini fails, the utterance is stored
as an error and simply left out: no default or neutral value is substituted.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from app.services.gemini import GeminiService

TEXT_EMOTION_VERSION = "text-emotion-v1"
LABELS = ["angry", "fear", "happy", "neutral", "sad"]
MIN_WORDS = 3

SYSTEM = """You rate the emotional tone of ONE sentence someone said aloud to a wellness app.
Return probabilities for exactly five labels: angry, fear, happy, neutral, sad. They must sum to 1.
Rate only what the words express (worry/anxiety/stress count as fear; low mood, grief, hopelessness as sad;
irritation/frustration as angry). Short or unclear sentences should lean to neutral. Do not add commentary."""


class TextEmotion(BaseModel):
    angry: float = Field(ge=0, le=1)
    fear: float = Field(ge=0, le=1)
    happy: float = Field(ge=0, le=1)
    neutral: float = Field(ge=0, le=1)
    sad: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _sums(self):
        total = sum(getattr(self, k) for k in LABELS)
        if not 0.85 <= total <= 1.15:
            raise ValueError("probabilities must sum to about 1")
        return self


def classify(gemini: GeminiService, text: str) -> tuple[dict[str, float], str]:
    """Returns (probabilities, model). Raises GeminiError on failure."""
    value, used = gemini.generate_json(system=SYSTEM, prompt=f"Sentence: {text.strip()[:600]}", schema=TextEmotion,
                                       temperature=0.1, return_model=True)
    raw = {k: float(getattr(value, k)) for k in LABELS}
    total = sum(raw.values())
    return {k: round(v / total, 4) for k, v in raw.items()}, used
