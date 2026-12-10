"""
Integrated Mental Health Backend
- Face stress tracking (from multi2.py, refactored) -> Saves to Supabase
- Voice emotion analysis (HuBERT) -> Saves to Supabase
- Voice -> Gemini chat (Whisper + RoBERTa + Gemini) -> Saves to Supabase
"""

import os
import time
import csv
import threading
import tempfile
import json
from datetime import datetime

import numpy as np
import cv2
import torch
from PIL import Image

from flask import Flask, request, jsonify
from flask_cors import CORS

from transformers import (
    ViTImageProcessor,
    ViTForImageClassification,
    pipeline,
    AutoTokenizer,
    AutoModelForSequenceClassification,
)

from faster_whisper import WhisperModel
import google.generativeai as genai
from dotenv import load_dotenv

# Supabase Client
from supabase import create_client

# =====================================================
# 0. SETUP & INIT
# =====================================================

load_dotenv(override=True)
app = Flask(__name__)
CORS(app)

# --- Supabase Setup (Moved to Top) ---
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

supa = None
if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
    try:
        supa = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
        print("✅ Supabase connected.")
    except Exception as e:
        print(f"❌ Supabase connection failed: {e}")
else:
    print("⚠️ Supabase credentials missing. Analytics will NOT be saved.")

# --- Gemini Setup ---
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("ERROR: GEMINI_API_KEY not found in .env")
else:
    genai.configure(api_key=api_key)
    gemini_model = genai.GenerativeModel("gemini-2.5-flash")

SYSTEM_PROMPT = """
You are a deeply empathetic mental wellness companion who speaks like a caring friend.

Your style:
- Always show emotional warmth first (“I’m really sorry you’re going through this.”)
- Immediately follow with an INVITE to share more:
  (“Talk to me…”, “You can share it with me…”, “I’m here with you…”)
- Encourage gently, not softly-distanced.
- Keep replies short (1–2 sentences) and human.
- Sometimes add grounding suggestions like taking a sip of water or a breath.
- Never diagnose or use formal counseling language.
- Your tone is supportive, friendly, and comforting — like giving emotional company.
"""



# =====================================================
# 1. FACE EMOTION + STRESS
# =====================================================

WINDOW_SECONDS = 10
CSV_FILE = "video_stress_log.csv"

def compute_stress(avg):
    stress = (
        avg["angry"] * 1.0
        + avg["sad"] * 0.7
        + avg["neutral"] * 0.4
        - avg["happy"] * 0.9
    )
    return round(max(0, min(100, stress)), 2)

print("Loading face emotion model (ViT)...")
face_device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

face_processor = ViTImageProcessor.from_pretrained("trpakov/vit-face-expression")
face_model = ViTForImageClassification.from_pretrained(
    "trpakov/vit-face-expression"
).to(face_device)

face_expression_labels = [
    "anger", "disgust", "fear", "happy", "neutral", "sad", "surprise"
]

print("Face model loaded.\n")

face_detector = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)

# Shared state for face thread
face_thread = None
face_stop_event = threading.Event()
face_lock = threading.Lock()
face_state = {
    "running": False,
    "user_id": "anonymous",  # Added to track who is using it
    "last_emotions": None,
    "window_average": None,
    "stress": None,
    "last_update": None,
}


def face_worker():
    global face_state

    emotion_buffer = []
    window_start = time.time()
    
    # Capture the user_id
    with face_lock:
        current_user_id = face_state.get("user_id", "anonymous")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("❌ Cannot open webcam for face worker.")
        with face_lock:
            face_state["running"] = False
        return

    print(f"✅ Face worker started for user: {current_user_id}")

    try:
        while not face_stop_event.is_set():
            ret, frame = cap.read()
            if not ret: break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = face_detector.detectMultiScale(gray, 1.3, 5)
            emotions = {"happy": 0.0, "sad": 0.0, "angry": 0.0, "neutral": 0.0}

            # Process first face
            for (x, y, w, h) in faces[:1]:
                face = frame[y : y + h, x : x + w]
                face_rgb = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
                pil = Image.fromarray(face_rgb)
                inputs = face_processor(pil, return_tensors="pt").to(face_device)
                with torch.no_grad():
                    out = face_model(**inputs)
                probs = torch.nn.functional.softmax(out.logits, dim=-1)[0].cpu().numpy()

                emotions["angry"] = float(probs[face_expression_labels.index("anger")]) * 100.0
                emotions["happy"] = float(probs[face_expression_labels.index("happy")]) * 100.0
                emotions["sad"] = float(probs[face_expression_labels.index("sad")]) * 100.0
                emotions["neutral"] = float(probs[face_expression_labels.index("neutral")]) * 100.0

                total = sum(emotions.values())
                if total > 0:
                    for k in emotions:
                        emotions[k] = round(emotions[k] / total * 100.0, 2)
                
                # Update realtime state
                with face_lock:
                    face_state["last_emotions"] = emotions.copy()
                    face_state["last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                emotion_buffer.append(emotions.copy())
                break 

            # --- 10-Second Aggregation ---
            if (time.time() - window_start >= WINDOW_SECONDS and len(emotion_buffer) >= 3):
                # Calculate avg using numpy
                raw_avg = {k: np.mean([e[k] for e in emotion_buffer]) for k in emotions}
                
                # FIX: Convert Numpy types to pure Python Float for Supabase
                avg = {k: float(round(v, 2)) for k, v in raw_avg.items()}
                
                stress = float(compute_stress(avg)) # Ensure stress is also float
                ts_iso = datetime.utcnow().isoformat()

                # Log to Supabase
                if supa is not None:
                    try:
                        payload = {
                            "user_id": current_user_id,
                            "timestamp": ts_iso,
                            "happy": avg["happy"],     # Now guaranteed to be float
                            "sad": avg["sad"],
                            "angry": avg["angry"],
                            "neutral": avg["neutral"],
                            "stress": stress
                        }
                        # Debug Print to confirm data structure
                        print(f"📤 Sending to DB: {payload}") 
                        
                        response = supa.table("video_analytics").insert(payload).execute()
                        print(f"✅ Saved video analytics.")
                    except Exception as e:
                        print(f"⚠️ Supabase Upload Error: {str(e)}")
                
                # Reset Buffer
                with face_lock:
                    face_state["window_average"] = avg
                    face_state["stress"] = stress
                    face_state["last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                emotion_buffer.clear()
                window_start = time.time()

            time.sleep(0.01)

    finally:
        cap.release()
        with face_lock: face_state["running"] = False

@app.route("/api/face/start", methods=["POST"])
def api_face_start():
    global face_thread
    
    # Check if user_id is provided in JSON body or query args
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id") or request.args.get("user_id") or "anonymous"

    if face_state["running"]:
        return jsonify({"status": "already_running"}), 200

    face_stop_event.clear()
    
    # Set user_id in state BEFORE starting thread
    with face_lock:
        face_state["running"] = True
        face_state["user_id"] = user_id

    face_thread = threading.Thread(target=face_worker, daemon=True)
    face_thread.start()

    return jsonify({"status": "started", "user_id": user_id}), 200


@app.route("/api/face/stop", methods=["POST"])
def api_face_stop():
    global face_thread
    face_stop_event.set()
    if face_thread and face_thread.is_alive():
        face_thread.join(timeout=2.0)
    with face_lock:
        face_state["running"] = False
    return jsonify({"status": "stopped"}), 200


@app.route("/api/face/status", methods=["GET"])
def api_face_status():
    with face_lock:
        return jsonify(
            {
                "status": "running" if face_state["running"] else "stopped",
                "user_id": face_state["user_id"],
                "last_emotions": face_state["last_emotions"],
                "window_average": face_state["window_average"],
                "stress": face_state["stress"],
                "last_update": face_state["last_update"],
            }
        )

# =====================================================
# 2. VOICE EMOTION (HuBERT)
# =====================================================

print("Loading HuBERT audio emotion model...")
audio_classifier = pipeline(
    "audio-classification", model="superb/hubert-large-superb-er"
)
print("HuBERT model loaded.\n")


def classify_audio_emotion(file_path: str):
    results = audio_classifier(file_path)
    total = sum(r["score"] for r in results)
    emotions = {}
    for r in results:
        pct = (r["score"] / (total or 1.0)) * 100.0
        emotions[r["label"]] = round(pct, 2)
    return emotions


@app.route("/api/voice/emotion", methods=["POST"])
def api_voice_emotion():
    if "audio" not in request.files:
        return jsonify({"status": "error", "message": "No audio file provided"}), 400

    user_id = request.form.get("user_id") or "anonymous"
    audio_file = request.files["audio"]

    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        temp_path = tmp.name
        audio_file.save(temp_path)

    try:
        emotions = classify_audio_emotion(temp_path)
        
        # Save to Supabase Voice Analytics (since this is pure emotion check)
        if supa:
            try:
                payload = {
                    "user_id": user_id,
                    "timestamp": datetime.utcnow().isoformat(),
                    "happy": emotions.get("happiness", 0) or emotions.get("joy", 0), # Map HuBERT labels if needed
                    "sad": emotions.get("sadness", 0),
                    "angry": emotions.get("anger", 0),
                    "neutral": emotions.get("neutral", 0),
                    "transcript": "[Direct Emotion Check]",
                    "confidence": 1.0
                }
                # Note: HuBERT labels might differ slightly (neutral, happy, sad, angry are standard)
                supa.table("voice_analytics").insert(payload).execute()
            except Exception as e:
                print(f"Warning: Failed to save voice emotion log: {e}")

    except Exception as e:
        os.remove(temp_path)
        return jsonify({"status": "error", "message": str(e)}), 500

    os.remove(temp_path)
    return jsonify({"status": "success", "emotions": emotions})

# =====================================================
# 3. VOICE -> GEMINI CHAT
# =====================================================

print("Loading Faster-Whisper (base)...")
whisper_model = WhisperModel("base", device="cpu", compute_type="int8")

print("Loading RoBERTa text emotion model...")
roberta_tokenizer = AutoTokenizer.from_pretrained("bhadresh-savani/roberta-base-emotion")
roberta_model = AutoModelForSequenceClassification.from_pretrained("bhadresh-savani/roberta-base-emotion")
text_emotion_pipeline = pipeline("text-classification", model=roberta_model, tokenizer=roberta_tokenizer, device=-1)
print("Text emotion model loaded.\n")

EMOTION_GROUPS = {
    "joy": "happy", "love": "happy", "anger": "angry",
    "fear": "sad", "sadness": "sad", "surprise": "neutral",
}

chat_history_memory = [] # In-memory context for Gemini

def transcribe_audio(file_path: str) -> str:
    segments, _ = whisper_model.transcribe(file_path, language="en", beam_size=1)
    text = " ".join(seg.text.strip() for seg in segments).strip()
    return text

def analyze_text_emotion(text: str):
    if not text.strip():
        return "neutral", 1.0, {"happy": 0, "sad": 0, "angry": 0, "neutral": 100}

    result = text_emotion_pipeline(text[:512])[0]
    label = result["label"].lower()
    score = float(result["score"])
    mapped = EMOTION_GROUPS.get(label, "neutral")

    emotions = {"happy": 0.0, "sad": 0.0, "angry": 0.0, "neutral": 0.0}
    emotions[mapped] = round(score * 100.0, 1)
    remaining = 100.0 - emotions[mapped]
    others = [k for k in emotions if k != mapped]
    for emo in others:
        emotions[emo] = round(remaining / len(others), 1)

    return mapped, score, emotions


def save_chat_message(user_id: str, role: str, message: str, emotion: str = None, confidence: float = None):
    """ Helper to save chat to Supabase """
    if supa is None: return
    try:
        payload = {
            "user_id": user_id,
            "role": role,
            "message": message,
            "emotion": emotion,
            "confidence": confidence,
            "created_at": datetime.utcnow().isoformat()
        }
        supa.table("chat_history").insert(payload).execute()
    except Exception as e:
        print("Warning: failed saving chat message:", e)


def gemini_reply(user_text: str, emotion: str, user_id: str = "anonymous") -> str:
    # 1. Save User Message
    save_chat_message(user_id=user_id, role="user", message=user_text, emotion=emotion, confidence=None)

    chat_history_memory.append({"role": "user", "content": user_text})

    history_text = ""
    for msg in chat_history_memory[-6:]:
        history_text += f"{msg['role'].capitalize()}: {msg['content']}\n"

    final_prompt = f"""
{SYSTEM_PROMPT}

User emotion sensed from voice/text: {emotion}

Conversation so far:
{history_text}

Assistant:
"""
    try:
        resp = gemini_model.generate_content(final_prompt)
        reply = resp.text.strip()
    except Exception as e:
        reply = "I'm having trouble connecting right now, but I'm here for you."
        print(f"Gemini Error: {e}")

    # 2. Save Assistant Message
    save_chat_message(user_id=user_id, role="assistant", message=reply, emotion=emotion, confidence=None)

    chat_history_memory.append({"role": "assistant", "content": reply})
    return reply


@app.route("/api/voice/chat-audio", methods=["POST"])
def api_voice_chat_audio():
    if "audio" not in request.files:
        return jsonify({"status": "error", "message": "No audio file provided"}), 400

    user_id = request.form.get("user_id") or request.args.get("user_id") or "anonymous"

    audio_file = request.files["audio"]
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        temp_path = tmp.name
        audio_file.save(temp_path)

    try:
        transcript = transcribe_audio(temp_path)
    except Exception as e:
        if os.path.exists(temp_path): os.remove(temp_path)
        return jsonify({"status": "error", "message": f"Transcription error: {e}"}), 500
    finally:
        if os.path.exists(temp_path): os.remove(temp_path)

    if not transcript:
        return jsonify({"status": "error", "message": "No speech detected in audio"}), 200

    top_emotion, conf, dist = analyze_text_emotion(transcript)

    # Persist voice analytics
    if supa is not None:
        try:
            payload = {
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat(),
                "happy": dist.get("happy", 0),
                "sad": dist.get("sad", 0),
                "angry": dist.get("angry", 0),
                "neutral": dist.get("neutral", 0),
                "transcript": transcript,
                "confidence": float(conf)
            }
            supa.table("voice_analytics").insert(payload).execute()
        except Exception as e:
            print("Warning: failed to insert voice_analytics:", e)

    reply = gemini_reply(transcript, top_emotion, user_id=user_id)

    return jsonify({
        "status": "success",
        "transcript": transcript,
        "top_emotion": top_emotion,
        "emotion_confidence": round(conf, 3),
        "emotion_distribution": dist,
        "reply": reply
    })


@app.route("/api/voice/chat-text", methods=["POST"])
def api_voice_chat_text():
    data = request.get_json() or {}
    if "text" not in data:
        return jsonify({"status": "error", "message": "No text provided"}), 400

    user_text = data["text"]
    user_id = data.get("user_id", "anonymous")

    top_emotion, conf, dist = analyze_text_emotion(user_text)

    # Persist text analytics as voice/text analytics
    if supa is not None:
        try:
            payload = {
                "user_id": user_id,
                "timestamp": datetime.utcnow().isoformat(),
                "happy": dist.get("happy", 0),
                "sad": dist.get("sad", 0),
                "angry": dist.get("angry", 0),
                "neutral": dist.get("neutral", 0),
                "transcript": user_text,
                "confidence": float(conf)
            }
            supa.table("voice_analytics").insert(payload).execute()
        except Exception as e:
            print("Warning: failed to insert voice_analytics:", e)

    reply = gemini_reply(user_text, top_emotion, user_id=user_id)

    return jsonify({
        "status": "success",
        "top_emotion": top_emotion,
        "emotion_confidence": round(conf, 3),
        "emotion_distribution": dist,
        "reply": reply
    })

# =====================================================
# 4. HISTORY RETRIEVAL ENDPOINTS (NEW)
# =====================================================

@app.route("/api/history/video", methods=["GET"])
def api_history_video():
    """ Fetch stress/video history for a user """
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id required"}), 400
    if supa is None:
        return jsonify({"data": [], "error": "Supabase not connected"}), 503

    try:
        # Get last 100 entries, ordered by time desc
        res = supa.table("video_analytics").select("*").eq("user_id", user_id).order("timestamp", desc=True).limit(100).execute()
        return jsonify({"data": res.data})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/history/voice", methods=["GET"])
def api_history_voice():
    """ Fetch voice/emotion history for a user """
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id required"}), 400
    if supa is None:
        return jsonify({"data": [], "error": "Supabase not connected"}), 503

    try:
        res = supa.table("voice_analytics").select("*").eq("user_id", user_id).order("timestamp", desc=True).limit(100).execute()
        return jsonify({"data": res.data})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/history/chat", methods=["GET"])
def api_history_chat():
    """ Fetch chat history for a user """
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id required"}), 400
    if supa is None:
        return jsonify({"data": [], "error": "Supabase not connected"}), 503

    try:
        # Chat history usually reads better in ascending order (oldest first)
        res = supa.table("chat_history").select("*").eq("user_id", user_id).order("created_at", desc=False).limit(100).execute()
        return jsonify({"data": res.data})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# =====================================================
# 5. HEALTH CHECK & MAIN
# =====================================================

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "message": "Backend alive", "supabase": supa is not None})


if __name__ == "__main__":
    print("\n🧠 Integrated Backend Starting on http://localhost:8000")
    print("Endpoints:")
    print("  GET  /health")
    print("  POST /api/face/start         (Requires {user_id: '...' })")
    print("  POST /api/face/stop")
    print("  GET  /api/face/status")
    print("  POST /api/voice/emotion      (HuBERT)")
    print("  POST /api/voice/chat-audio   (audio -> Gemini)")
    print("  POST /api/voice/chat-text    (text -> Gemini)")
    print("  GET  /api/history/video?user_id=...")
    print("  GET  /api/history/voice?user_id=...")
    print("  GET  /api/history/chat?user_id=...")
    print()
    app.run(host="0.0.0.0", port=8000, debug=True)