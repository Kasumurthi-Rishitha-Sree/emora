"""Acoustic feature extraction for the 5-class voice emotion model.

Two groups, in the exact column order used for training:

* BASE44: the 44 "original" features of combined_features_44.csv. The script that
  produced that CSV has not been found, so the extraction is parameterised
  (Base44Config). A configuration may only be used once ml/voice/verify_features.py
  has shown that it reproduces the CSV values on the original recordings.
* FREQUENCY16: copied unchanged from frequency_feature_experiment.py
  (extract_frequency_features): spectral flux/flatness/entropy, formants F1-F4
  (Praat Burg) and HNR.

Requires librosa and praat-parselmouth (see requirements-ml.txt)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

BASE44 = [
    "F0_Mean", "F0_Median", "F0_Std", "F0_Variance", "F0_Min", "F0_Max", "F0_Range", "Jitter",
    *[f"MFCC_{i:02d}_{s}" for i in range(1, 14) for s in ("Mean", "Std")],
    "RMS_Mean", "RMS_Std", "ZCR_Mean", "ZCR_Std",
    "SpectralCentroid_Mean", "SpectralCentroid_Std", "SpectralBandwidth_Mean", "SpectralBandwidth_Std",
    "SpectralRolloff_Mean", "SpectralRolloff_Std",
]
FREQUENCY16 = [
    "SpectralFlux_Mean", "SpectralFlux_Std", "SpectralFlatness_Mean", "SpectralFlatness_Std",
    "SpectralEntropy_Mean", "SpectralEntropy_Std",
    *[f"Formant_F{i}_{s}" for i in range(1, 5) for s in ("Mean", "Std")],
    "HNR_Mean", "HNR_Std",
]
assert len(BASE44) == 44 and len(FREQUENCY16) == 16


@dataclass
class Base44Config:
    sr: int | None = 22050            # None = keep the file's native rate
    trim_top_db: float | None = None  # librosa.effects.trim threshold; None = no trimming
    normalize: bool = False           # peak-normalise before extraction
    n_fft: int = 2048
    hop_length: int = 512
    f0_method: str = "pyin"           # pyin | yin | praat
    fmin: float = 65.4
    fmax: float = 2093.0
    jitter: str = "f0_rel_diff"       # f0_rel_diff | period_rel_diff | praat_local
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Base44Config":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


def load_audio(path: str, sr: int | None) -> tuple[np.ndarray, int]:
    import librosa

    y, s = librosa.load(str(path), sr=sr, mono=True)
    return y, int(s)


class AudioDecodeError(Exception):
    pass


def _decode_av(path: str) -> tuple[np.ndarray, int]:
    import av  # PyAV, installed with faster-whisper; reads webm/opus, ogg, mp4/aac, wav

    with av.open(str(path)) as container:
        stream = next(s for s in container.streams if s.type == "audio")
        rate = stream.codec_context.sample_rate or stream.rate
        resampler = av.AudioResampler(format="flt", layout="mono", rate=rate)
        chunks = []
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        raise AudioDecodeError("no audio frames")
    return np.concatenate(chunks).astype(np.float32), int(rate)


def _decode_ffmpeg(path: str) -> tuple[np.ndarray, int]:
    import shutil
    import subprocess

    exe = shutil.which("ffmpeg")
    if not exe:
        raise AudioDecodeError("ffmpeg not installed")
    rate = 48000
    proc = subprocess.run([exe, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
                          capture_output=True, timeout=60)
    if proc.returncode != 0 or not proc.stdout:
        raise AudioDecodeError(proc.stderr.decode(errors="replace")[:200] or "ffmpeg failed")
    return np.frombuffer(proc.stdout, dtype=np.float32).copy(), rate


def decode_audio(path: str, target_sr: int = 16000) -> tuple[np.ndarray, int]:
    """Any browser recording (webm/opus, ogg, mp4, wav) -> mono float32 at target_sr.
    Resampling uses librosa's default (soxr_hq), the same as librosa.load(sr=16000) used for
    the training features."""
    import librosa
    import soundfile as sf

    errors = []
    y = rate = None
    try:
        data, rate = sf.read(str(path), dtype="float32", always_2d=True)
        y = data.mean(axis=1)
    except Exception as exc:  # noqa: BLE001 - not a format libsndfile reads
        errors.append(f"soundfile: {type(exc).__name__}")
        for decoder in (_decode_av, _decode_ffmpeg):
            try:
                y, rate = decoder(path)
                break
            except Exception as exc2:  # noqa: BLE001
                errors.append(f"{decoder.__name__[8:]}: {type(exc2).__name__}")
    if y is None:
        raise AudioDecodeError("could not decode the recording (" + "; ".join(errors) + ")")
    if rate != target_sr:
        y = librosa.resample(y, orig_sr=rate, target_sr=target_sr)
    return np.ascontiguousarray(y, dtype=np.float32), target_sr


def _prep(y: np.ndarray, cfg: Base44Config) -> np.ndarray:
    import librosa

    if cfg.trim_top_db is not None:
        y, _ = librosa.effects.trim(y, top_db=cfg.trim_top_db)
    if cfg.normalize:
        peak = float(np.max(np.abs(y))) if len(y) else 0.0
        if peak > 0:
            y = y / peak
    return y


def _ms(x) -> tuple[float, float]:
    x = np.asarray(x, dtype=float).ravel()
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return 0.0, 0.0
    return float(np.mean(x)), float(np.std(x))


def spectral_part(y: np.ndarray, sr: int, cfg: Base44Config) -> dict:
    """MFCC, RMS, ZCR, centroid, bandwidth, rolloff (36 features)."""
    import librosa

    n_fft, hop = cfg.n_fft, cfg.hop_length
    out: dict[str, float] = {}
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13, n_fft=n_fft, hop_length=hop)
    for i in range(13):
        out[f"MFCC_{i + 1:02d}_Mean"], out[f"MFCC_{i + 1:02d}_Std"] = _ms(mfcc[i])
    out["RMS_Mean"], out["RMS_Std"] = _ms(librosa.feature.rms(y=y, frame_length=n_fft, hop_length=hop)[0])
    out["ZCR_Mean"], out["ZCR_Std"] = _ms(librosa.feature.zero_crossing_rate(y, frame_length=n_fft, hop_length=hop)[0])
    out["SpectralCentroid_Mean"], out["SpectralCentroid_Std"] = _ms(
        librosa.feature.spectral_centroid(y=y, sr=sr, n_fft=n_fft, hop_length=hop)[0])
    out["SpectralBandwidth_Mean"], out["SpectralBandwidth_Std"] = _ms(
        librosa.feature.spectral_bandwidth(y=y, sr=sr, n_fft=n_fft, hop_length=hop)[0])
    out["SpectralRolloff_Mean"], out["SpectralRolloff_Std"] = _ms(
        librosa.feature.spectral_rolloff(y=y, sr=sr, n_fft=n_fft, hop_length=hop)[0])
    return out


def f0_track(y: np.ndarray, sr: int, cfg: Base44Config) -> np.ndarray:
    """Voiced F0 values (Hz) in time order."""
    import librosa

    if cfg.f0_method == "pyin":
        f0, voiced, _ = librosa.pyin(y, fmin=cfg.fmin, fmax=cfg.fmax, sr=sr, frame_length=cfg.n_fft,
                                     hop_length=cfg.hop_length)
        f0 = f0[voiced & np.isfinite(f0)] if voiced is not None else f0[np.isfinite(f0)]
    elif cfg.f0_method == "yin":
        f0 = librosa.yin(y, fmin=cfg.fmin, fmax=cfg.fmax, sr=sr, frame_length=cfg.n_fft, hop_length=cfg.hop_length)
        f0 = f0[np.isfinite(f0)]
    elif cfg.f0_method == "praat":
        import parselmouth

        pitch = parselmouth.Sound(y.astype(np.float64), sampling_frequency=sr).to_pitch(
            pitch_floor=cfg.fmin, pitch_ceiling=cfg.fmax)
        f0 = pitch.selected_array["frequency"]
        f0 = f0[f0 > 0]
    else:
        raise ValueError(f"unknown f0_method {cfg.f0_method}")
    return np.asarray(f0, dtype=float)


def jitter_value(f0: np.ndarray, y: np.ndarray, sr: int, cfg: Base44Config) -> float:
    if cfg.jitter == "f0_rel_diff":
        return float(np.mean(np.abs(np.diff(f0))) / np.mean(f0)) if len(f0) > 1 and np.mean(f0) > 0 else 0.0
    if cfg.jitter == "period_rel_diff":
        periods = 1.0 / f0[f0 > 0]
        return float(np.mean(np.abs(np.diff(periods))) / np.mean(periods)) if len(periods) > 1 else 0.0
    if cfg.jitter == "praat_local":
        import parselmouth
        from parselmouth.praat import call

        snd = parselmouth.Sound(y.astype(np.float64), sampling_frequency=sr)
        pp = call(snd, "To PointProcess (periodic, cc)", cfg.fmin, cfg.fmax)
        v = call(pp, "Get jitter (local)", 0, 0, 0.0001, 0.02, 1.3)
        return float(v) if np.isfinite(v) else 0.0
    raise ValueError(f"unknown jitter {cfg.jitter}")


def f0_part(y: np.ndarray, sr: int, cfg: Base44Config, f0: np.ndarray | None = None) -> dict:
    f0 = f0_track(y, sr, cfg) if f0 is None else f0
    if len(f0) == 0:
        stats = dict.fromkeys(["F0_Mean", "F0_Median", "F0_Std", "F0_Variance", "F0_Min", "F0_Max", "F0_Range"], 0.0)
    else:
        stats = {"F0_Mean": float(np.mean(f0)), "F0_Median": float(np.median(f0)), "F0_Std": float(np.std(f0)),
                 "F0_Variance": float(np.var(f0)), "F0_Min": float(np.min(f0)), "F0_Max": float(np.max(f0)),
                 "F0_Range": float(np.max(f0) - np.min(f0))}
    stats["Jitter"] = jitter_value(f0, y, sr, cfg) if len(f0) else 0.0
    return stats


def extract_base44(path_or_audio, cfg: Base44Config, sr: int | None = None) -> dict:
    if isinstance(path_or_audio, (str, bytes)) or hasattr(path_or_audio, "__fspath__"):
        y, sr = load_audio(path_or_audio, cfg.sr)
    else:
        y = path_or_audio
        assert sr is not None
    y = _prep(y, cfg)
    feats = {**f0_part(y, sr, cfg), **spectral_part(y, sr, cfg)}
    return {k: feats[k] for k in BASE44}


# ---------------------------------------------------------------------------
# FREQUENCY16: logic copied unchanged from frequency_feature_experiment.py
# ---------------------------------------------------------------------------

def _safe_stats(values):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) == 0:
        return 0.0, 0.0
    return float(np.mean(values)), float(np.std(values))


def extract_frequency16(audio_path=None, y=None, sr=None) -> dict:
    import librosa
    import parselmouth

    if y is None:
        y, sr = librosa.load(str(audio_path), sr=16000, mono=True)
    if len(y) < 1024:
        raise ValueError("Recording too short.")
    features: dict[str, float] = {}
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=512))
    normalized = S / (np.sum(S, axis=0, keepdims=True) + 1e-10)
    spectral_difference = np.diff(normalized, axis=1)
    flux = np.sqrt(np.sum(np.maximum(spectral_difference, 0) ** 2, axis=0))
    features["SpectralFlux_Mean"], features["SpectralFlux_Std"] = _safe_stats(flux)
    flatness = librosa.feature.spectral_flatness(S=S)[0]
    features["SpectralFlatness_Mean"], features["SpectralFlatness_Std"] = _safe_stats(flatness)
    probabilities = S / (np.sum(S, axis=0, keepdims=True) + 1e-10)
    entropy = -np.sum(probabilities * np.log2(probabilities + 1e-10), axis=0)
    entropy = entropy / np.log2(S.shape[0])
    features["SpectralEntropy_Mean"], features["SpectralEntropy_Std"] = _safe_stats(entropy)
    sound = parselmouth.Sound(y, sampling_frequency=sr)
    formant = sound.to_formant_burg(time_step=0.01, max_number_of_formants=5, maximum_formant=5500,
                                    window_length=0.025, pre_emphasis_from=50)
    formant_values = {f"F{i}": [] for i in range(1, 5)}
    for frame in range(1, formant.get_number_of_frames() + 1):
        t = formant.get_time_from_frame_number(frame)
        for i in range(1, 5):
            value = formant.get_value_at_time(i, t)
            if value is not None and np.isfinite(value) and 150 < value < 5500:
                formant_values[f"F{i}"].append(value)
    for i in range(1, 5):
        mean, std = _safe_stats(formant_values[f"F{i}"])
        features[f"Formant_F{i}_Mean"] = mean
        features[f"Formant_F{i}_Std"] = std
    harmonicity = sound.to_harmonicity_cc(time_step=0.01, minimum_pitch=75, silence_threshold=0.1,
                                          periods_per_window=1.0)
    hnr_values = np.asarray(harmonicity.values[0], dtype=float)
    hnr_values = hnr_values[np.isfinite(hnr_values) & (hnr_values > -100) & (hnr_values < 100)]
    features["HNR_Mean"], features["HNR_Std"] = _safe_stats(hnr_values)
    return {k: features[k] for k in FREQUENCY16}
