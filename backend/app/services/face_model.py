"""Facial-expression recognition on frames sent from the user's browser.

Reuses the model from the original backend_2 project (trpakov/vit-face-expression)
with OpenCV Haar face detection. The original version opened the SERVER's webcam,
which cannot work once deployed; here the browser captures frames and posts them.

Outputs describe visible facial expressions only, not a person's inner state.
No face / too dark / too blurry frames are reported as such, never as "neutral"."""

import logging
import threading
from dataclasses import dataclass, field
from typing import Callable

from app.core.config import get_settings

log = logging.getLogger("emora.face")

LABEL_MAP = {"anger": "angry", "angry": "angry", "disgust": "disgust", "fear": "fear", "happy": "happy",
             "happiness": "happy", "neutral": "neutral", "sad": "sad", "sadness": "sad", "surprise": "surprise"}

MIN_BRIGHTNESS = 40.0
MIN_SHARPNESS = 15.0
MIN_FACE_PX = 60


@dataclass
class FaceResult:
    status: str  # ok | no_face | low_quality | invalid_image | unavailable | error
    probabilities: dict[str, float] | None = None
    confidence: float | None = None
    quality: dict = field(default_factory=dict)
    message: str | None = None
    raw_probabilities: dict[str, float] | None = None  # model output before label mapping (Face Lab)
    face_box: list[int] | None = None  # [x, y, w, h] in the original frame (Face Lab)


Classifier = Callable[[object], dict[str, float]]  # PIL image -> {label: prob}


class FaceExpressionModel:
    def __init__(self, classifier: Classifier | None = None, version: str | None = None):
        self._classifier = classifier
        self.version = version
        self._lock = threading.Lock()
        self._load_attempted = classifier is not None
        self.unavailable_reason: str | None = None

    # ---- loading -------------------------------------------------------
    def _load(self) -> None:
        s = get_settings()
        if not s.face_model_enabled:
            self.unavailable_reason = "Facial-expression model disabled (FACE_MODEL_ENABLED=false)."
            return
        try:
            import torch
            from transformers import ViTForImageClassification, ViTImageProcessor
        except ImportError:
            self.unavailable_reason = "Facial-expression model not installed on this server (requirements-ml.txt)."
            return
        try:
            processor = ViTImageProcessor.from_pretrained(s.face_model_name)
            model = ViTForImageClassification.from_pretrained(s.face_model_name)
            model.eval()
        except Exception as exc:  # noqa: BLE001
            log.error("face model failed to load: %s", type(exc).__name__)
            self.unavailable_reason = "Facial-expression model could not be loaded."
            return
        id2label = {int(k): str(v).lower() for k, v in model.config.id2label.items()}

        def classify(pil_image) -> dict[str, float]:
            inputs = processor(pil_image, return_tensors="pt")
            with torch.no_grad():
                logits = model(**inputs).logits
            probs = torch.nn.functional.softmax(logits, dim=-1)[0].tolist()
            return {id2label[i]: float(p) for i, p in enumerate(probs)}

        self._classifier = classify
        self.version = f"{s.face_model_name}+haar"
        log.info("face model loaded: %s", s.face_model_name)

    def ensure_loaded(self) -> bool:
        with self._lock:
            if not self._load_attempted:
                self._load_attempted = True
                self._load()
        return self._classifier is not None

    @property
    def available(self) -> bool:
        return self.ensure_loaded()

    # ---- inference -----------------------------------------------------
    def predict(self, image_bytes: bytes) -> FaceResult:
        if not self.ensure_loaded():
            return FaceResult("unavailable", message=self.unavailable_reason)
        try:
            import cv2
            import numpy as np
            from PIL import Image
        except ImportError:
            return FaceResult("unavailable", message="Image libraries not installed on this server.")

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None:
            return FaceResult("invalid_image", message="The camera frame could not be decoded.")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        brightness = float(gray.mean())
        quality: dict = {"brightness": round(brightness, 1), "frame_size": [int(frame.shape[1]), int(frame.shape[0])]}
        if brightness < MIN_BRIGHTNESS:
            return FaceResult("low_quality", quality=quality, message="Too dark to see your face clearly.")

        detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = detector.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(40, 40))
        quality["faces_detected"] = int(len(faces))
        if len(faces) == 0:
            return FaceResult("no_face", quality=quality, message="No face detected in the frame.")
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        quality["face_px"] = int(min(w, h))
        box = [int(x), int(y), int(w), int(h)]
        if min(w, h) < MIN_FACE_PX:
            return FaceResult("low_quality", quality=quality, message="Face is too small; move closer to the camera.",
                              face_box=box)
        face_gray = gray[y:y + h, x:x + w]
        sharpness = float(cv2.Laplacian(face_gray, cv2.CV_64F).var())
        quality["sharpness"] = round(sharpness, 1)
        if sharpness < MIN_SHARPNESS:
            return FaceResult("low_quality", quality=quality, message="Image is too blurry.", face_box=box)

        face_rgb = cv2.cvtColor(frame[y:y + h, x:x + w], cv2.COLOR_BGR2RGB)
        try:
            raw = self._classifier(Image.fromarray(face_rgb))  # type: ignore[misc]
        except Exception as exc:  # noqa: BLE001
            log.error("face inference failed: %s", type(exc).__name__)
            return FaceResult("error", quality=quality, message="Facial-expression inference failed.", face_box=box)
        probs: dict[str, float] = {}
        for label, p in raw.items():
            key = LABEL_MAP.get(label.lower(), label.lower())
            probs[key] = probs.get(key, 0.0) + float(p)
        total = sum(probs.values()) or 1.0
        probs = {k: round(v / total, 4) for k, v in probs.items()}
        return FaceResult("ok", probabilities=probs, confidence=round(max(probs.values()), 4), quality=quality,
                          raw_probabilities={k: round(float(v), 4) for k, v in raw.items()}, face_box=box)


_face_model: FaceExpressionModel | None = None


def get_face_model() -> FaceExpressionModel:
    global _face_model
    if _face_model is None:
        _face_model = FaceExpressionModel()
    return _face_model


def set_face_model(model: FaceExpressionModel | None) -> None:
    global _face_model
    _face_model = model
