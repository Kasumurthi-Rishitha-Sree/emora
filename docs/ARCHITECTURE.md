# EMORA architecture and integration

## 1. Folder structure

```
backend/
  app/
    main.py                 FastAPI app, CORS, routers, error handlers
    core/                   config (env), security (bcrypt, JWT), errors, rate limiting, time helpers
    db.py, models.py        SQLAlchemy engine + all tables
    deps.py                 get_current_user (every protected route)
    routers/                one file per feature (auth, users, dashboard, journal, checkins, chat,
                            assessments, stress, speech, insights, reports, contacts, sos, support, health)
    services/               business logic, no HTTP:
      gemini.py             the only Gemini client (timeouts, retries, error mapping, JSON validation)
      emotion_analysis.py   journal prompt, schema, vocabulary, evidence verification
      companion.py          chat prompt + controlled context retrieval
      safety.py             crisis-language screen + helplines
      face_model.py         ViT facial expression on browser frames (+ quality gates)
      transcription.py      faster-whisper speech-to-text
      model_registry.py     voice-emotion and stress-evaluator adapter slots
      fusion.py             reliability-aware rule-based fusion (assessment-v1)
      insights.py           computed analytics
      recommendations.py    activity catalogue, ranking, nudges
      email.py              Resend / SMTP / console / none providers
      sos.py                alert dispatch, retries, follow-ups, location retention
      places.py             OpenStreetMap professional-support search
      report_pdf.py         ReportLab PDF
  migrations/               Alembic (initial schema)
  tests/                    64 pytest tests
frontend/src/
  api/                      client.ts (axios, token, error shape), index.ts (typed calls), types.ts
  context/                  AuthContext (JWT), LocationContext (one-shot geolocation), ThemeContext
  hooks/                    useCameraFrames, useAudioRecorder, useTextToSpeech
  components/               ui.tsx (cards, badges, dialogs), CheckInWidget, Exercises, NudgePopup, Navbar …
  pages/                    Landing, Login, Dashboard, Journal, IntegratedSession, Insights, Wellness,
                            Consultation (support), Contacts, Sos, Settings
e2e/                        run_stack.sh, fake_gemini.py, smtp_sink.py, journeys.py
```

## 2. Feature dependencies (what may fail without breaking what)

| Feature | Needs | Works without |
|---|---|---|
| Auth, journal save/edit/history, check-ins, contacts, insights (numbers), PDF | DB | Gemini, ML, email, maps |
| Journal reflection, companion chat, insight summary | DB + Gemini | ML, email, maps |
| Assessment | DB + whichever modalities exist | any single modality; Gemini |
| SOS | DB + email provider | Gemini, ML, maps, location |
| Professional-support search | OpenStreetMap | everything else |
| Stress Evaluator V2 | its own adapter | everything else (independent) |

Failures are reported, never faked: AI errors return `ai_*` codes with an honest message, unavailable models say so, SOS reports per-contact outcomes, and no endpoint returns success for a failed operation.

## 3. API

Every endpoint except `/health`, register/login and the contact-confirmation link needs `Authorization: Bearer <token>`. Every record is filtered by the authenticated user; another user's id returns 404. Errors are `{"error": {"code", "message", "details?"}}`. Interactive docs: `/docs` (development).

| Method & path | Purpose |
|---|---|
| `GET /health` | Dependency status (DB, Gemini configured, email provider, models), no secrets |
| `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` | Accounts (rate-limited) |
| `PATCH /api/users/me`, `GET /api/users/me/export`, `DELETE /api/users/me` | Preferences, data export, account deletion (password required) |
| `GET /api/dashboard` | Summary assembled from independent sections |
| `GET/POST /api/journal`, `GET/PUT/DELETE /api/journal/{id}` | Entries; `PUT` needs `base_version` (autosave conflict detection) |
| `POST /api/journal/{id}/analyze` | Gemini reflection (cached per content+prompt version) |
| `POST /api/journal/{id}/analyses/{aid}/feedback` | Confirm / correct / mark inaccurate (stored separately) |
| `GET /api/journal/emotions` | Allowed emotion vocabulary |
| `GET/POST /api/checkins`, `DELETE /api/checkins/{id}` | Daily check-ins |
| `POST /api/chat`, `GET /api/chat/conversations[/{id}]`, `DELETE …` | Companion |
| `POST /api/speech/transcribe` | Speech-to-text for chat input |
| `GET /api/assessments/models`, `POST /api/assessments`, `GET /api/assessments[/{id}]` | Assessment sessions |
| `POST /api/assessments/{id}/face-frame` / `audio` / `complete` | Modalities and consolidation |
| `GET /api/stress/status`, `POST /api/stress/evaluate`, `GET /api/stress/history` | Stress Evaluator V2 slot (503 until a model exists) |
| `GET /api/insights`, `POST /api/insights/summary` | Computed analytics; AI summary of aggregates |
| `GET /api/reports/pdf` | PDF report |
| `GET /api/recommendations`, `GET /api/recommendations/nudge`, `GET/POST /api/interventions` | Wellness engine |
| `GET/POST /api/contacts`, `PATCH/DELETE /api/contacts/{id}`, `POST /api/contacts/{id}/send-verification`, `GET /api/contacts/verify/{token}` | Trusted contacts with email confirmation |
| `GET /api/sos/readiness`, `POST /api/sos/activate` (header `Idempotency-Key`), `GET /api/sos/events`, `GET /api/sos/{id}`, `POST /api/sos/{id}/cancel` / `resolve` / `retry` | Emergency workflow |
| `GET /api/support/search?lat&lng&radius_km`, `GET /api/support/helplines` | Professional support |

Mapping to the suggested contract: `/api/emotion/analyze` → `/api/journal/{id}/analyze`; `/api/emotion/assessment` → `/api/assessments…`; `/api/location` is part of `/api/sos/activate` (location is only stored with an emergency event).

## 4. Database

```
users ─┬─< journal_entries ─< journal_analyses ─< emotion_corrections
       ├─< checkins
       ├─< conversations ─< chat_messages
       ├─< assessment_sessions ─< modality_predictions
       ├─< stress_assessments
       ├─< intervention_interactions
       ├─< trusted_contacts
       ├─< emergency_events ─< notification_attempts (>─ trusted_contacts, SET NULL)
       └─ audit_logs (user id kept as plain column)
```

* Every table has `user_id` (FK, `ON DELETE CASCADE`) and timestamps; indexes on `(user_id, created_at)` for history queries.
* Analyses are never overwritten: each run is a new row with `model` and `prompt_version`; corrections are separate rows.
* Unique constraints: user email; `(user_id, email)` for contacts; `(user_id, idempotency_key)` for emergency events.
* Schema changes go through Alembic (`alembic revision --autogenerate`, `alembic upgrade head`). A test checks that migrations and models agree and can be downgraded.
* SQLite for development, Postgres in production (Supabase/Render). The old split between Supabase tables and browser `localStorage` is gone: the backend database is the single source of truth.
* Backups: use the provider's automatic backups (Supabase daily, Render paid Postgres). Before a migration in production, take a manual backup; `alembic downgrade -1` rolls back one step.

## 5. AI and ML

**Gemini** (`services/gemini.py`): one client, key only on the server, configurable model, 30 s timeout, one retry for timeouts/429/5xx, errors mapped to honest messages. Uses:

* Journal reflection: JSON with a fixed schema. Labels must come from a 33-emotion vocabulary (synonyms normalised), numbers are range-checked, and **evidence quotes that do not appear in the entry are removed**. Invalid output is retried once, then stored as a failed analysis (never as a fake result). It distinguishes expressed vs inferred emotions and carries an uncertainty note.
* Companion: natural-voice system prompt, "support" or "just listen" mode, at most 12 previous turns, optional context of **emotion labels and dates only** (never journal text) from the last 7 days, crisis handling.
* Insight summary: receives aggregated statistics only.
* Gemini never produces stress scores, never triggers SOS and is told it cannot send messages.

**Safety**: a phrase screen (`services/safety.py`, English + common Hinglish) flags, most serious first: `method_request` (asking about pills, poison, hanging, lethal doses…), `suicide_plan` (planning, notes, goodbyes, "for weeks"), `self_harm`, `immediate_danger`. It runs on chat, journal, transcripts and live-session speech.
* Helplines (112, Tele-MANAS 14416) appear at once with call buttons and a one-tap **"Let my trusted contacts know"** (all confirmed contacts, at most once per 10 min).
* `method_request` is **never sent to Gemini**: a fixed caring reply is used, so EMORA cannot give method, dose or means information. The companion prompt also forbids it for every other message.
* **Automatic crisis alert, no tap needed**: every confirmed contact is emailed at once ("may need you right now", call/112/Tele-MANAS guidance), unless the user turned crisis alerts off for that contact (`notify_on_crisis`, on by default; contacts are told about this when they agree to be a trusted contact). At most once per hour. The companion is told truthfully who was emailed. Emails never include what the user wrote. SOS (with location) is still never activated automatically.

**Live session (one click)**: Start turns on the camera (unless "Camera off (public)"), the hands-free chat and voice capture together; Pause/Resume; End → Save or Discard (Discard deletes the session and everything recorded in it). Inputs per modality:
* face: one browser frame every 2 s → `/face-frame`;
* voice: the same speech said to the companion is cut into sentence-sized raw-PCM WAV clips (energy detector, 1.5–10 s, only while EMORA is listening so its own voice is never scored) → `/audio?transcribe=false`;
* text: each message the person says or types → `/text` → Gemini rates its tone on the five shared labels (`text-emotion-v1`; failures are stored as errors, never as neutral).

**Emotional strain estimate (`strain-estimate-v1`, `services/strain.py`)**: 100 × Σ weight × fused probability, weights fear 1.0, sad 0.9, angry 0.8, neutral 0.15, happy 0, using the same reliability-aware fusion. Live value = last 90 s; trend vs the 90 s before (±10 points). Levels: <35 low, 35–59 moderate, ≥60 high. It is **labelled an estimate, not a stress measurement** (no model was trained on stress labels) and is separate from Stress Evaluator V2. A floating breathing guide (top right) opens when strain is high or rising (at most every 10 min).

**Insights**: besides the existing charts, `emotion_lines` (count of each of the 6 most frequent emotions per local day, from check-ins, journal reflections and saved live sessions), `strain_by_day`, and `events` (a timestamped list in the user's time zone). Ranges 7/30/90/365 days.

**PDF report (`services/report_periods.py`)**: `GET /api/reports/pdf?period=all|day|week|month|year` (Dashboard → "Your report"). Cover page with an at-a-glance table, then one section per period: plain-language highlights, feelings bar chart, pleasant-vs-difficult pie, per-day (per-month for the year) trend lines, strain line, and a timestamped list of moments. The older `?days=N` report still works.

**Adaptive wellness suggestions (`services/recommendations.py`, `services/wellness_catalog.py`)**: 16 activities. Ranking uses the last 7 days of feelings with a 24 h half-life (check-ins strongest, journal by trust level, live-session expressions, high strain counts as "stressed"), then the person's own history over 60 days: "Did this help? Yes" raises an activity (up to +150%), "Not really" lowers it, repeated dismissals sink it, and doing it today halves it for variety. With no recent signal, things that helped before come first. Every activity has a plain "why it works" note and references (papers with DOI links, books, a WHO report), each checked against PubMed or the publisher.

**Community (`routers/social.py`)**: unique usernames (3-20 of `a-z 0-9 _ .`; existing accounts got one from their email), search by username or name, follow requests that the other person accepts, and mutual close friends: once two people are connected (an accepted follow either way), either can send a close-friend request; when the other accepts, both are close friends. Either can end it, and it ends automatically if the connection is removed. Old one-sided close marks were converted into pending requests.
| Who | Sees |
|---|---|
| Any signed-in user | username, name, bio, level, XP, streaks, badges, leaderboard rank |
| Accepted followers (either direction counts for the "Friends" leaderboard) | habit trends shared with "followers" (per habit: followers / close only / only me) |
| Close friends (mutual) | habits shared with "close", plus a limited mood view: main check-in feeling per day and whether it was mostly pleasant or difficult (can be switched off) |
| Nobody | journal, chats, sessions, strain, crisis/SOS data, check-in notes and intensity, email |

**Habits (`services/habits.py`)**: water (ml, default goal 2,000), sleep (7-9 h), exercise (min, default 30, counted up to 120), caffeine (mg, limit 400), steps (default 7,000); quick-log buttons, today or up to 7 days back, 7/30/90-day trends.

**XP, levels, streaks, badges (`services/gamification.py`)**: an idempotent XP ledger. Check-in 10 (+2 per streak day, up to 20), journal 15 (2/day), exercise 10 (3/day), live session 15 (2/day), logging habits 5, each healthy habit goal 10 (caffeine 5); 150 XP a day at most. Habit XP is recomputed when entries change (e.g. sleep over 9 h removes it). Mood never earns or costs XP. Level n starts at 50·n·(n-1) XP. One day streak (current and best): a day counts if you did anything that earns XP (check-in, journal, exercise, habit log, live session). 14 badges. Leaderboards: Friends or Everyone (opt-out in Settings), this week or all time.

**Strain check-in (`services/wellbeing.py`)**: after a saved session, if strain was ≥60 in at least 3 saved sessions on at least 2 days within 7 days, contacts the user opted in (`notify_on_strain`) get a gentle "please check in" email, at most once every 3 days, with no scores or details. Every message sent to contacts outside SOS is logged in `wellbeing_alerts` and shown to the user.

**Facial expression**: the `trpakov/vit-face-expression` model and Haar face detection from `backend_2`. Frames now come from the user's browser (≈1 every 1.5 s, not stored as images); the old version opened the server's webcam. Quality gates: undecodable, too dark, no face, face too small, too blurry. A missing face is reported as `no_face`, never as neutral. Labels come from the model config instead of a hard-coded list.

**Voice emotion**: the 60-feature MLP (`backend/models/voice`, see `ml/voice/README.md`), loaded only with a passed validation; "voice emotion model not available" when switched off.

**Speech**: faster-whisper. Transcripts are kept separate from emotion; spoken words are not scored for emotion in this version.

**Fusion (assessment-v1)**: rule-based and documented in `services/fusion.py`. Shared labels angry/fear/happy/neutral/sad. Base weights face 0.5, voice 0.3, text 0.2 (from the original multimodal config) × per-modality reliability (confidence × quality). Modalities with reliability < 0.2 are excluded and missing ones never count as neutral. Weights are renormalised over what is available. Overall reliability high/medium/low; a single modality can never be "high". It is not a trained or validated fusion model. Modality-level outputs and the consolidated result are both stored.

**Stress Evaluator V2**: separate slot; `/api/stress/evaluate` returns 503 "Stress evaluation not available". With an adapter it validates required inputs, stores every result with its model version, never overwrites history, and labels results as ML output.

## 6. Emergency workflow

1. The user presses SOS, then sees a 5-second countdown with **Cancel** and **Send now**.
2. Location is requested once (8 s timeout). Denied, timed-out or unsupported location just continues without it.
3. `POST /api/sos/activate` with a client-generated `Idempotency-Key`. The same key, or any new SOS within 60 s of an active one, returns the existing event: no duplicate event, no duplicate emails.
4. The server creates the event and one notification row per **confirmed and enabled** contact. No contacts → status `no_contacts`, and the UI says nobody was notified and shows 112 / 14416.
5. A background task sends emails. Transient errors are retried up to 3 times (2 s / 5 s backoff), permanent errors are not. Each row records attempts, provider, provider message id and the last error.
6. The status is computed from real outcomes: `sent` (all accepted by the provider), `partially_sent`, `failed`. "Accepted by provider" is shown as **delivery not confirmed**, because no delivery webhook is connected.
7. The frontend polls `GET /api/sos/{id}` every 2 s while alerts are in flight. The user can **retry failed alerts**, **cancel** (contacts who were alerted get a "cancelled" email) or mark **I'm safe** (a "safe now" email).
8. The email contains name, time, optional custom message, a Google Maps link only if location was shared, the user's email to reply to, the event reference, and a note that EMORA is not an emergency service. No journal, chat or wellness data.
9. Precise location is erased after `LOCATION_RETENTION_DAYS`.

## 7. How the pieces connect

* **Journal → Gemini**: on explicit "Reflect" only (never per keystroke). Results are cached by content hash and prompt version and stored separately from the text.
* **Journal → Insights**: the latest completed analysis per saved entry. The user's correction replaces the AI label; entries marked "inaccurate" are excluded.
* **Stress V2 → history**: `stress_assessments`, shown in insights, PDF and dashboard. Today these show "Stress evaluation not available".
* **Assessment → insights**: consolidated dominant expression and reliability per completed session. Low-reliability results do not feed recommendations.
* **Recommendations**: recent check-ins (strongest signal), journal emotions (corrections > confirmed > AI with confidence ≥ 0.7), medium/high-reliability assessments (weak), preferences and past interactions (dismissed 24 h, snoozed until time, completed 4 h). Nudges need a strong recent signal, respect a 2 h cooldown, a daily limit and quiet hours, and never fire on one uncertain prediction. Repeated distress or a recent crisis flag adds "professional support".
* **Companion context**: only if the user allows it (setting + per-chat toggle), only labels and dates.
* **Contacts → SOS**: only `verified` + `notify_enabled` contacts are alerted. Confirmation is by an emailed link (confirm/decline), and a changed email address must be confirmed again.
* **SOS → maps/email**: the location becomes a plain Google Maps link (no API key). Email goes through the provider abstraction. Maps are never required for sending.
* **SOS status → frontend**: from notification rows via polling; every status text matches what actually happened.

## Connections and close-friend messages (v17)

- Instagram-style flow. To follow someone you send a request, and it counts once they accept. After you accept a request, a "Follow back" button appears.
- The Followers list shows each person's initial avatar, their follow state, and a remove button.
- The Following list is the only place with a heart.
  - Grey heart: tap it to send a close-friend request.
  - Pink, pulsing heart: your request is pending. Tap it to cancel.
  - Red heart: you are close friends, and the heart is red on both sides. Tap it to end the close friendship.
- Incoming close-friend requests appear only in Requests, with Accept and Decline.
- Close friends can message each other through `/api/messages`.
  - Messages are stored on the server. They are not end-to-end encrypted, and the UI says so.
  - The UI checks for new messages every 4 seconds.
  - If the close friendship ends, the chat history stays readable but sending is blocked.
  - If a message contains crisis language, the sender sees helplines. The recipient gets a gentle prompt to check on their friend, with emergency numbers.
- Migration `bbd6a9441e74` creates `direct_messages` and clears all existing follows and close friendships, so everyone starts fresh.

## Habit XP (v19)

Habit XP is recalculated for the whole day each time a habit is logged or deleted.

- Water, exercise and steps: up to 10 XP each, in proportion to the goal.
- Sleep: 7-9 h = 10, 6-7 or 9-10 h = 5, 5-6 or over 10 h = 0, under 5 h = -5.
- Caffeine: up to 400 mg = 5, 401-600 mg = -5, over 600 mg = -10.
- Logging any habit adds 5.
- Penalties are capped at -15 a day and are stored as one `habit_penalty` ledger row. Only positive XP counts toward the 150/day cap, and the level never drops below 1.

## Soft glass theme (frontend-redesign branch)

- Light and dark modes. The choice is stored in localStorage `emora-mode` (light/dark/system), and the `dark` class is set before first paint in index.html.
- Every Tailwind colour class (slate, gray, cyan, red, ...) resolves to CSS variables from `src/theme-palette.css`, which `theme-colors.cjs` generates. In light mode the light text shades flip to dark ones, so the existing pages read correctly without rewriting each class.
- `text-onaccent` keeps text white on solid coloured buttons in both modes.
- Frosted cards use `.glass` / `.glass-strong`, with colour clouds behind the page (body::before). The Plus Jakarta Sans font is bundled with the app.
- Navigation is a labelled sidebar on large screens and a slide-out menu on phones.

## Face Analysis Lab (demo only)

- When `FACE_LAB=true`, every face frame in a live session is recorded under `backend/face_lab_data/<session>/`: a small JPEG thumbnail with the face box drawn on it (green if kept, red if dropped), and a line in `frames.jsonl` with the quality checks against their thresholds, the raw 7-class and mapped probabilities, and the accept/drop reason.
- When the session is saved, `summary.json` records the confidence-weighted aggregation step by step, the projection onto the 5 shared labels, the face weight in the fusion, and the strain estimate.
- The page at `/face-lab` (one static HTML file, no outside libraries) polls for newly saved sessions and shows a top-right notification that opens the breakdown.
- Safeguards: it is off by default, only reachable from the same computer, discarded sessions are deleted, there is a "Delete all lab data" button, the folder is git-ignored, and the live session page shows a notice while it is on.
