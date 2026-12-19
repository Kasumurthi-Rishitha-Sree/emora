#!/usr/bin/env bash
# Starts the full stack locally for end-to-end testing:
# fake Gemini (8765), SMTP sink (1025), backend (8000), built frontend (3000).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${VENV:-$ROOT/../venv}"
LOG="${LOG:-/tmp/emora-e2e}"
mkdir -p "$LOG"
. "$VENV/bin/activate"
python "$ROOT/e2e/fake_gemini.py" 8765 > "$LOG/gemini.log" 2>&1 &
: > "$LOG/smtp.log"; python "$ROOT/e2e/smtp_sink.py" 1025 "$LOG/smtp.log" > "$LOG/smtp.stdout" 2>&1 &
cd "$ROOT/backend"
export DATABASE_URL="sqlite:///$LOG/e2e.db" JWT_SECRET="e2e-secret-e2e-secret-e2e-secret-123" \
  GEMINI_API_KEY=fake-key GEMINI_BASE_URL=http://127.0.0.1:8765 \
  EMAIL_PROVIDER=smtp SMTP_HOST=127.0.0.1 SMTP_PORT=1025 SMTP_USE_TLS=false EMAIL_FROM=emora@test.local \
  PUBLIC_API_URL=http://localhost:8000 PUBLIC_APP_URL=http://localhost:3000 \
  CORS_ORIGINS=http://localhost:3000 FACE_MODEL_ENABLED=false \
  ELEVENLABS_API_KEY=e2e-fake-key ELEVENLABS_AGENT_ID=agent_e2e ELEVENLABS_BASE_URL=http://127.0.0.1:8765
rm -f "$LOG/e2e.db"
alembic upgrade head > "$LOG/migrate.log" 2>&1
uvicorn app.main:app --port 8000 > "$LOG/backend.log" 2>&1 &
cd "$ROOT/frontend"
VITE_BACKEND_URL=http://localhost:8000 npx vite build > "$LOG/build.log" 2>&1
npx vite preview --port 3000 --strictPort > "$LOG/frontend.log" 2>&1 &
wait
