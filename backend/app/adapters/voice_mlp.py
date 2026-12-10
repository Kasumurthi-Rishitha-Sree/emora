"""EMORA voice-emotion adapter for the 5-class MLP trained by ml/voice/train_export.py.

Enable with:
    VOICE_EMOTION_ADAPTER=app.adapters.voice_mlp:create
    VOICE_MODEL_DIR=/path/to/artifacts   (voice_model.npz + voice_model_meta.json)

The adapter refuses to load unless the export embeds a PASSED feature verification
(the 44 base features must be reproducible), so an unverified extraction can never
produce predictions. Inference is plain numpy; PyTorch is not needed on the server."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import numpy as np

log = logging.getLogger("emora.voice")

MIN_SECONDS = 1.0
MIN_RMS = 1e-4


class VoiceQualityError(Exception):
    """The recording is unusable (too short, silent); reported as low quality, not as an error."""


def _bn(x, g, b, m, v, eps):
    return (x - m) / np.sqrt(v + eps) * g + b


def forward_numpy(w, x: np.ndarray, eps: float = 1e-5) -> np.ndarray:
    """Eval-mode forward pass of EmotionMLP (dropout inactive, BatchNorm uses running stats)."""
    h = np.asarray(x, dtype=np.float64)
    for i in range(3):
        h = h @ w[f"W{i}"].T + w[f"b{i}"]
        h = _bn(h, w[f"bn{i}_gamma"], w[f"bn{i}_beta"], w[f"bn{i}_mean"], w[f"bn{i}_var"], eps)
        h = np.maximum(h, 0)
    logits = h @ w["W3"].T + w["b3"]
    logits -= logits.max(axis=1, keepdims=True)
    e = np.exp(logits)
    return e / e.sum(axis=1, keepdims=True)


class VoiceMLPAdapter:
    def __init__(self, model_dir: str | os.PathLike):
        d = Path(model_dir)
        self.meta = json.loads((d / "voice_model_meta.json").read_text())
        ver = self.meta.get("feature_verification") or {}
        if not ver.get("passed") or not self.meta.get("base44_config"):
            raise RuntimeError("voice model export has no passed feature verification; refusing to load")
        with np.load(d / "voice_model.npz") as z:
            self.weights = {k: z[k] for k in z.files}
        self.labels: list[str] = self.meta["labels"]
        self.feature_order: list[str] = self.meta["feature_order"]
        self.mean = np.asarray(self.meta["scaler_mean"], dtype=np.float64)
        self.scale = np.asarray(self.meta["scaler_scale"], dtype=np.float64)
        self.name = self.meta.get("name", "voice-emotion-mlp")
        self.version = self.meta.get("version", "unknown")
        from app.adapters.voice_features import Base44Config

        self.cfg = Base44Config.from_dict(self.meta["base44_config"])
        self._check_versions(ver.get("versions") or {})

    @staticmethod
    def _check_versions(expected: dict) -> None:
        try:
            import librosa
            import parselmouth
        except ImportError as exc:
            raise RuntimeError("librosa / praat-parselmouth not installed (requirements-ml.txt)") from exc
        for name, mod in (("librosa", librosa), ("parselmouth", parselmouth)):
            want = expected.get(name)
            if want and mod.__version__ != want:
                log.warning("%s %s differs from the version used for feature verification (%s); "
                            "features may differ slightly", name, mod.__version__, want)

    def features(self, wav_path: str) -> np.ndarray:
        from app.adapters.voice_features import extract_base44, extract_frequency16, load_audio

        y, sr = load_audio(wav_path, self.cfg.sr)
        dur = len(y) / sr if sr else 0
        if dur < MIN_SECONDS:
            raise VoiceQualityError(f"Recording too short ({dur:.1f} s); speak for at least {MIN_SECONDS:.0f} s.")
        if float(np.sqrt(np.mean(y.astype(np.float64) ** 2))) < MIN_RMS:
            raise VoiceQualityError("The recording is silent or too quiet.")
        feats = extract_base44(y, self.cfg, sr=sr)
        if any(c.startswith(("Formant_", "SpectralFlux", "SpectralFlatness", "SpectralEntropy", "HNR"))
               for c in self.feature_order):
            feats.update(extract_frequency16(wav_path))
        if feats.get("F0_Mean", 0) == 0:
            raise VoiceQualityError("No voiced speech was detected in the recording.")
        x = np.array([[feats[c] for c in self.feature_order]], dtype=np.float64)
        return np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)

    def predict(self, wav_path: str) -> dict:
        x = (self.features(wav_path) - self.mean) / self.scale
        p = forward_numpy(self.weights, x, self.meta.get("bn_eps", 1e-5))[0]
        return {label: float(v) for label, v in zip(self.labels, p)}


def create() -> VoiceMLPAdapter:
    from app.core.config import get_settings

    d = get_settings().voice_model_dir or os.environ.get("VOICE_MODEL_DIR")
    if not d:
        raise RuntimeError("VOICE_MODEL_DIR is not set")
    return VoiceMLPAdapter(d)
