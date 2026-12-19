"""Prepare the files that let the browser run EMORA's face model on the user's own device.

Run once, with internet, from the backend folder:

    python scripts/prepare_browser_face_model.py

What it does
1. Downloads the official ONNX export of the same model the server uses (trpakov/vit-face-expression)
   plus its config files from Hugging Face.
2. Quantises it to 8-bit (about 4x smaller, ~87 MB instead of ~343 MB) with onnxruntime, if installed.
3. Downloads MediaPipe's small face detector (BlazeFace, ~0.2 MB).
4. Copies MediaPipe's WebAssembly files from frontend/node_modules.

Everything goes into frontend/public/models and frontend/public/mediapipe (git-ignored: the files are large).
If any step fails, the app simply keeps analysing frames on the server, as before.
"""

from __future__ import annotations

import json
import shutil
import sys
import urllib.request
from pathlib import Path

REPO = "trpakov/vit-face-expression"
BLAZE_URL = ("https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/"
             "float16/1/blaze_face_short_range.tflite")
ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "frontend" / "public"
MODEL_DIR = PUBLIC / "models" / "face" / "vit-face-expression"
DEFAULT_PREPROCESSOR = {
    "do_normalize": True, "do_rescale": True, "do_resize": True, "image_mean": [0.5, 0.5, 0.5],
    "image_std": [0.5, 0.5, 0.5], "resample": 2, "rescale_factor": 1 / 255,
    "size": {"height": 224, "width": 224}, "image_processor_type": "ViTImageProcessor",
}


def step(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def main() -> int:
    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        print("Please install huggingface_hub first:  pip install huggingface_hub")
        return 1

    (MODEL_DIR / "onnx").mkdir(parents=True, exist_ok=True)

    step("Downloading the model config")
    shutil.copy(hf_hub_download(REPO, "config.json"), MODEL_DIR / "config.json")
    try:
        shutil.copy(hf_hub_download(REPO, "preprocessor_config.json"), MODEL_DIR / "preprocessor_config.json")
    except Exception:  # noqa: BLE001 - fall back to the standard ViT preprocessing
        (MODEL_DIR / "preprocessor_config.json").write_text(json.dumps(DEFAULT_PREPROCESSOR, indent=2))
        print("   (no preprocessor_config.json in the repo; wrote the standard ViT one)")

    step("Downloading the ONNX model (about 343 MB, once)")
    fp32 = Path(hf_hub_download(REPO, "onnx/model.onnx"))

    dtype = "fp32"
    step("Quantising to 8-bit")
    try:
        from onnxruntime.quantization import QuantType, quantize_dynamic

        quantize_dynamic(str(fp32), str(MODEL_DIR / "onnx" / "model_quantized.onnx"), weight_type=QuantType.QUInt8)
        dtype = "q8"
        print("   done: onnx/model_quantized.onnx")
    except Exception as exc:  # noqa: BLE001
        print(f"   skipped ({type(exc).__name__}); using the full-size model. To shrink it: pip install onnxruntime onnx")
        shutil.copy(fp32, MODEL_DIR / "onnx" / "model.onnx")

    step("Downloading the face detector (BlazeFace)")
    urllib.request.urlretrieve(BLAZE_URL, PUBLIC / "models" / "face" / "blaze_face_short_range.tflite")

    step("Copying MediaPipe WebAssembly files")
    wasm_src = ROOT / "frontend" / "node_modules" / "@mediapipe" / "tasks-vision" / "wasm"
    if not wasm_src.exists():
        print("   frontend/node_modules is missing: run  cd frontend && npm install  and then this script again.")
        return 1
    shutil.copytree(wasm_src, PUBLIC / "mediapipe" / "wasm", dirs_exist_ok=True)

    (PUBLIC / "models" / "face" / "info.json").write_text(json.dumps({"model": REPO, "dtype": dtype}, indent=2))
    step("Ready. Restart the frontend; live sessions now analyse your face in the browser.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
