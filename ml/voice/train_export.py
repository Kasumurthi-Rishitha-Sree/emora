"""Train the final 5-class voice emotion model, evaluate it ONCE on the held-out
test speakers, and export it for the EMORA backend.

Same model and training recipe as frequency_feature_experiment.py (EmotionMLP,
StandardScaler, weighted focal loss, fear x2.25 / sad x1.5 class weights, AdamW,
early stopping on mean fear/sad F1). The only difference: instead of 5 folds,
one group of training speakers (about 1/7) is held aside for early stopping, and
the resulting single model is evaluated on the untouched Test split.

    python ml/voice/train_export.py --features-csv combined_features_44.csv \
        --split-csv speaker_independent_split_corrected.csv \
        --feature-set original44 --out ml/voice/artifacts

For --feature-set original_plus_frequency also pass --freq-cache and --audio-root
(test-set frequency features are computed from the audio with the original code).
"""

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, TensorDataset

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.adapters.voice_features import BASE44, FREQUENCY16, extract_frequency16  # noqa: E402

EMOTIONS = ["angry", "fear", "happy", "neutral", "sad"]
SEED, EPOCHS, PATIENCE, BATCH_SIZE, LR, GAMMA = 42, 120, 15, 256, 0.0007, 1.0


def set_seed(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    try:
        torch.use_deterministic_algorithms(True, warn_only=True)
    except Exception:  # noqa: BLE001
        pass


class EmotionMLP(nn.Module):
    def __init__(self, input_size):
        super().__init__()
        self.network = nn.Sequential(
            nn.Linear(input_size, 512), nn.BatchNorm1d(512), nn.ReLU(), nn.Dropout(0.40),
            nn.Linear(512, 256), nn.BatchNorm1d(256), nn.ReLU(), nn.Dropout(0.35),
            nn.Linear(256, 128), nn.BatchNorm1d(128), nn.ReLU(), nn.Dropout(0.25),
            nn.Linear(128, 5),
        )

    def forward(self, x):
        return self.network(x)


class WeightedFocalLoss(nn.Module):
    def __init__(self, weights, gamma=1.0):
        super().__init__()
        self.register_buffer("weights", weights)
        self.gamma = gamma

    def forward(self, logits, targets):
        ce = F.cross_entropy(logits, targets, reduction="none")
        pt = torch.exp(-ce)
        return (self.weights[targets] * ((1 - pt) ** self.gamma) * ce).mean()


def load_split(features_csv, split_csv):
    df = pd.read_csv(features_csv)
    split_df = pd.read_csv(split_csv)
    keys = ["Dataset", "Speaker_ID", "File"]
    split_col = next(c for c in split_df.columns if c.strip().lower() in ["split", "set", "partition"])
    for c in keys:
        df[c] = df[c].astype(str).str.strip()
        split_df[c] = split_df[c].astype(str).str.strip()
    if "Emotion" in split_df.columns:
        split_df = split_df.drop(columns=["Emotion"])
    df = df.merge(split_df[keys + [split_col]], on=keys, how="inner", validate="one_to_one")
    df["Emotion"] = df["Emotion"].astype(str).str.strip().str.lower()
    df = df[df["Dataset"].str.lower().isin(["crema-d", "ravdess"]) & df["Emotion"].isin(EMOTIONS)].copy()
    df["SplitNorm"] = df[split_col].astype(str).str.strip().str.lower()
    df["Group"] = df["Dataset"].astype(str) + "_" + df["Speaker_ID"].astype(str)
    return df


def numeric(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan).fillna(0)


def frequency_for(rows: pd.DataFrame, cache_csv, audio_root) -> pd.DataFrame:
    """Train rows come from the original cache; any missing rows are computed from audio."""
    have = pd.DataFrame(columns=["File", *FREQUENCY16])
    if cache_csv:
        have = pd.read_csv(cache_csv)
        have["File"] = have["File"].astype(str)
    have = have.drop_duplicates("File").set_index("File")
    missing = [f for f in rows["File"] if f not in have.index]
    if missing:
        if not audio_root:
            sys.exit(f"{len(missing)} recordings need frequency features but --audio-root was not given.")
        idx = {p.name.casefold(): p for p in Path(audio_root).rglob("*.wav")}
        print(f"Computing frequency features for {len(missing)} recordings…")
        new = []
        for i, f in enumerate(missing, 1):
            p = idx.get(Path(f).name.casefold())
            if p is None:
                sys.exit(f"Audio not found for {f}")
            new.append({"File": f, **extract_frequency16(p)})
            if i % 200 == 0:
                print(f"  {i}/{len(missing)}")
        have = pd.concat([have, pd.DataFrame(new).set_index("File")])
    return numeric(have.loc[rows["File"], FREQUENCY16].reset_index(drop=True))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features-csv", required=True)
    ap.add_argument("--split-csv", required=True)
    ap.add_argument("--feature-set", choices=["original44", "original_plus_frequency"], default="original44")
    ap.add_argument("--freq-cache")
    ap.add_argument("--audio-root")
    ap.add_argument("--verification", default=None,
                    help="feature_verification.json from verify_features.py (embedded in the export)")
    ap.add_argument("--out", default="ml/voice/artifacts")
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    seed = args.seed
    set_seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    df = load_split(args.features_csv, args.split_csv)
    train = df[df["SplitNorm"] == "train"].reset_index(drop=True)
    test = df[df["SplitNorm"] == "test"].reset_index(drop=True)
    assert not set(train["Group"]) & set(test["Group"]), "speaker overlap between train and test"
    print(f"Train recordings: {len(train)}  Test recordings: {len(test)}")

    cols = list(BASE44)
    X_train, X_test = numeric(train[BASE44]), numeric(test[BASE44])
    if args.feature_set == "original_plus_frequency":
        cols += FREQUENCY16
        X_train = pd.concat([X_train, frequency_for(train, args.freq_cache, args.audio_root)], axis=1)
        X_test = pd.concat([X_test, frequency_for(test, args.freq_cache, args.audio_root)], axis=1)
    class_to_idx = {c: i for i, c in enumerate(EMOTIONS)}
    y_train = np.array([class_to_idx[v] for v in train["Emotion"]])
    y_test = np.array([class_to_idx[v] for v in test["Emotion"]])

    # hold out ~1/7 of training SPEAKERS for early stopping
    tr_idx, val_idx = next(StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=seed)
                           .split(X_train, y_train, train["Group"]))
    scaler = StandardScaler()
    Xtr = scaler.fit_transform(X_train.iloc[tr_idx]).astype(np.float32)
    Xval = scaler.transform(X_train.iloc[val_idx]).astype(np.float32)
    Xte = scaler.transform(X_test).astype(np.float32)
    ytr, yval = y_train[tr_idx], y_train[val_idx]

    counts = np.bincount(ytr, minlength=5)
    weights = len(ytr) / (5 * np.maximum(counts, 1))
    weights[class_to_idx["fear"]] *= 2.25
    weights[class_to_idx["sad"]] *= 1.5
    loss_fn = WeightedFocalLoss(torch.tensor(weights, dtype=torch.float32, device=device), GAMMA)
    gen = torch.Generator()
    gen.manual_seed(seed)
    loader = DataLoader(TensorDataset(torch.tensor(Xtr), torch.tensor(ytr, dtype=torch.long)),
                        batch_size=BATCH_SIZE, shuffle=True, generator=gen)
    model = EmotionMLP(len(cols)).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.0005)
    Xval_t = torch.tensor(Xval, device=device)
    best, best_state, wait, epoch = -1.0, None, 0, 0
    for epoch in range(EPOCHS):
        model.train()
        for xb, yb in loader:
            opt.zero_grad()
            loss_fn(model(xb.to(device)), yb.to(device)).backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            pred = model(Xval_t).argmax(1).cpu().numpy()
        score = (f1_score(yval == 1, pred == 1, zero_division=0) + f1_score(yval == 4, pred == 4, zero_division=0)) / 2
        if score > best:
            best, wait = score, 0
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        else:
            wait += 1
        if wait >= PATIENCE:
            break
    model.load_state_dict(best_state)
    model.eval()
    print(f"Stopped after {epoch + 1} epochs; best validation fear/sad F1 {best:.4f}")

    with torch.no_grad():
        probs = torch.softmax(model(torch.tensor(Xte, device=device)), 1).cpu().numpy()
    pred = probs.argmax(1)
    metrics = {
        "split": "held-out Test speakers (never used for training or early stopping)",
        "recordings": int(len(y_test)), "speakers": int(test["Group"].nunique()),
        "accuracy": round(float(accuracy_score(y_test, pred)), 4),
        "macro_f1": round(float(f1_score(y_test, pred, average="macro", zero_division=0)), 4),
        "per_class": classification_report(y_test, pred, labels=list(range(5)), target_names=EMOTIONS,
                                           output_dict=True, zero_division=0),
        "confusion_matrix": confusion_matrix(y_test, pred, labels=list(range(5))).tolist(),
        "labels": EMOTIONS,
    }
    print(f"\nTEST accuracy {metrics['accuracy']:.4f}  macro F1 {metrics['macro_f1']:.4f}")
    print(classification_report(y_test, pred, labels=list(range(5)), target_names=EMOTIONS, digits=4, zero_division=0))

    # ---- export: plain numpy weights so the server does not need PyTorch
    sd = {k: v.numpy() for k, v in model.state_dict().items()}
    arrays = {}
    for li, (lin, bn) in enumerate([(0, 1), (4, 5), (8, 9)]):
        arrays[f"W{li}"], arrays[f"b{li}"] = sd[f"network.{lin}.weight"], sd[f"network.{lin}.bias"]
        arrays[f"bn{li}_gamma"], arrays[f"bn{li}_beta"] = sd[f"network.{bn}.weight"], sd[f"network.{bn}.bias"]
        arrays[f"bn{li}_mean"], arrays[f"bn{li}_var"] = sd[f"network.{bn}.running_mean"], sd[f"network.{bn}.running_var"]
    arrays["W3"], arrays["b3"] = sd["network.12.weight"], sd["network.12.bias"]
    np.savez(out / "voice_model.npz", **arrays)
    verification = json.loads(Path(args.verification).read_text()) if args.verification else None
    meta = {
        "name": "voice-emotion-mlp", "version": time.strftime("%Y%m%d-%H%M%S"),
        "feature_set": args.feature_set, "feature_order": cols, "labels": EMOTIONS,
        "scaler_mean": scaler.mean_.tolist(), "scaler_scale": scaler.scale_.tolist(), "bn_eps": 1e-5,
        "base44_config": verification["config"] if verification else None,
        "feature_verification": {"passed": bool(verification and verification["passed"]),
                                 "files_checked": verification["files_checked"] if verification else 0,
                                 "versions": verification["versions"] if verification else None},
        "test_metrics": metrics,
        "training": {"train_recordings": int(len(tr_idx)), "early_stop_recordings": int(len(val_idx)),
                     "epochs": epoch + 1, "best_val_fear_sad_f1": round(best, 4), "torch": torch.__version__},
    }
    (out / "voice_model_meta.json").write_text(json.dumps(meta, indent=2))
    # self-check: numpy export reproduces the PyTorch output exactly
    from app.adapters.voice_mlp import forward_numpy

    np_probs = forward_numpy(np.load(out / "voice_model.npz"), Xte[:256], meta["bn_eps"])
    assert np.allclose(np_probs, probs[:256], atol=1e-4), "numpy export does not match PyTorch"
    print(f"Exported to {out}/voice_model.npz and voice_model_meta.json (numpy export matches PyTorch)")
    if not meta["feature_verification"]["passed"]:
        print("NOTE: no passed feature verification embedded; the EMORA backend will refuse to load this model.")


if __name__ == "__main__":
    main()
