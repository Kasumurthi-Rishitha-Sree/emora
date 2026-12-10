"""Recover and VERIFY the extraction that produced combined_features_44.csv.

The original extraction script is lost. This tool tries candidate settings
(sample rate, trimming, normalisation, frame sizes, F0 method and range, jitter
formula) on the original recordings, compares every value with the CSV, and only
writes a feature config if ALL 44 features are reproduced. Nothing is guessed:
if no candidate matches, it says so and writes nothing usable.

Run on the machine that has the audio:
    python ml/voice/verify_features.py --csv combined_features_44.csv \
        --audio-root "D:/rishi_prem" --out ml/voice/artifacts
"""

import argparse
import itertools
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.adapters.voice_features import (  # noqa: E402
    BASE44, Base44Config, _prep, f0_part, f0_track, load_audio, spectral_part,
)

SPECTRAL_COLS = [c for c in BASE44 if not c.startswith(("F0_", "Jitter"))]
F0_COLS = ["F0_Mean", "F0_Median", "F0_Std", "F0_Variance", "F0_Min", "F0_Max", "F0_Range"]
REL_TOL = 0.01     # a value "matches" within 1 % (absolute 1e-4 for values near 0)
PASS_SHARE = 0.95  # a feature is reproduced if >= 95 % of checked files match


def rel_err(a: float, b: float) -> float:
    return abs(a - b) / max(abs(b), 1e-4 / REL_TOL)


def index_audio(root: Path) -> dict[str, Path]:
    idx: dict[str, Path] = {}
    for p in root.rglob("*.wav"):
        idx.setdefault(p.name.casefold(), p)
    return idx


def pick_files(df: pd.DataFrame, idx: dict, n: int, seed: int) -> pd.DataFrame:
    df = df[df["File"].map(lambda f: Path(str(f)).name.casefold() in idx)]
    if df.empty:
        sys.exit("None of the CSV's recordings were found under --audio-root.")
    per_group = max(1, n // max(1, df.groupby(["Dataset", "Emotion"]).ngroups))
    sample = df.groupby(["Dataset", "Emotion"], group_keys=False).apply(
        lambda g: g.sample(min(len(g), per_group), random_state=seed))
    return sample.sample(min(n, len(sample)), random_state=seed).reset_index(drop=True)


def score(rows: list[dict], truth: pd.DataFrame, cols: list[str]) -> tuple[float, dict]:
    per_col = {}
    for c in cols:
        errs = [rel_err(r[c], float(t)) for r, t in zip(rows, truth[c])]
        per_col[c] = {"match_share": float(np.mean([e <= REL_TOL for e in errs])), "median_rel_err": float(np.median(errs)),
                      "p95_rel_err": float(np.percentile(errs, 95))}
    return float(np.median([v["median_rel_err"] for v in per_col.values()])), per_col


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--audio-root", required=True)
    ap.add_argument("--out", default="ml/voice/artifacts")
    ap.add_argument("--search-files", type=int, default=12, help="files used to search settings")
    ap.add_argument("--verify-files", type=int, default=150, help="files used for the final check")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--fast", action="store_true", help="skip pYIN in the search (much faster; for testing)")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(args.csv)
    df["Emotion"] = df["Emotion"].astype(str).str.lower().str.strip()
    idx = index_audio(Path(args.audio_root))
    print(f"Indexed {len(idx)} wav files")
    search = pick_files(df, idx, args.search_files, args.seed)
    t0 = time.time()

    # ---- Stage A: spectral features -> sample rate, trimming, normalisation, frame sizes
    cache: dict = {}

    def audio(path, sr):
        key = (path, sr)
        if key not in cache:
            cache[key] = load_audio(path, sr)
        return cache[key]

    best_a = None
    for sr, trim, norm, (n_fft, hop) in itertools.product(
            [22050, 16000, None, 44100, 48000], [None, 20, 25, 30, 40, 60], [False, True],
            [(2048, 512), (1024, 256), (512, 128), (2048, 256)]):
        cfg = Base44Config(sr=sr, trim_top_db=trim, normalize=norm, n_fft=n_fft, hop_length=hop)
        rows = []
        for f in search["File"]:
            y, s = audio(idx[Path(str(f)).name.casefold()], sr)
            rows.append(spectral_part(_prep(y, cfg), s, cfg))
        sc, _ = score(rows, search, SPECTRAL_COLS)
        if best_a is None or sc < best_a[0]:
            best_a = (sc, cfg)
    print(f"Stage A best: {best_a[1]} (median rel err {best_a[0]:.2e}) [{time.time() - t0:.0f}s]")
    base = best_a[1]

    # ---- Stage B: F0 method and range
    best_b = None
    for method, fmin, fmax in itertools.product(["praat", "yin"] + ([] if args.fast else ["pyin"]), [50.0, 60.0, 65.4, 75.0, 80.0],
                                                [400.0, 500.0, 600.0, 1000.0, 2093.0]):
        cfg = Base44Config(**{**base.as_dict(), "f0_method": method, "fmin": fmin, "fmax": fmax})
        rows = []
        try:
            for f in search["File"]:
                y, s = audio(idx[Path(str(f)).name.casefold()], cfg.sr)
                yy = _prep(y, cfg)
                f0 = f0_track(yy, s, cfg)
                rows.append(f0_part(yy, s, cfg, f0=f0))
        except Exception as exc:  # noqa: BLE001 - an invalid combination simply does not match
            print(f"  skip {method} {fmin}-{fmax}: {type(exc).__name__}")
            continue
        sc, _ = score(rows, search, F0_COLS)
        if best_b is None or sc < best_b[0]:
            best_b = (sc, cfg)
    print(f"Stage B best: {best_b[1].f0_method} {best_b[1].fmin}-{best_b[1].fmax} (median rel err {best_b[0]:.2e}) "
          f"[{time.time() - t0:.0f}s]")

    # ---- Stage C: jitter formula
    best_c = None
    for jit in ["f0_rel_diff", "period_rel_diff", "praat_local"]:
        cfg = Base44Config(**{**best_b[1].as_dict(), "jitter": jit})
        rows = []
        for f in search["File"]:
            y, s = audio(idx[Path(str(f)).name.casefold()], cfg.sr)
            yy = _prep(y, cfg)
            rows.append(f0_part(yy, s, cfg))
        sc, _ = score(rows, search, ["Jitter"])
        if best_c is None or sc < best_c[0]:
            best_c = (sc, cfg)
    final_cfg = best_c[1]
    print(f"Stage C best jitter: {final_cfg.jitter} (median rel err {best_c[0]:.2e})")

    # ---- Final verification on a larger, separate sample
    cache.clear()
    verify = pick_files(df, idx, args.verify_files, args.seed + 1)
    from app.adapters.voice_features import extract_base44

    rows = [extract_base44(idx[Path(str(f)).name.casefold()], final_cfg) for f in verify["File"]]
    _, per_col = score(rows, verify, BASE44)
    failed = [c for c, v in per_col.items() if v["match_share"] < PASS_SHARE]
    import librosa
    import parselmouth

    report = {
        "passed": not failed,
        "config": final_cfg.as_dict(),
        "files_checked": len(verify),
        "tolerance": {"relative": REL_TOL, "required_match_share": PASS_SHARE},
        "failed_features": failed,
        "per_feature": per_col,
        "versions": {"librosa": librosa.__version__, "parselmouth": parselmouth.__version__, "numpy": np.__version__},
        "seconds": round(time.time() - t0, 1),
    }
    (out / "feature_verification.json").write_text(json.dumps(report, indent=2))
    print("\nFeature                     match%   median rel err")
    for c, v in per_col.items():
        flag = "" if v["match_share"] >= PASS_SHARE else "   <-- NOT reproduced"
        print(f"{c:27s} {v['match_share'] * 100:6.1f}   {v['median_rel_err']:.2e}{flag}")
    if failed:
        print(f"\nNOT VERIFIED: {len(failed)} feature(s) could not be reproduced. The voice model must not be "
              f"deployed with this extraction. Report written to {out / 'feature_verification.json'}")
        sys.exit(2)
    print(f"\nVERIFIED: all 44 features reproduced on {len(verify)} recordings. "
          f"Config saved in {out / 'feature_verification.json'}")


if __name__ == "__main__":
    main()
