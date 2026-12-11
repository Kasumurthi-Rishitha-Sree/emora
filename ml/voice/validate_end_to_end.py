"""End-to-end validation of a trained voice-emotion model with the APP's feature extraction.

Use this when verify_features.py cannot reproduce every base feature exactly (for example the
F0/jitter features, whose original extraction script is missing). It answers the question that
matters for deployment: on held-out Test recordings, does the model behave the same when its
features come from the app's extraction instead of the original training CSV?

For every Test recording found under --audio-root it computes:
  A) original 44 features (CSV) + 16 frequency features from audio  -> the model's true Test score
  B) all 60 features from audio with the app's extraction (--config) -> what the app will do
and passes only if
  accuracy(B) >= accuracy(A) - MAX_ACC_DROP   and   share of identical predictions >= MIN_AGREEMENT.

Example:
  python ml/voice/validate_end_to_end.py --checkpoint emora_voice_emotion_mlp_60.pt \
      --scaler emora_voice_emotion_scaler.joblib --feature-order feature_order.json \
      --features-csv combined_features_44.csv --split-csv speaker_independent_split_corrected.csv \
      --audio-root ~/datasets --out ml/voice/artifacts
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.adapters.voice_features import BASE44, FREQUENCY16, Base44Config  # noqa: E402

MAX_ACC_DROP = 0.01
MIN_AGREEMENT = 0.90
# Closest reproduction found for the original extraction: everything except F0/jitter matches
# the CSV exactly; F0 via Praat (60-400 Hz) is within ~1 % of the CSV values.
DEFAULT_CONFIG = dict(sr=16000, trim_top_db=None, normalize=False, n_fft=2048, hop_length=512,
                      f0_method="praat", fmin=60.0, fmax=400.0, jitter="praat_local")
_CFG: Base44Config | None = None


def _features(path: str) -> dict:
    warnings.filterwarnings("ignore")
    from app.adapters.voice_features import decode_audio, extract_base44, extract_frequency16

    y, sr = decode_audio(path, _CFG.sr or 16000)
    return {"freq": extract_frequency16(y=y.astype(np.float64), sr=sr), "base": extract_base44(y, _CFG, sr=sr)}


def _init(cfg_dict):
    global _CFG
    _CFG = Base44Config.from_dict(cfg_dict)


def main():
    import pandas as pd
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

    from import_trained_model import LABELS, load_inputs, to_numpy_arrays
    from train_export import load_split, numeric

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--scaler", required=True)
    ap.add_argument("--feature-order", required=True)
    ap.add_argument("--features-csv", required=True)
    ap.add_argument("--split-csv", required=True)
    ap.add_argument("--audio-root", required=True)
    ap.add_argument("--config", help="JSON file with a Base44Config (default: the closest reproduction)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="ml/voice/artifacts")
    args = ap.parse_args()
    args.metadata = None

    _, sd, order, scaler, _ = load_inputs(args)
    arrays = to_numpy_arrays(sd)
    cfg = json.loads(Path(args.config).read_text()) if args.config else DEFAULT_CONFIG
    cfg = Base44Config.from_dict(cfg).as_dict()

    df = load_split(args.features_csv, args.split_csv)
    test = df[df["SplitNorm"] == "test"]
    idx = {p.name.casefold(): p for p in Path(args.audio_root).expanduser().rglob("*.wav")}
    test = test[test["File"].map(lambda f: Path(str(f)).name.casefold() in idx)].reset_index(drop=True)
    if test.empty:
        sys.exit("None of the Test recordings were found under --audio-root.")
    print(f"{len(test)} Test recordings found ({test['Group'].nunique()} speakers; "
          f"{test['Dataset'].value_counts().to_dict()}). Extracting features…")
    t0 = time.time()
    paths = [str(idx[Path(str(f)).name.casefold()]) for f in test["File"]]
    with Pool(args.workers, initializer=_init, initargs=(cfg,)) as pool:
        feats = pool.map(_features, paths, chunksize=8)
    print(f"  done in {time.time() - t0:.0f}s")

    freq = numeric(pd.DataFrame([f["freq"] for f in feats])[FREQUENCY16])
    app_base = numeric(pd.DataFrame([f["base"] for f in feats])[BASE44])
    csv_base = numeric(test[BASE44].reset_index(drop=True))
    y = test["Emotion"].map({e: i for i, e in enumerate(LABELS)}).to_numpy()

    from app.adapters.voice_mlp import forward_numpy

    def probs(base):
        X = pd.concat([base, freq], axis=1)[order].to_numpy(dtype=np.float64)
        return forward_numpy(arrays, (X - scaler.mean_) / scaler.scale_)

    pa, pb = probs(csv_base), probs(app_base)
    a, b = pa.argmax(1), pb.argmax(1)
    acc_a, acc_b = float(accuracy_score(y, a)), float(accuracy_score(y, b))
    agree = float((a == b).mean())
    passed = acc_b >= acc_a - MAX_ACC_DROP and agree >= MIN_AGREEMENT
    rel = {c: float(np.median(np.abs(app_base[c] - csv_base[c]) / (np.abs(csv_base[c]) + 1e-12)))
           for c in BASE44}

    def summary(pred):
        return {"accuracy": round(float(accuracy_score(y, pred)), 4),
                "macro_f1": round(float(f1_score(y, pred, average="macro", zero_division=0)), 4),
                "per_class": classification_report(y, pred, labels=list(range(5)), target_names=LABELS,
                                                   output_dict=True, zero_division=0),
                "confusion_matrix": confusion_matrix(y, pred, labels=list(range(5))).tolist(), "labels": LABELS}

    report = {
        "passed": passed, "config": cfg,
        "recordings": int(len(y)), "speakers": int(test["Group"].nunique()),
        "datasets": {k: int(v) for k, v in test["Dataset"].value_counts().items()},
        "accuracy_original_features": round(acc_a, 4), "accuracy_app_features": round(acc_b, 4),
        "macro_f1_original_features": round(float(f1_score(y, a, average="macro")), 4),
        "macro_f1_app_features": round(float(f1_score(y, b, average="macro")), 4),
        "prediction_agreement": round(agree, 4),
        "mean_max_probability_difference": round(float(np.abs(pa - pb).max(1).mean()), 4),
        "criteria": {"max_accuracy_drop": MAX_ACC_DROP, "min_agreement": MIN_AGREEMENT},
        "features_not_identical": {c: round(v, 5) for c, v in rel.items() if v > 1e-4},
        "test_metrics_original_features": summary(a), "test_metrics_app_features": summary(b),
        "versions": {m: __import__(m).__version__ for m in ("librosa", "parselmouth", "numpy")},
        "checkpoint": Path(args.checkpoint).name,
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "end_to_end_validation.json").write_text(json.dumps(report, indent=2))

    print(f"\nA) original 44 (CSV) + frequency16 : accuracy {acc_a:.4f}  macro F1 {report['macro_f1_original_features']:.4f}")
    print(f"B) app extraction for all 60       : accuracy {acc_b:.4f}  macro F1 {report['macro_f1_app_features']:.4f}")
    print(f"   identical predictions: {agree:.1%}   features not identical: {list(report['features_not_identical'])}")
    print(classification_report(y, b, labels=list(range(5)), target_names=LABELS, digits=3, zero_division=0))
    print(("PASSED" if passed else "NOT PASSED") + f" -> {out / 'end_to_end_validation.json'}")
    sys.exit(0 if passed else 2)


if __name__ == "__main__":
    main()
