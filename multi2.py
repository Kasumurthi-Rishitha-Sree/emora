import cv2
import torch
import time
import csv
import numpy as np
from datetime import datetime
from PIL import Image
from transformers import ViTImageProcessor, ViTForImageClassification

# ---------------- CONFIG ----------------
WINDOW_SECONDS = 10
CSV_FILE = "video_stress_log.csv"

# ---------------- STRESS FORMULA ----------------
def compute_stress(avg):
    stress = (
        avg["angry"]   * 1.0 +
        avg["sad"]     * 0.7 +
        avg["neutral"] * 0.4
    ) - (avg["happy"] * 0.9)

    return round(max(0, min(100, stress)), 2)

# ---------------- MODEL LOAD ----------------
print("Loading emotion model...")
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

processor = ViTImageProcessor.from_pretrained("trpakov/vit-face-expression")
model = ViTForImageClassification.from_pretrained(
    "trpakov/vit-face-expression"
).to(device)

expression_labels = ["anger", "disgust", "fear", "happy", "neutral", "sad", "surprise"]

print("Model loaded.\n")

# ---------------- FACE DETECTOR ----------------
face_detector = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)

# ---------------- CSV INIT ----------------
with open(CSV_FILE, "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["timestamp", "happy", "sad", "angry", "neutral", "stress"])

# ---------------- BUFFERS ----------------
emotion_buffer = []
window_start = time.time()

print("✅ Webcam Emotion Stress Tracker Running (Press Q to exit)\n")

# ---------------- VIDEO STREAM ----------------
cap = cv2.VideoCapture(0)

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        break

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_detector.detectMultiScale(gray, 1.3, 5)

    emotions = {"happy": 0, "sad": 0, "angry": 0, "neutral": 0}

    for (x, y, w, h) in faces[:1]:
        face = frame[y:y+h, x:x+w]
        face_rgb = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(face_rgb)

        inputs = processor(pil, return_tensors="pt").to(device)

        with torch.no_grad():
            out = model(**inputs)

        probs = torch.nn.functional.softmax(out.logits, dim=-1)[0].cpu().numpy()

        # Map emotions
        emotions["angry"]  = float(probs[expression_labels.index("anger")])  * 100
        emotions["happy"]  = float(probs[expression_labels.index("happy")])  * 100
        emotions["sad"]    = float(probs[expression_labels.index("sad")])    * 100
        emotions["neutral"]= float(probs[expression_labels.index("neutral")]) * 100

        total = sum(emotions.values())
        for k in emotions:
            emotions[k] = round(emotions[k] / total * 100, 2)

        top = max(emotions, key=emotions.get)

        # DRAW
        cv2.rectangle(frame,(x,y),(x+w,y+h),(0,255,0),2)
        cv2.putText(frame, f"{top.upper()}",
                    (x, y-8), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2)

        y0 = 30
        for emo,val in emotions.items():
            cv2.putText(frame, f"{emo.upper()}: {val}%",
                        (20,y0), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255,255,255),2)
            y0 += 25

        emotion_buffer.append(emotions)
        break

    # ----------- 10 Sec Window ----------
    if time.time() - window_start >= WINDOW_SECONDS and len(emotion_buffer) >= 3:

        avg = {
            k: round(np.mean([e[k] for e in emotion_buffer]), 2)
            for k in emotions
        }

        stress = compute_stress(avg)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # CSV WRITE
        with open(CSV_FILE, "a", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([ts, avg["happy"], avg["sad"], avg["angry"], avg["neutral"], stress])

        print("⏱️ 10-SEC RESULT")
        print(avg)
        print("STRESS:", stress, "\n")

        emotion_buffer.clear()
        window_start = time.time()

    cv2.imshow("Stress Detector", frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
