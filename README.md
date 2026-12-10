# EMORA 2.0

An emotional-wellness web app: journal with AI reflection, daily check-ins, a Gemini companion, multimodal (face / voice / speech) assessment, insights and PDF reports, wellness activities, trusted contacts and an SOS email workflow.

```
frontend/   React 18 + TypeScript + Vite + Tailwind (existing design kept)
backend/    FastAPI + SQLAlchemy + Alembic (replaces the Flask app.py)
e2e/        Browser end-to-end tests and a local test stack
legacy/     The original backend_2 Flask/desktop scripts, kept for reference
docs/       Architecture, API, integration and testing reports
```

* Architecture, API, database and integration details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
* What was tested and how: [`docs/TESTING_REPORT.md`](docs/TESTING_REPORT.md)

## Run locally

**Backend** (Python 3.11 or 3.12)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt        # add requirements-ml.txt for the face model + Whisper
cp .env.example .env                       # then fill in GEMINI_API_KEY etc.
alembic upgrade head                       # creates/updates the database (never deletes data)
uvicorn app.main:app --reload --port 8000  # API docs at http://localhost:8000/docs
pytest                                     # 64 tests
```

**Frontend**

```bash
cd frontend
npm install
cp .env.example .env                       # VITE_BACKEND_URL=http://localhost:8000
npm run dev                                # http://localhost:3000
npm run build                              # type-check + production build
```

## Environment variables (backend)

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | yes (prod) | `sqlite:///./emora.db` locally; a Postgres URL in production (Supabase, Render Postgres, Neon) |
| `JWT_SECRET` | yes (prod) | Long random string. `python -c "import secrets; print(secrets.token_urlsafe(48))"`. The app refuses to start in production without it |
| `ENVIRONMENT` | prod | `production` disables `/docs` and enforces `JWT_SECRET` |
| `CORS_ORIGINS` | yes | Frontend origin(s), comma-separated |
| `PUBLIC_API_URL` | yes | Public backend URL (used in contact-confirmation links) |
| `PUBLIC_APP_URL` | yes | Public frontend URL |
| `GEMINI_API_KEY` | for AI | From Google AI Studio. Without it, AI features say "not configured"; everything else works |
| `GEMINI_MODEL` | no | Default `gemini-3.8-flash` |
| `GEMINI_CHAT_THINKING` | no | How much the companion "thinks" before replying: `minimal`, `low` (default, fast), `medium`, `high` |
| `GEMINI_FALLBACK_MODELS` | no | Tried in order when the main model is overloaded. Default `gemini-3.5-flash,gemini-3.5-flash-lite` |
| `EMAIL_PROVIDER` | for SOS | `brevo` (recommended), `resend`, `smtp`, `console` (dev: prints, sends nothing) or `none` |
| `BREVO_API_KEY` | if brevo | Brevo API key (SMTP & API → API Keys); `EMAIL_FROM` must be a sender verified in Brevo |
| `EMAIL_FROM` | for SOS | Sender, e.g. `EMORA <alerts@yourdomain.com>` |
| `RESEND_API_KEY` | if resend | Resend API key |
| `SMTP_HOST` `SMTP_PORT` `SMTP_USERNAME` `SMTP_PASSWORD` `SMTP_USE_TLS` | if smtp | e.g. Gmail: `smtp.gmail.com`, `587`, your address, an **App Password** |
| `FACE_MODEL_ENABLED`, `FACE_MODEL_NAME` | no | Facial-expression ViT (needs `requirements-ml.txt`) |
| `TRANSCRIPTION_ENABLED`, `WHISPER_MODEL_SIZE` | no | faster-whisper speech-to-text (needs `requirements-ml.txt`) |
| `VOICE_EMOTION_ADAPTER` | no | Leave empty until the validated voice model exists (see below) |
| `STRESS_EVALUATOR_ADAPTER` | no | Leave empty until Stress Evaluator V2 exists |
| `LOCATION_RETENTION_DAYS` | no | SOS locations are erased after this many days (default 30) |

Frontend: only `VITE_BACKEND_URL`. No secret ever goes into the frontend.

## Credentials you need to supply

1. **Gemini**: create a key at Google AI Studio and set `GEMINI_API_KEY` on the backend host (Render dashboard). Never in the frontend or in git.
2. **Email (for SOS + contact confirmation)**, one of:
   * **Brevo** (recommended): free account, verify your sender address, create an API key, then set `EMAIL_PROVIDER=brevo`, `BREVO_API_KEY`, `EMAIL_FROM=EMORA <you@gmail.com>`. It uses HTTPS, so it also works on Render's free plan, which blocks SMTP ports.
   * **Resend** (recommended): sign up, verify a sending domain, create an API key, then set `EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, `EMAIL_FROM=EMORA <alerts@your-verified-domain>`. With an unverified domain Resend only delivers to your own address.
   * **Gmail SMTP**: turn on 2-Step Verification, create an App Password, then set `EMAIL_PROVIDER=smtp`, `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USERNAME=you@gmail.com`, `SMTP_PASSWORD=<app password>`, `EMAIL_FROM=you@gmail.com`. Gmail limits daily sending.
3. **Database**: a Postgres URL (Supabase project → Database → connection string, or the Render Postgres in `render.yaml`).

Maps need no key: professional-support search uses OpenStreetMap (Overpass API), and SOS emails use a plain Google Maps link.

## Deploy

* **Backend → Render**: *New → Blueprint* with this repo (`render.yaml`). Fill in the `sync: false` secrets. The start command runs `alembic upgrade head` first. Health check: `/health`.
  * The free Render plan sleeps after inactivity (30–60 s cold start). For SOS use a paid instance.
  * The face model and Whisper need `requirements-ml.txt` and about 2 GB of RAM. Without them, the app runs and the assessment reports those models as unavailable.
* **Frontend → Vercel**: root directory `frontend`, framework Vite, env `VITE_BACKEND_URL=https://<your-render-service>.onrender.com`. `vercel.json` handles SPA routes.
* Then set `CORS_ORIGINS` and `PUBLIC_APP_URL` on Render to the Vercel URL.

## Plugging in the ML models later

Voice emotion and Stress Evaluator V2 are independent slots. Until a validated model is connected they return **"voice emotion model not available"** / **"Stress evaluation not available"** and nothing is predicted. To connect one, write a small adapter (contract in `backend/app/services/model_registry.py`) and set e.g. `VOICE_EMOTION_ADAPTER=app.adapters.voice_mlp:create`. The assessment pipeline, fusion, storage and UI pick it up without other changes (this is covered by a test).

The voice adapter must reproduce the exact training feature extraction (all 44 base features + the frequency features, in order) and load the saved scaler. The script that produced `combined_features_44.csv` is still needed for that.

## Running the end-to-end tests

```bash
./e2e/run_stack.sh &              # fake Gemini, local SMTP sink, backend, built frontend
python e2e/journeys.py            # 18 browser journeys (Playwright + Chrome, fake camera/mic)
```
