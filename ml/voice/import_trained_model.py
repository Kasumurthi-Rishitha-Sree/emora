"""Import an already-trained EMORA voice-emotion MLP (PyTorch .pt + sklearn scaler) into
the format the backend loads (voice_model.npz + voice_model_meta.json).

It does NOT retrain anything. It:
  1. loads the checkpoint, scaler and feature order, and checks they agree;
  2. converts the weights to numpy and checks the numpy forward pass equals PyTorch;
  3. optionally evaluates once on the held-out Test speakers (needs their audio for the
     16 frequency features, since the cache only covers Train);
  4. embeds the feature verification from verify_features.py. Without a PASSED verification
     the backend refuses to load the model, so no prediction is made from unverified features.

Example (from the repo root, backend venv active):
  python ml/voice/import_trained_model.py \
      --checkpoint emora_voice_emotion_mlp_60.pt --scaler emora_voice_emotion_scaler.joblib \
      --feature-order feature_order.json --metadata model_metadata.json \
      --verification ml/voice/out/feature_verification.json \
      --features-csv combined_features_44.csv --split-csv speaker_independent_split_corrected.csv \
      --audio-root ~/datasets --out backend/models/voice
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.adapters.voice_features import BASE44, FREQUENCY16  # noqa: E402
from app.adapters.voice_mlp import forward_numpy  # noqa: E402

LABELS = ["angry", "fear", "happy", "neutral", "sad"]


def load_inputs(args):
    import joblib
    import torch

    ckpt = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
    sd = ckpt["state_dict"] if isinstance(ckpt, dict) and "state_dict" in ckpt else ckpt
    order = json.loads(Path(args.feature_order).read_text())
    scaler = joblib.load(args.scaler)
    meta_in = json.loads(Path(args.metadata).read_text()) if args.metadata else {}

    problems = []
    if sorted(order) != sorted(BASE44 + FREQUENCY16) and sorted(order) != sorted(BASE44):
        problems.append("feature order is not the 44 base (+16 frequency) features")
    if len(set(order)) != len(order):
        problems.append("feature order has duplicates")
    names_in = list(getattr(scaler, "feature_names_in_", order))
    if names_in != order:
        problems.append("scaler feature names differ from feature_order.json")
    if scaler.mean_.shape[0] != len(order):
        problems.append("scaler size differs from feature count")
    if sd["network.0.weight"].shape[1] != len(order):
        problems.append("model input size differs from feature count")
    labels = (ckpt.get("classes") if isinstance(ckpt, dict) else None) or meta_in.get("classes") or LABELS
    if list(labels) != LABELS or sd["network.12.weight"].shape[0] != 5:
        problems.append(f"labels must be {LABELS}, got {labels}")
    if problems:
        sys.exit("Refusing to import:\n  - " + "\n  - ".join(problems))
    return ckpt, sd, order, scaler, meta_in


def to_numpy_arrays(sd) -> dict:
    s = {k: v.detach().cpu().numpy() for k, v in sd.items()}
    arrays = {}
    for li, (lin, bn) in enumerate([(0, 1), (4, 5), (8, 9)]):
        arrays[f"W{li}"], arrays[f"b{li}"] = s[f"network.{lin}.weight"], s[f"network.{lin}.bias"]
        arrays[f"bn{li}_gamma"], arrays[f"bn{li}_beta"] = s[f"network.{bn}.weight"], s[f"network.{bn}.bias"]
        arrays[f"bn{li}_mean"], arrays[f"bn{li}_var"] = s[f"network.{bn}.running_mean"], s[f"network.{bn}.running_var"]
    arrays["W3"], arrays["b3"] = s["network.12.weight"], s["network.12.bias"]
    return arrays


def torch_probs(sd, n_in, X):
    import torch

    from train_export import EmotionMLP

    m = EmotionMLP(n_in)
    m.load_state_dict(sd)
    m.eval()
    with torch.no_grad():
        return torch.softmax(m(torch.tensor(X, dtype=torch.float32)), 1).numpy()


def evaluate_test(args, order, scaler, arrays):
    import pandas as pd
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

    from train_export import frequency_for, load_split, numeric

    df = load_split(args.features_csv, args.split_csv)
    test = df[df["SplitNorm"] == "test"].reset_index(drop=True)
    if test.empty:
        sys.exit("No Test rows found in the split CSV.")
    parts = [numeric(test[[c for c in order if c in BASE44]].reset_index(drop=True))]
    if any(c in FREQUENCY16 for c in order):
        parts.append(frequency_for(test, args.frequency_cache, args.audio_root))
    X = pd.concat(parts, axis=1)[order].to_numpy(dtype=np.float64)
    y = test["Emotion"].map({e: i for i, e in enumerate(LABELS)}).to_numpy()
    probs = forward_numpy(arrays, (X - scaler.mean_) / scaler.scale_)
    pred = probs.argmax(1)
    metrics = {
        "split": "held-out Test speakers (not used for training, per model_metadata.json)",
        "recordings": int(len(y)), "speakers": int(test["Group"].nunique()),
        "accuracy": round(float(accuracy_score(y, pred)), 4),
        "macro_f1": round(float(f1_score(y, pred, average="macro", zero_division=0)), 4),
        "per_class": classification_report(y, pred, labels=list(range(5)), target_names=LABELS,
                                           output_dict=True, zero_division=0),
        "confusion_matrix": confusion_matrix(y, pred, labels=list(range(5))).tolist(),
        "labels": LABELS,
    }
    print(f"\nTEST ({metrics['recordings']} recordings, {metrics['speakers']} speakers): "
          f"accuracy {metrics['accuracy']:.4f}  macro F1 {metrics['macro_f1']:.4f}")
    print(classification_report(y, pred, labels=list(range(5)), target_names=LABELS, digits=4, zero_division=0))
    print("Confusion matrix (rows = true, cols = predicted):", LABELS)
    for row in metrics["confusion_matrix"]:
        print("  ", row)
    return metrics


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--scaler", required=True)
    ap.add_argument("--feature-order", required=True)
    ap.add_argument("--metadata")
    ap.add_argument("--verification", help="feature_verification.json from verify_features.py")
    ap.add_argument("--validation", help="end_to_end_validation.json from validate_end_to_end.py "
                                         "(used when exact feature verification is not possible)")
    ap.add_argument("--features-csv", help="combined_features_44.csv (for the Test evaluation)")
    ap.add_argument("--split-csv", help="speaker_independent_split_corrected.csv (for the Test evaluation)")
    ap.add_argument("--frequency-cache", help="frequency_features_cache.csv (optional; covers Train only)")
    ap.add_argument("--audio-root", help="folder containing the CREMA-D / RAVDESS .wav files")
    ap.add_argument("--out", default=str(ROOT / "backend" / "models" / "voice"))
    args = ap.parse_args()

    ckpt, sd, order, scaler, meta_in = load_inputs(args)
    arrays = to_numpy_arrays(sd)

    rng = np.random.default_rng(0)
    Xr = rng.normal(size=(256, len(order)))
    assert np.allclose(forward_numpy(arrays, Xr), torch_probs(sd, len(order), Xr), atol=1e-4), \
        "numpy conversion does not match PyTorch"
    print(f"Checkpoint OK: {len(order)} features, labels {LABELS}; numpy output matches PyTorch.")

    metrics = None
    if args.features_csv and args.split_csv:
        metrics = evaluate_test(args, order, scaler, arrays)
    else:
        print("No --features-csv/--split-csv: skipping the held-out Test evaluation.")

    verification = json.loads(Path(args.verification).read_text()) if args.verification else None
    passed = bool(verification and verification.get("passed"))
    validation = json.loads(Path(args.validation).read_text()) if args.validation else None
    v_passed = bool(validation and validation.get("passed"))
    if v_passed and validation.get("checkpoint") not in (None, Path(args.checkpoint).name):
        sys.exit("The end-to-end validation was made for a different checkpoint.")
    if metrics is None and v_passed:
        metrics = validation["test_metrics_app_features"]

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / "voice_model.npz", **arrays)
    meta = {
        "name": "voice-emotion-mlp",
        "version": f"{len(order)}f-imported-{time.strftime('%Y%m%d-%H%M%S')}",
        "feature_set": "44+frequency16" if len(order) == 60 else "44",
        "feature_order": order, "labels": LABELS,
        "scaler_mean": scaler.mean_.tolist(), "scaler_scale": scaler.scale_.tolist(), "bn_eps": 1e-5,
        "base44_config": verification["config"] if passed else (validation["config"] if v_passed else None),
        "feature_verification": {"passed": passed,
                                 "files_checked": verification.get("files_checked", 0) if verification else 0,
                                 "versions": verification.get("versions") if verification else None},
        "end_to_end_validation": ({k: validation[k] for k in (
            "passed", "recordings", "speakers", "datasets", "accuracy_original_features", "accuracy_app_features",
            "macro_f1_original_features", "macro_f1_app_features", "prediction_agreement",
            "features_not_identical", "criteria", "versions")} if validation else None),
        "test_metrics": metrics,
        "training": {k: meta_in.get(k) for k in ("training_data", "training_recordings", "epochs", "batch_size",
                                                 "learning_rate", "weight_decay", "focal_gamma",
                                                 "fear_weight_multiplier", "sad_weight_multiplier",
                                                 "independent_test_used") if k in meta_in},
        "source_checkpoint": {"file": Path(args.checkpoint).name,
                              "architecture": ckpt.get("architecture") if isinstance(ckpt, dict) else None,
                              "seed": ckpt.get("seed") if isinstance(ckpt, dict) else None},
    }
    (out / "voice_model_meta.json").write_text(json.dumps(meta, indent=2))
    print(f"\nWrote {out}/voice_model.npz and voice_model_meta.json")
    if passed:
        print("Feature verification PASSED: the backend will load this model.")
    elif v_passed:
        print("End-to-end validation PASSED (features reproduced, not identical): the backend will load this model.")
    else:
        print("NOTE: no PASSED feature verification or end-to-end validation embedded, so the backend will refuse\n"
              "      to load this model. Run verify_features.py or validate_end_to_end.py first.")


if __name__ == "__main__":
    main()
