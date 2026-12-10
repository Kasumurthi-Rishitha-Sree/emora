# Legacy code from backend_2

These files are the original `backend_2` Flask backend and desktop scripts, kept for reference.
They are **not used** by the current application (see `backend/`).

| File | What it was | Where it lives now |
|---|---|---|
| `app.py` | Flask API: server-side webcam face stress, HuBERT voice emotion, Whisper + RoBERTa + Gemini chat, Supabase logging | `backend/app/` (FastAPI). Face model reused in `services/face_model.py` with frames from the browser; Whisper in `services/transcription.py`; Gemini in `services/gemini.py` |
| `multi.py` | Desktop "DriverMonitor" demo (MediaPipe face mesh, EAR/MAR drowsiness, ViT emotion) | Not used (desktop OpenCV window, not a web feature) |
| `multi2.py` | Desktop webcam stress tracker writing a CSV | Not used |
| `requirements*.txt`, `ENVIRONMENT_*.md` | Per-script virtualenvs | Replaced by `backend/requirements.txt` and `requirements-ml.txt` |

Removed on purpose:
- The **formula stress score** (`angry*1.0 + sad*0.7 + neutral*0.4 - happy*0.9`) and the emergency popup it triggered at 60%. It was not a validated stress model. Stress Evaluator V2 is a separate slot that reports "Stress evaluation not available" until a real model is connected.
- **HuBERT voice emotion**: replaced by the voice-model slot, which reports "voice emotion model not available" until the validated 5-class model is ready.
- **RoBERTa text emotion** in chat: it spread the remaining probability evenly over the other labels, which produced made-up distributions.
