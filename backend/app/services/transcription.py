"""Speech-to-text with faster-whisper (as in the original backend_2), loaded lazily.
If it is not installed or fails, transcription reports itself unavailable."""

import logging
import threading
from dataclasses import dataclass

from app.core.config import get_settings

log = logging.getLogger("emora.transcription")


@dataclass
class TranscriptResult:
    status: str  # ok | no_speech | unavailable | error
    text: str | None = None
    language: str | None = None
    message: str | None = None


class Transcriber:
    def __init__(self, fn=None, version: str | None = None):
        self._fn = fn  # callable(path) -> (text, language)
        self.version = version
        self._lock = threading.Lock()
        self._attempted = fn is not None
        self.unavailable_reason: str | None = None

    def _load(self) -> None:
        s = get_settings()
        if not s.transcription_enabled:
            self.unavailable_reason = "Speech transcription disabled (TRANSCRIPTION_ENABLED=false)."
            return
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            self.unavailable_reason = "Speech transcription not installed on this server (requirements-ml.txt)."
            return
        try:
            model = WhisperModel(s.whisper_model_size, device="cpu", compute_type="int8")
        except Exception as exc:  # noqa: BLE001
            log.error("whisper failed to load: %s", type(exc).__name__)
            self.unavailable_reason = "Speech transcription model could not be loaded."
            return

        def run(path: str):
            segments, info = model.transcribe(path, beam_size=1, vad_filter=True)
            return " ".join(seg.text.strip() for seg in segments).strip(), getattr(info, "language", None)

        self._fn = run
        self.version = f"faster-whisper-{s.whisper_model_size}"

    @property
    def available(self) -> bool:
        with self._lock:
            if not self._attempted:
                self._attempted = True
                self._load()
        return self._fn is not None

    def transcribe(self, path: str) -> TranscriptResult:
        if not self.available:
            return TranscriptResult("unavailable", message=self.unavailable_reason)
        try:
            text, lang = self._fn(path)  # type: ignore[misc]
        except Exception as exc:  # noqa: BLE001
            log.error("transcription failed: %s", type(exc).__name__)
            return TranscriptResult("error", message="Transcription failed for this recording.")
        if not text:
            return TranscriptResult("no_speech", message="No speech was detected in the recording.")
        return TranscriptResult("ok", text=text, language=lang)


_transcriber: Transcriber | None = None


def get_transcriber() -> Transcriber:
    global _transcriber
    if _transcriber is None:
        _transcriber = Transcriber()
    return _transcriber


def set_transcriber(t: Transcriber | None) -> None:
    global _transcriber
    _transcriber = t
