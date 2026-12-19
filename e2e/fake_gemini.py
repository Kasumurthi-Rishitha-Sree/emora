"""Local stand-in for the Gemini REST API, used only for end-to-end tests in environments
that cannot reach Google. It speaks the real generateContent wire format, so the backend's
real google-genai client code path is exercised. Behaviour switch: GET /mode?set=down|ok."""
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATE = {"mode": "ok", "calls": 0}


def reply_for(system: str, contents: list, json_mode: bool) -> str:
    last = ""
    for c in contents:
        for p in c.get("parts", []):
            last = p.get("text", last)
    if json_mode and "rate the emotional tone" in system:  # live-session speech-text emotion
        heavy = re.search(r"stress|alone|sad|scared|worried|die|hopeless|tired", last, re.I)
        dist = ({"angry": 0.05, "fear": 0.45, "happy": 0.0, "neutral": 0.05, "sad": 0.45} if heavy
                else {"angry": 0.0, "fear": 0.05, "happy": 0.25, "neutral": 0.65, "sad": 0.05})
        return json.dumps(dist)
    if json_mode and "short message to someone they know" in system:  # reach out drafts
        who = re.search(r"Recipient: ([^.(]+)", " ".join(p.get("text", "") for c in contents for p in c.get("parts", [])))
        name = (who.group(1).strip() if who else "friend")
        return json.dumps({"drafts": [f"(test double) Hey {name}, I miss you. Can we talk this week?",
                                      f"(test double) Hi {name}, thinking of you.", f"(test double) {name}, call later?"]})
    if json_mode:  # journal analysis
        m = re.search(r"<<<\n(.*)\n>>>", last, re.S)
        entry = (m.group(1) if m else last).strip()
        first = re.split(r"(?<=[.!?])\s+", entry)[0][:120]
        return json.dumps({
            "primary_emotion": "overwhelmed", "secondary_emotions": ["anxious", "relief"],
            "expressed_emotions": ["tired"], "inferred_emotions": ["anxious"],
            "intensity": 0.7, "confidence": 0.75, "evidence": [first, "a quote that is not in the entry"],
            "possible_concerns": ["possibly a heavy workload"],
            "interpretation": "It sounds like several pressures arrived at once, with some relief mixed in.",
            "reflection_question": "Which one of these pressures would help most to set down first?",
            "response": "That is a lot to carry in one week. It makes sense you feel stretched.",
            "is_ambiguous": False, "uncertainty": None})
    if "computed statistics" in system:
        return "Over this period you checked in a few times and wrote once. There is not enough data yet to call anything a trend."
    return f"(test double) I hear you saying: \"{last[:80]}\". What feels heaviest right now?"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/v1/convai/"):  # ElevenLabs stand-in: always unavailable, to test the fallback
            self.send_response(503)
            self.end_headers()
            return
        if self.path.startswith("/mode"):
            STATE["mode"] = self.path.split("set=")[-1]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(STATE).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
        STATE["calls"] += 1
        if STATE["mode"] == "down":
            self.send_response(503)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": {"code": 503, "message": "unavailable", "status": "UNAVAILABLE"}}).encode())
            return
        sysi = " ".join(p.get("text", "") for p in (body.get("systemInstruction") or body.get("system_instruction") or {}).get("parts", []))
        gc = body.get("generationConfig") or body.get("generation_config") or {}
        json_mode = (gc.get("responseMimeType") or gc.get("response_mime_type")) == "application/json"
        text = reply_for(sysi, body.get("contents", []), json_mode)
        STATE.setdefault("thinking", []).append(gc.get("thinkingConfig") or gc.get("thinking_config"))
        if ":streamGenerateContent" in self.path:  # server-sent events, a few words at a time
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.end_headers()
            words = text.split(" ")
            for i in range(0, len(words), 3):
                piece = " ".join(words[i:i + 3]) + (" " if i + 3 < len(words) else "")
                chunk = {"candidates": [{"content": {"role": "model", "parts": [{"text": piece}]}}],
                         "modelVersion": "fake-gemini"}
                self.wfile.write(f"data: {json.dumps(chunk)}\r\n\r\n".encode())
                self.wfile.flush()
            return
        out = {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": "STOP"}],
               "modelVersion": "fake-gemini"}
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(out).encode())


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8765), H).serve_forever()
