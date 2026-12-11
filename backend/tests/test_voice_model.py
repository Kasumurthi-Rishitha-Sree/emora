"""Voice emotion pipeline: feature extraction, verification gate, adapter. Needs requirements-ml.txt."""

import ast
import io
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

librosa = pytest.importorskip("librosa")
pytest.importorskip("parselmouth")
sf = pytest.importorskip("soundfile")

from app.adapters.voice_features import BASE44, FREQUENCY16, Base44Config, extract_base44, extract_frequency16  # noqa: E402
from app.adapters.voice_mlp import VoiceMLPAdapter, VoiceQualityError, forward_numpy  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = Path("/mnt/user-data/uploads/17ba5585-frequency_feature_experiment.py")


def voice_like(path: Path, f0=140.0, seconds=1.6, sr=16000, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sr)) / sr
    pitch = f0 * (1 + 0.05 * np.sin(2 * np.pi * 3 * t))
    phase = 2 * np.pi * np.cumsum(pitch) / sr
    y = sum(np.sin(k * phase) / k for k in range(1, 8)) * 0.2
    y *= np.clip(np.sin(np.pi * t / seconds) * 2, 0, 1)  # onset/offset
    y += rng.normal(0, 0.003, len(y))
    sf.write(path, y.astype(np.float32), sr)
    return path


@pytest.mark.skipif(not ORIGINAL.exists(), reason="original experiment script not available")
def test_frequency_features_identical_to_original_code(tmp_path):
    src = ORIGINAL.read_text()
    tree = ast.parse(src)
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("safe_stats", "extract_frequency_features")]
    ns: dict = {"np": np, "librosa": librosa, "parselmouth": __import__("parselmouth")}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "orig", "exec"), ns)
    wav = voice_like(tmp_path / "a.wav")
    original = ns["extract_frequency_features"](wav)
    ours = extract_frequency16(wav)
    assert list(ours) == FREQUENCY16
    for k in FREQUENCY16:
        assert ours[k] == pytest.approx(original[k], rel=1e-9, abs=1e-12), k


def _fake_export(d: Path, passed=True, n_features=44):
    rng = np.random.default_rng(0)
    dims = [n_features, 512, 256, 128]
    arrays = {}
    for i in range(3):
        arrays[f"W{i}"] = rng.normal(0, 0.05, (dims[i + 1], dims[i]))
        arrays[f"b{i}"] = np.zeros(dims[i + 1])
        arrays[f"bn{i}_gamma"], arrays[f"bn{i}_beta"] = np.ones(dims[i + 1]), np.zeros(dims[i + 1])
        arrays[f"bn{i}_mean"], arrays[f"bn{i}_var"] = np.zeros(dims[i + 1]), np.ones(dims[i + 1])
    arrays["W3"], arrays["b3"] = rng.normal(0, 0.05, (5, 128)), np.zeros(5)
    np.savez(d / "voice_model.npz", **arrays)
    meta = {"name": "voice-emotion-mlp", "version": "test", "feature_order": BASE44,
            "labels": ["angry", "fear", "happy", "neutral", "sad"], "scaler_mean": [0.0] * 44,
            "scaler_scale": [1.0] * 44, "bn_eps": 1e-5,
            "base44_config": Base44Config(sr=16000, f0_method="yin", fmin=75, fmax=400).as_dict() if passed else None,
            "feature_verification": {"passed": passed, "versions": {}}}
    (d / "voice_model_meta.json").write_text(json.dumps(meta))


def test_adapter_refuses_unverified_export(tmp_path):
    _fake_export(tmp_path, passed=False)
    with pytest.raises(RuntimeError, match="no passed feature verification"):
        VoiceMLPAdapter(tmp_path)


def test_adapter_predicts_and_rejects_unusable_audio(tmp_path):
    _fake_export(tmp_path)
    a = VoiceMLPAdapter(tmp_path)
    probs = a.predict(str(voice_like(tmp_path / "v.wav")))
    assert set(probs) == {"angry", "fear", "happy", "neutral", "sad"} and sum(probs.values()) == pytest.approx(1)
    sf.write(tmp_path / "short.wav", np.zeros(4000, np.float32), 16000)
    with pytest.raises(VoiceQualityError, match="too short"):
        a.predict(str(tmp_path / "short.wav"))
    sf.write(tmp_path / "silent.wav", np.zeros(32000, np.float32), 16000)
    with pytest.raises(VoiceQualityError, match="silent"):
        a.predict(str(tmp_path / "silent.wav"))


def test_numpy_forward_matches_torch():
    torch = pytest.importorskip("torch")
    sys.path.insert(0, str(ROOT / "ml" / "voice"))
    from train_export import EmotionMLP

    m = EmotionMLP(44).eval()
    with torch.no_grad():
        for mod in m.network:
            if isinstance(mod, torch.nn.BatchNorm1d):
                mod.running_mean.uniform_(-1, 1)
                mod.running_var.uniform_(0.5, 2)
    sd = {k: v.numpy() for k, v in m.state_dict().items()}
    w = {}
    for li, (lin, bn) in enumerate([(0, 1), (4, 5), (8, 9)]):
        w[f"W{li}"], w[f"b{li}"] = sd[f"network.{lin}.weight"], sd[f"network.{lin}.bias"]
        w[f"bn{li}_gamma"], w[f"bn{li}_beta"] = sd[f"network.{bn}.weight"], sd[f"network.{bn}.bias"]
        w[f"bn{li}_mean"], w[f"bn{li}_var"] = sd[f"network.{bn}.running_mean"], sd[f"network.{bn}.running_var"]
    w["W3"], w["b3"] = sd["network.12.weight"], sd["network.12.bias"]
    x = np.random.default_rng(1).normal(size=(16, 44)).astype(np.float32)
    with torch.no_grad():
        ref = torch.softmax(m(torch.tensor(x)), 1).numpy()
    assert np.allclose(forward_numpy(w, x), ref, atol=1e-5)


def _make_dataset(root: Path, cfg: Base44Config, n=6, corrupt=None):
    import pandas as pd

    audio = root / "audio"
    audio.mkdir()
    rows = []
    emotions = ["angry", "fear", "happy", "neutral", "sad", "happy"]
    for i in range(n):
        p = voice_like(audio / f"clip_{i}.wav", f0=110 + 15 * i, seconds=1.4 + 0.1 * i, sr=22050, seed=i)
        feats = extract_base44(p, cfg)
        if corrupt:
            feats[corrupt] *= 1.5
        rows.append({"Dataset": "CREMA-D", "Speaker_ID": f"S{i}", "Emotion": emotions[i % 6],
                     "File": p.name, **feats})
    csv = root / "features.csv"
    pd.DataFrame(rows).to_csv(csv, index=False)
    return csv, audio


@pytest.mark.parametrize("corrupt", [None, "MFCC_03_Mean"])
def test_verification_recovers_settings_or_refuses(tmp_path, corrupt):
    hidden = Base44Config(sr=16000, trim_top_db=None, normalize=False, n_fft=1024, hop_length=256,
                          f0_method="yin", fmin=75.0, fmax=400.0, jitter="period_rel_diff")
    csv, audio = _make_dataset(tmp_path, hidden, corrupt=corrupt)
    out = tmp_path / "out"
    r = subprocess.run([sys.executable, str(ROOT / "ml" / "voice" / "verify_features.py"), "--csv", str(csv),
                        "--audio-root", str(audio), "--out", str(out), "--search-files", "6", "--verify-files", "6",
                        "--fast"], capture_output=True, text=True, timeout=900)
    report = json.loads((out / "feature_verification.json").read_text())
    if corrupt:
        assert r.returncode == 2 and report["passed"] is False and corrupt in report["failed_features"]
    else:
        assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
        assert report["passed"] is True
        c = report["config"]
        assert (c["sr"], c["n_fft"], c["hop_length"], c["f0_method"], c["jitter"]) == (16000, 1024, 256, "yin",
                                                                                       "period_rel_diff")


def test_import_trained_checkpoint_keeps_feature_order_by_name(tmp_path, monkeypatch):
    """An externally trained 60-feature checkpoint (frequency features in a different order than
    ours) is converted exactly, refused without verification, and fed features by name."""
    torch = pytest.importorskip("torch")
    joblib = pytest.importorskip("joblib")
    import pandas as pd
    from sklearn.preprocessing import StandardScaler

    sys.path.insert(0, str(ROOT / "ml" / "voice"))
    from train_export import EmotionMLP

    freq_model_order = FREQUENCY16[6:14] + FREQUENCY16[:6] + FREQUENCY16[14:]  # formants first, like the real model
    order = BASE44 + freq_model_order
    torch.manual_seed(0)
    model = EmotionMLP(60)
    model.eval()
    for mod in model.network:
        if isinstance(mod, torch.nn.BatchNorm1d):
            mod.running_mean.uniform_(-0.2, 0.2)
            mod.running_var.uniform_(0.5, 1.5)
    ckpt = tmp_path / "m.pt"
    torch.save({"state_dict": model.state_dict(), "input_size": 60,
                "classes": ["angry", "fear", "happy", "neutral", "sad"], "architecture": "EmotionMLP_512_256_128",
                "seed": 42}, ckpt)
    rng = np.random.default_rng(1)
    scaler = StandardScaler().fit(pd.DataFrame(rng.normal(3, 2, (50, 60)), columns=order))
    joblib.dump(scaler, tmp_path / "s.joblib")
    (tmp_path / "order.json").write_text(json.dumps(order))

    def run(*extra):
        return subprocess.run([sys.executable, str(ROOT / "ml/voice/import_trained_model.py"), "--checkpoint", str(ckpt),
                               "--scaler", str(tmp_path / "s.joblib"), "--feature-order", str(tmp_path / "order.json"),
                               "--out", str(tmp_path / "out"), *extra], capture_output=True, text=True)

    r = run()
    assert r.returncode == 0, r.stderr
    assert "numpy output matches PyTorch" in r.stdout and "refuse to load" in r.stdout
    with pytest.raises(RuntimeError, match="no passed feature verification"):
        VoiceMLPAdapter(tmp_path / "out")

    ver = {"passed": True, "files_checked": 3, "versions": {},
           "config": Base44Config(sr=16000, f0_method="yin", fmin=75, fmax=400).as_dict()}
    (tmp_path / "ver.json").write_text(json.dumps(ver))
    assert run("--verification", str(tmp_path / "ver.json")).returncode == 0
    a = VoiceMLPAdapter(tmp_path / "out")
    assert a.feature_order == order

    # features are placed by NAME: give every feature a distinct value and check the vector
    canon = BASE44 + FREQUENCY16
    import app.adapters.voice_features as vf
    monkeypatch.setattr(vf, "extract_base44", lambda y, cfg, sr=None: {c: float(canon.index(c) + 1) for c in BASE44})
    monkeypatch.setattr(vf, "extract_frequency16", lambda p: {c: float(canon.index(c) + 1) for c in FREQUENCY16})
    x = a.features(str(voice_like(tmp_path / "v.wav")))[0]
    assert x.tolist() == [float(canon.index(c) + 1) for c in order]

    # and the converted model gives the same probabilities as the PyTorch checkpoint
    xs = (x - scaler.mean_) / scaler.scale_
    with torch.no_grad():
        want = torch.softmax(model(torch.tensor(xs[None], dtype=torch.float32)), 1).numpy()[0]
    got = a.predict(str(tmp_path / "v.wav"))
    assert [got[k] for k in ["angry", "fear", "happy", "neutral", "sad"]] == pytest.approx(want.tolist(), abs=1e-4)


def test_importer_rejects_mismatched_scaler(tmp_path):
    torch = pytest.importorskip("torch")
    joblib = pytest.importorskip("joblib")
    from sklearn.preprocessing import StandardScaler

    sys.path.insert(0, str(ROOT / "ml" / "voice"))
    from train_export import EmotionMLP

    torch.save({"state_dict": EmotionMLP(60).state_dict()}, tmp_path / "m.pt")
    joblib.dump(StandardScaler().fit(np.random.default_rng(0).normal(size=(10, 44))), tmp_path / "s.joblib")
    (tmp_path / "order.json").write_text(json.dumps(BASE44 + FREQUENCY16))
    r = subprocess.run([sys.executable, str(ROOT / "ml/voice/import_trained_model.py"), "--checkpoint",
                        str(tmp_path / "m.pt"), "--scaler", str(tmp_path / "s.joblib"), "--feature-order",
                        str(tmp_path / "order.json"), "--out", str(tmp_path / "out")], capture_output=True, text=True)
    assert r.returncode != 0 and "Refusing to import" in r.stderr
    assert not (tmp_path / "out").exists()
