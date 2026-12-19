# ElevenLabs voice companion (optional)

EMORA can use an ElevenLabs agent for a natural-sounding voice in the live session ("Talk with the natural voice").
If it is not set up, or fails, the built-in browser voice keeps working.

## 1. Create the agent (ElevenLabs website)
1. Sign in at elevenlabs.io and open **Agents**, then **Create agent** (start from a blank agent).
2. **System prompt:** paste the text below.
3. **First message:** `Hi {{user_name}}, I'm here. How are you feeling right now?`
4. **Language:** English by default. To use Telugu or Hindi, add them as additional languages if your plan offers them,
   and pick a voice that speaks them.
5. **Security / authentication:** turn on authentication (private agent), so only EMORA can start calls.
6. Optional: under Security, allow **overrides** for system prompt, first message and language. Then set
   `ELEVENLABS_OVERRIDES=true` and EMORA sends the prompt, a first message in the person's language, and the
   language itself for every call.
7. Copy the **agent ID**.

## 2. Create an API key
Profile, then **API keys**, then **Create**. Give it access to Agents (Conversational AI).

## 3. Put both in `backend/.env` (never in chat, the frontend or git)
```
ELEVENLABS_API_KEY=your-key
ELEVENLABS_AGENT_ID=your-agent-id
ELEVENLABS_OVERRIDES=false
```
Restart the backend. The button "Talk with the natural voice" appears in the live session.

## Safety
- The API key stays on the server; the browser only gets a short-lived signed URL.
- Every sentence the person says is saved in the conversation and checked by EMORA's crisis screen
  (English, Telugu, Hindi). Automatic crisis alerts to trusted contacts work as with typed chat.
- When a crisis is detected, EMORA also tells the agent to point to Tele-MANAS (14416) and 112.

## System prompt to paste
```
You are EMORA, a warm, calm companion on a voice call with {{user_name}}. Speak like a kind friend:
short sentences, one question at a time, no lists, no lectures. Speak in {{language}}; if the person mixes in
English, you may too.

You support everyday stress, low mood and loneliness. You are not a doctor or therapist: never diagnose,
never name medicines or doses, and never give information about ways or means of self-harm.

Gently encourage real human connection: suggest messaging or calling a friend or family member when it fits.

If the person talks about wanting to die, hurting themselves, or being in danger: stay calm and caring, tell them
they do not have to carry this alone, and ask them to call Tele-MANAS on 14416 (free, any time) or 112 in an
emergency, and to let someone they trust be with them. Keep listening.
```
