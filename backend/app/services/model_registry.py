"""Pluggable ML model adapters.

Voice emotion and Stress Evaluator V2 are separate, independent components.
Neither model exists yet, so both report "not available" and produce NO
predictions. When a validated model is ready, write a small adapter module and
point VOICE_EMOTION_ADAPTER / STRESS_EVALUATOR_ADAPTER at it, e.g.
    VOICE_EMOTION_ADAPTER=app.adapters.voice_mlp:create
No other code changes are needed.

Adapter contracts
-----------------
Voice emotion adapter (factory returns an object with):
    name: str, version: str
    labels: list[str]                         # e.g. ["angry","fear","happy","neutral","sad"]
    predict(wav_path: str) -> dict[str, float] # probabilities over `labels`, summing to ~1
Stress evaluator adapter (factory returns an object with):
    name: str, version: str
    required_inputs: list[str]
    evaluate(inputs: dict) -> dict            # the model's real output, e.g. {"score": .., "category": ..}
"""

import importlib
import logging
import threading
from dataclasses import dataclass
from typing import Any

from app.core.config import get_settings

log = logging.getLogger("emora.models")

VOICE_UNAVAILABLE = "voice emotion model not available"
STRESS_UNAVAILABLE = "Stress evaluation not available"


@dataclass
class ModelStatus:
    available: bool
    name: str | None
    version: str | None
    message: str

    def as_dict(self) -> dict:
        return {"available": self.available, "name": self.name, "version": self.version, "message": self.message}


def _load_adapter(path: str) -> Any:
    module_name, _, factory = path.partition(":")
    module = importlib.import_module(module_name)
    return getattr(module, factory or "create")()


class _AdapterSlot:
    def __init__(self, setting_attr: str, unavailable_msg: str):
        self._attr = setting_attr
        self._msg = unavailable_msg
        self._lock = threading.Lock()
        self._loaded = False
        self._adapter: Any = None
        self._error: str | None = None
        self.override: Any = None  # tests / dependency injection

    def get(self) -> Any:
        if self.override is not None:
            return self.override
        with self._lock:
            if not self._loaded:
                self._loaded = True
                path = getattr(get_settings(), self._attr)
                if path:
                    try:
                        self._adapter = _load_adapter(path)
                    except Exception as exc:  # noqa: BLE001
                        self._error = f"failed to load adapter ({type(exc).__name__})"
                        log.error("model adapter %s failed to load: %s", path, exc)
        return self._adapter

    def status(self) -> ModelStatus:
        a = self.get()
        if a is None:
            msg = self._msg if not self._error else f"{self._msg} ({self._error})"
            return ModelStatus(False, None, None, msg)
        note = getattr(a, "validation_note", None)
        return ModelStatus(True, getattr(a, "name", "adapter"), getattr(a, "version", "unknown"),
                           f"ready; {note}" if note else "ready")


voice_slot = _AdapterSlot("voice_emotion_adapter", VOICE_UNAVAILABLE)
stress_slot = _AdapterSlot("stress_evaluator_adapter", STRESS_UNAVAILABLE)
