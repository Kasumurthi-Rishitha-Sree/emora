# Testing report

Everything below was actually executed. The environment it ran in **could not reach Google (Gemini) or Hugging Face**, so:

* Gemini was replaced by a local test double (`e2e/fake_gemini.py`) that speaks the real Gemini `generateContent` wire format. The backend's real `google-genai` client code path was exercised, but **no call to the real Gemini service was made**.
* The facial-expression ViT and Whisper models could not be downloaded, so they were not run. Their surrounding code (frame decoding, quality gates, no-face handling, unavailable states, storage, fusion) was tested with injected stand-ins.
* Email was sent through the real SMTP provider code to a local SMTP server. **No real inbox delivery (Resend or Gmail) was tested**, because no credentials were supplied.

## How to reproduce

```bash
cd backend && pytest                              # unit + API integration + migration tests
cd frontend && npm run build && npx eslint src --ext ts,tsx
./e2e/run_stack.sh & python e2e/journeys.py       # browser journeys
```

## Results

| Check | Result |
|---|---|
| Backend tests (`pytest`) | **143 passed** |
| Migration check (`alembic upgrade` → `alembic check` → `downgrade`, SQLite) | passed |
| Postgres SQL rendering of the migration (`alembic upgrade head --sql`) | passed (21 tables); not applied to a live Postgres |
| Frontend type-check + production build (`tsc && vite build`) | passed |
| ESLint | 0 errors (4 fast-refresh warnings in context files) |
| Browser end-to-end journeys (Chrome, fake camera/mic, fixed location) | **25 / 25 passed** |

## Per feature

| Feature | Implemented | Tested | Result / notes |
|---|---|---|---|
| Registration, login, logout, `/me` | yes | pytest + E2E | pass |
| Invalid credentials, login rate limit, expired token, protected routes | yes | pytest + E2E | pass |
| Cross-user isolation (journal, contacts, SOS, assessments, insights) | yes | pytest + E2E | pass (404 for other users' ids) |
| Preferences, data export, account deletion | yes | pytest | pass |
| Journal create / autosave / conflict detection / save / edit / delete / history | yes | pytest + E2E | pass. Offline local backup and restore was **not** exercised in a browser |
| Gemini journal analysis: parsing, validation, synonym normalisation, invented-quote removal, caching | yes | pytest + E2E (test double) | pass |
| Invalid Gemini JSON, unknown emotions, timeout, rate limit, not configured, empty entry | yes | pytest + E2E (Gemini down) | pass: failure stored, no fake analysis, journal keeps working |
| User correction stored separately, used in insights | yes | pytest + E2E | pass |
| Companion chat: history, listen mode, context privacy (no raw journal text), context opt-out | yes | pytest + E2E (test double) | pass. Real Gemini response quality not tested |
| Streamed replies (word by word), fallback before first word, failure keeps user message | yes | pytest + E2E (test double speaks the real streaming wire format) | pass |
| Chat history: list, reopen, delete conversations | yes | E2E (reopen) | pass |
| Hands-free voice conversation: auto-send after a pause, spoken replies, keeps listening, barge-in | yes | E2E with **simulated** speech recognition and speech output | loop passes. **Real microphone recognition, voice quality and barge-in sensitivity need a manual test in Chrome/Safari** |
| Crisis language → resources, no auto-SOS | yes | pytest + E2E | pass |
| Crisis screen: plans, method questions, Hinglish; no false alarms on everyday phrases (17 cases) | yes | pytest | pass. A phrase screen, not a risk assessment; it will miss some wordings |
| Method questions never reach Gemini (fixed caring reply) | yes | pytest + E2E | pass |
| Crisis language emails confirmed contacts automatically (no tap); can be turned off per contact; hourly limit; no content in emails; one-tap fallback | yes | pytest + E2E (local SMTP) | pass |
| Insights: emotion trend lines per day, strain per day, timestamped timeline in user's time zone | yes | pytest + E2E | pass |
| Dashboard PDF report (today / week / month / year / all) with charts | yes | pytest (all periods, empty account) + E2E download + visual check of a 200-day seeded report | pass |
| Adaptive suggestions: recency weighting, live-session strain, "did this help" learning, variety, no-signal fallback | yes | pytest + E2E | pass |
| Community: usernames, search, follow requests, mutual close friends (either side asks, other accepts, ends with the connection), privacy per habit, limited mood view | yes | pytest (privacy matrix: stranger / follower / close / self) + E2E with two browser users | pass |
| Habits: goals, healthy-range rules, validation, trends | yes | pytest + E2E | pass |
| XP rules, per-source and daily caps, no XP for mood, levels, single day streak, badges, leaderboards (friends both ways, opt-out) | yes | pytest + E2E | pass |
| Account deletion removes habits, XP, badges and connections | yes | pytest | pass |
| "Why this works" notes with references (DOI links verified) | yes | pytest (every activity has a note and references) + E2E | pass. References checked by hand against PubMed/publishers |
| One-click live session: start, pause, camera off (public), end → save / discard | yes | E2E | pass |
| Voice emotion from the same speech as the chat (segment capture, EMORA's own voice excluded) | yes | Chrome with a CREMA-D recording as microphone + simulated recognition | pass (3 clips scored). **Needs a manual test with a real microphone and speakers** |
| Speech-text emotion per utterance (Gemini), failures stored as errors | yes | pytest + E2E (test double) | pass. Real Gemini ratings not checked |
| Strain estimate formula, levels, trend, exclusion of unreliable modalities | yes | pytest | pass. A labelled heuristic, not a validated stress measure |
| Breathing pop-up when strain is high/rising | yes | E2E | pass |
| Strain check-in: needs 3 high sessions on 2 days, opt-in only, 3-day cooldown, no scores in email | yes | pytest | pass |
| Chat while Gemini is down keeps the user's message | yes | pytest + E2E | pass |
| Daily check-ins | yes | pytest + E2E | pass |
| Assessment: face-only, camera unavailable, transcription failure, voice unavailable, completion, closed session | yes | pytest (stand-in face model) + E2E (models off) | pass |
| Face model quality gates (invalid image, dark frame, no face ≠ neutral) | yes | pytest with real OpenCV | pass. **ViT inference itself not run** (model download blocked) |
| Voice emotion slot ("voice emotion model not available"; plug-in adapter works) | yes | pytest + E2E | pass |
| Voice emotion model (60-feature MLP): loads only with a passed validation; browser WAV recording; webm decode; API | yes | pytest + held-out Test (1,224 CREMA-D recordings) + Chrome check with model on | 57.8 % accuracy / macro F1 0.58 on unseen speakers; pitch features reproduced, not identical (see ml/voice/README.md) |
| Speech transcription | yes | pytest (stand-in), E2E shows honest "not installed" | **Whisper itself not run** |
| Fusion rules (renormalisation, exclusion, reliability levels) | yes | pytest | pass |
| Stress Evaluator V2 slot (503, never invents a score; adapter contract, input validation, history) | yes | pytest | pass |
| Insights: empty data ≠ zero, date filter, mixed records, corrections, association threshold | yes | pytest + E2E | pass |
| AI insight summary sends aggregates only | yes | pytest + E2E | pass |
| PDF report: valid PDF, user-scoped, empty history | yes | pytest + E2E download | pass |
| Recommendations, nudges (signal threshold, cooldown, quiet hours, opt-out), dismiss/snooze | yes | pytest | pass |
| Interactive grounding exercise recorded as completed | yes | E2E | pass. Breathing and timed exercises not E2E-tested (long timers) |
| Water tracking removed; "drink water" only as a suggestion | yes | pytest | pass (none existed in backend_2; no table or endpoint) |
| Trusted contacts: add, confirm link, decline, edit email → re-confirm, duplicates | yes | pytest + E2E (real SMTP code → local SMTP server) | pass |
| SOS with location: event, one email with map link, real status, cancel + follow-up | yes | pytest + E2E | pass |
| SOS without location; no contacts; unverified contacts not alerted | yes | pytest + E2E | pass |
| SOS idempotency (same key, 60-second duplicate guard) | yes | pytest + E2E | pass |
| SOS email failure: 3 attempts, "failed" shown, retry succeeds after provider recovers | yes | pytest + E2E (SMTP server stopped/restarted) | pass |
| SOS independent of Gemini and maps | yes | pytest | pass |
| Resend provider (accepted, 429 transient, 422 permanent, timeout) | yes | pytest (mocked HTTP) | pass. **Not tested against the real Resend API** |
| SMTP provider (accepted, auth failure, disconnect) | yes | pytest (mocked) + E2E (local SMTP server) | pass. **Not tested against Gmail** |
| Professional-support search parsing, missing fields stay empty, failure message | yes | pytest (recorded Overpass response) | pass. **Live Overpass API not reachable from the test environment** |
| `/health` without secrets | yes | pytest | pass |
| Deployment configs (`render.yaml`, `vercel.json`) | written | not deployed | Not executed |

## Known limitations

1. **Real Gemini not exercised.** Run one journal reflection and one chat message after setting `GEMINI_API_KEY` to confirm the model name and structured output with your key.
2. **Face model and Whisper not exercised.** Install `requirements-ml.txt` locally and run one assessment with the camera to confirm. They need about 2 GB RAM on the server.
3. **Real email delivery not exercised.** After configuring Resend or Gmail, add yourself as a trusted contact and run one SOS. Use only test recipients.
4. **Live OpenStreetMap search not exercised.** OSM coverage of clinics in India is incomplete. Results show what exists; nothing is invented.
5. **Delivery confirmation**: no provider webhook is connected, so statuses stop at "accepted by provider". Resend webhooks could set `delivery_status` later.
6. **Rate limiting is per process.** It is enough for one Render instance; multiple instances would need Redis.
7. **Stress Evaluator V2 does not exist yet** and shows "Stress evaluation not available". The voice emotion model is available (switch it on with `VOICE_EMOTION_ADAPTER`); it was tested on acted studio speech only, and RAVDESS Test recordings could not be included.
8. **Existing users and data from backend_2** (browser `localStorage` accounts and the Supabase `video_analytics` / `voice_analytics` / `chat_history` tables) are not migrated. Users register again.
9. Not tested: Safari/Firefox, mobile layouts, accessibility with a screen reader.

## Update 17

- Backend: 147 passed. The new tests in tests/test_messages.py cover follow back, close-friends-only messaging, crisis language in messages, and account deletion.
- E2E: 25/25 journeys passed. F1 now covers accept, follow back, the heart request, accepting it in Requests, the red heart for both people, and a message sent each way with the unread badge.
- Frontend: tsc and the build are OK. eslint reports 0 errors.

## Update 19

- Backend: 150 passed. New test: two accounts with different progress earn different XP, and penalties are capped.
- E2E: 25/25 passed. The habits journey checks the XP card and the per-habit XP; the community journey checks that the quote is shown.
