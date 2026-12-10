"""Measure how fast each Gemini model answers with YOUR key (time to first word and total).

    cd backend && source .venv/bin/activate && python scripts/gemini_speed_test.py
Put the fastest reliable one in .env as GEMINI_CHAT_MODEL."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings  # noqa: E402
from app.services.gemini import GoogleGenAIClient  # noqa: E402

MODELS = sys.argv[1:] or ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.1-flash-lite"]
s = get_settings()
msg = [{"role": "user", "text": "I had a long stressful day at college and I just feel tired."}]
system = "You are a warm companion. Reply in 2 short spoken sentences."
for m in MODELS:
    c = GoogleGenAIClient(s.gemini_api_key, m, 60)
    t0 = time.time()
    first = None
    text = ""
    try:
        for piece in c.stream(system=system, contents=msg, temperature=0.8, thinking="minimal"):
            if first is None:
                first = time.time() - t0
            text += piece
        print(f"{m:26s} first word {first:5.2f}s   full reply {time.time() - t0:5.2f}s   {text[:60]!r}")
    except Exception as e:  # noqa: BLE001
        print(f"{m:26s} FAILED after {time.time() - t0:5.2f}s: {type(e).__name__} {str(e)[:120]}")
