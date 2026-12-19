import { useCallback, useEffect, useRef, useState, type MutableRefObject } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { AudioLines, History, Mic, MicOff, PhoneOff, Plus, Send, Trash2, Volume2, VolumeX, X } from 'lucide-react';
import { chatApi, speechApi, voiceAgentApi } from '../api';
import { ApiError, errorMessage } from '../api/client';
import { streamChat } from '../api/chatStream';
import type { Safety, WellbeingAlert } from '../api/types';
import { useAudioRecorder } from '../hooks/useAudioRecorder';
import { useTextToSpeech } from '../hooks/useTextToSpeech';
import { useVoiceConversation, type VoiceState } from '../hooks/useVoiceConversation';
import { useElevenAgent } from '../hooks/useElevenAgent';
import { useTheme } from '../context/ThemeContext';
import { useLang } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { NeonButton } from './NeonButton';
import { ErrorDisplay } from './ErrorDisplay';
import { convertWebmToWav } from '../utils/audioConverter';
import { accentHex, fmtDate } from '../utils/theme';

interface Message {
  key: string;
  role: 'user' | 'assistant';
  text: string;
  failed?: boolean;
  streaming?: boolean;
  /** A standard reply sent while the AI was busy (not written by the AI). */
  quick?: boolean;
}

const CONV_KEY = 'emora_conversation_id';
const GREETING = "How are you feeling today? What's on your mind?";

const ACTION_LINKS: Record<string, { label: string; to: string }> = {
  breathing: { label: 'Try box breathing', to: '/wellness?activity=box_breathing' },
  short_break: { label: 'Take a short break', to: '/wellness?activity=short_break' },
  contact_trusted_person: { label: 'Help me message someone', to: '/reach-out' },
  journal: { label: 'Write it in your journal', to: '/journal' },
  crisis_resources: { label: 'Find professional support', to: '/consultation' },
  sos: { label: 'Open SOS', to: '/sos' },
};

let keySeq = 0;
const k = () => `m${++keySeq}`;

const toWavFile = async (blob: Blob) => {
  let wav: Blob = blob;
  if (blob.type.includes('webm') || blob.type.includes('ogg')) wav = await convertWebmToWav(blob);
  if (!wav.size) throw new Error('No audio was recorded.');
  return new File([wav], 'recording.wav', { type: 'audio/wav' });
};

const VOICE_LABEL: Record<string, string> = {
  starting: 'Starting…',
  listening: 'Listening… just talk',
  thinking: 'Thinking…',
  speaking: 'Speaking… talk to interrupt',
};

export interface CompanionControl {
  startVoice: () => Promise<boolean>;
  stopVoice: () => void;
  voiceState: () => VoiceState;
}

interface Props {
  onSafety: (s: Safety | null) => void;
  speechToTextAvailable?: boolean;
  /** every message the person sends (typed or spoken), e.g. for live speech-text emotion */
  onUserMessage?: (text: string, spoken: boolean) => void;
  /** an automatic crisis alert was sent to opted-in contacts */
  onCrisisAlert?: (a: WellbeingAlert) => void;
  onVoiceState?: (s: VoiceState) => void;
  /** lets a parent (the one-click live session) start/stop hands-free voice */
  controlRef?: MutableRefObject<CompanionControl | null>;
}

export const CompanionChat = ({ onSafety, speechToTextAvailable, onUserMessage, onCrisisAlert, onVoiceState, controlRef }: Props) => {
  const { colors } = useTheme();
  const { user } = useAuth();
  const { t, lang, speech } = useLang();
  const [messages, setMessages] = useState<Message[]>([{ key: k(), role: 'assistant', text: GREETING }]);
  const [conversationId, setConversationId] = useState<string | null>(() => sessionStorage.getItem(CONV_KEY));
  const [inputText, setInputText] = useState('');
  const [mode, setMode] = useState<'support' | 'listen'>('support');
  const [useContext, setUseContext] = useState(true);
  const [busy, setBusy] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [actions, setActions] = useState<string[]>([]);
  const [readAloud, setReadAloud] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [history, setHistory] = useState<{ id: string; title: string; updated_at: string }[] | null>(null);
  const [transcribing, setTranscribing] = useState(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const convRef = useRef<string | null>(conversationId);
  const abortRef = useRef<AbortController | null>(null);
  const tts = useTextToSpeech(speech);
  const recorder = useAudioRecorder();
  const lastBlobRef = useRef<Blob | null>(null);

  const setConv = (id: string | null) => {
    convRef.current = id;
    setConversationId(id);
    if (id) sessionStorage.setItem(CONV_KEY, id);
    else sessionStorage.removeItem(CONV_KEY);
  };

  const loadConversation = useCallback(async (id: string) => {
    const c = await chatApi.conversation(id);
    setMessages(c.messages.length ? c.messages.map((m) => ({ key: m.id, role: m.role, text: m.content, quick: m.model === 'offline-fallback' })) : [{ key: k(), role: 'assistant', text: GREETING }]);
    setConv(c.id);
    setActions([]);
    onSafety(null);
  }, [onSafety]);

  useEffect(() => {
    if (conversationId) loadConversation(conversationId).catch(() => setConv(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages]);

  // ---------------- sending (streamed) ----------------
  const voiceRef = useRef<ReturnType<typeof useVoiceConversation> | null>(null);

  const send = useCallback(
    async (text: string, opts: { voice?: boolean } = {}) => {
      const msg = text.trim();
      if (!msg) return;
      const v = voiceRef.current;
      onUserMessage?.(msg, !!opts.voice);
      const botKey = k();
      setMessages((p) => [...p, { key: k(), role: 'user', text: msg }, { key: botKey, role: 'assistant', text: '', streaming: true }]);
      setInputText('');
      setBusy(true);
      setChatError(null);
      // a new spoken message replaces a reply that is still arriving (you talked over it)
      if (opts.voice && abortRef.current) abortRef.current.abort();
      const replyId = opts.voice && v ? v.beginReply() : 0;
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      let full = '';
      try {
        const done = await streamChat(
          { message: msg, conversation_id: convRef.current, mode, use_context: useContext, voice: !!opts.voice, language: lang },
          {
            onStart: (s) => {
              setConv(s.conversation_id);
              onSafety(s.safety);
              if (s.crisis_alert) onCrisisAlert?.(s.crisis_alert);
            },
            onDelta: (t) => {
              full += t;
              setMessages((p) => p.map((m) => (m.key === botKey ? { ...m, text: full } : m)));
              if (opts.voice) v?.speakChunk(t, replyId);
            },
          },
          ctrl.signal,
        );
        setMessages((p) => p.map((m) => (m.key === botKey ? { ...m, text: done.assistant_message.content, streaming: false, quick: !!done.fallback } : m)));
        setActions(done.suggested_actions);
        if (opts.voice) v?.endOfReply(replyId);
        else if (readAloud) tts.speak(done.assistant_message.content);
      } catch (err) {
        if ((err as Error).name === 'AbortError') {
          setMessages((p) => p.map((m) => (m.key === botKey ? { ...m, streaming: false, text: m.text ? `${m.text} …` : '(interrupted)' } : m)));
          return;
        }
        setMessages((p) =>
          p
            .filter((m) => !(m.key === botKey && !m.text))
            .map((m, i, arr) => (i === arr.length - 1 && m.role === 'user' ? { ...m, failed: true } : m.key === botKey ? { ...m, streaming: false, failed: true } : m)),
        );
        setChatError(`${errorMessage(err)} Your message was saved; you can try again.`);
        if (err instanceof ApiError) {
          const d = err.details as { conversation_id?: string; safety?: Safety } | undefined;
          if (d?.conversation_id) setConv(d.conversation_id);
          if (d?.safety) onSafety(d.safety);
        }
        if (opts.voice) v?.endOfReply(replyId, 'Sorry, I could not answer just now. Please say that again in a moment.');
      } finally {
        if (abortRef.current === ctrl) {
          setBusy(false);
          abortRef.current = null;
        }
      }
    },
    [mode, useContext, readAloud, tts, onSafety, onUserMessage, onCrisisAlert],
  );

  const voice = useVoiceConversation({ lang: speech, onUtterance: (text) => void send(text, { voice: true }) });

  // natural voice (ElevenLabs agent): every sentence is saved and the person's words are crisis-screened by EMORA
  const agent = useElevenAgent({
    onUserText: (text) => {
      setMessages((p) => [...p, { key: k(), role: 'user', text }]);
      onUserMessage?.(text, true);
      voiceAgentApi
        .turn({ conversation_id: convRef.current, role: 'user', text })
        .then((r) => {
          setConv(r.conversation_id);
          if (r.safety) {
            onSafety(r.safety);
            agent.note('SAFETY: the person may be at risk. Stay calm and caring, and ask them to call Tele-MANAS on 14416 or 112, and to let someone they trust be with them.');
          }
          if (r.crisis_alert) onCrisisAlert?.(r.crisis_alert);
        })
        .catch(() => undefined);
    },
    onAgentText: (text) => {
      setMessages((p) => [...p, { key: k(), role: 'assistant', text }]);
      voiceAgentApi.turn({ conversation_id: convRef.current, role: 'agent', text }).then((r) => setConv(r.conversation_id)).catch(() => undefined);
    },
  });
  const agentOn = agent.state !== 'off';
  const AGENT_LABEL = { off: '', connecting: 'Connecting the natural voice…', listening: 'Listening… just talk', speaking: 'Speaking…' } as const;
  voiceRef.current = voice;
  const voiceOn = voice.state !== 'off';
  const voiceStateRef = useRef<VoiceState>('off');
  voiceStateRef.current = voice.state;
  useEffect(() => {
    onVoiceState?.(voice.state);
  }, [voice.state, onVoiceState]);
  if (controlRef) {
    controlRef.current = { startVoice: voice.start, stopVoice: voice.stop, voiceState: () => voiceStateRef.current };
  }

  const retryLast = () => {
    const last = [...messages].reverse().find((m) => m.role === 'user' && m.failed);
    if (!last) return setChatError(null);
    setMessages((p) => p.filter((m) => m.key !== last.key && !(m.role === 'assistant' && m.failed)));
    void send(last.text);
  };

  const newConversation = () => {
    abortRef.current?.abort();
    setConv(null);
    setMessages([{ key: k(), role: 'assistant', text: "Let's start fresh. What's on your mind?" }]);
    onSafety(null);
    setActions([]);
    setChatError(null);
  };

  const openHistory = async () => {
    setHistoryOpen(true);
    setHistory(null);
    try {
      setHistory((await chatApi.conversations()).items);
    } catch (e) {
      setChatError(errorMessage(e));
      setHistoryOpen(false);
    }
  };

  const deleteConversation = async (id: string) => {
    try {
      await chatApi.remove(id);
      setHistory((h) => h?.filter((c) => c.id !== id) || null);
      if (id === convRef.current) newConversation();
    } catch (e) {
      setChatError(errorMessage(e));
    }
  };

  // ---------------- fallback voice input (browsers without live speech recognition) ----------------
  useEffect(() => {
    const b = recorder.audioBlob;
    if (!b || recorder.isRecording || b === lastBlobRef.current) return;
    lastBlobRef.current = b;
    (async () => {
      setTranscribing(true);
      try {
        const r = await speechApi.transcribe(await toWavFile(b));
        if (r.status === 'ok' && r.text) await send(r.text);
        else setChatError(r.message || 'No speech detected.');
      } catch (err) {
        setChatError(errorMessage(err));
      } finally {
        setTranscribing(false);
        recorder.reset();
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recorder.audioBlob, recorder.isRecording]);

  const accent = accentHex(colors);

  return (
    <div className="relative">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-2xl font-bold" style={{ color: accent }}>
          {t('session.talk')}
        </h2>
        <div className="flex gap-1">
          <button onClick={openHistory} title="Chat history" aria-label="Chat history" className="p-2 rounded-lg border border-slate-700 text-gray-400 hover:text-white">
            <History size={18} />
          </button>
          <button onClick={newConversation} title="New conversation" aria-label="New conversation" className="p-2 rounded-lg border border-slate-700 text-gray-400 hover:text-white">
            <Plus size={18} />
          </button>
          <button
            onClick={() => {
              if (readAloud) tts.stop();
              setReadAloud(!readAloud);
            }}
            className="p-2 rounded-lg border border-slate-700 text-gray-400 hover:text-white"
            title={readAloud ? 'Stop reading typed replies aloud' : 'Read typed replies aloud'}
            aria-label="Read replies aloud"
          >
            {readAloud ? <Volume2 size={18} /> : <VolumeX size={18} />}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 mb-3 text-xs">
        {(['support', 'listen'] as const).map((m) => (
          <button key={m} onClick={() => setMode(m)} className={`px-3 py-1 rounded-full border ${mode === m ? 'border-cyan-400 text-cyan-200 bg-cyan-400/10' : 'border-slate-700 text-gray-400'}`}>
            {m === 'support' ? 'Support me' : 'Just listen'}
          </button>
        ))}
        <label className="flex items-center gap-1 text-gray-400 ml-auto" title="Lets EMORA see the emotions (not the text) of your recent check-ins and journal entries">
          <input type="checkbox" checked={useContext && !!user?.ai_context_enabled} disabled={!user?.ai_context_enabled} onChange={(e) => setUseContext(e.target.checked)} />
          use my recent moods
        </label>
      </div>

      <div ref={scrollRef} className="h-96 overflow-y-auto mb-4 space-y-3 pr-1">
        {messages.map((msg) => (
          <motion.div
            key={msg.key}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            className={`p-3 rounded-lg ${msg.role === 'user' ? `bg-${colors.primary}/20 border ml-auto max-w-[80%]` : 'bg-slate-800/50 border border-slate-700 max-w-[90%]'}`}
            style={msg.role === 'user' ? { borderColor: 'var(--glass-border)' } : {}}
          >
            <div className="text-xs text-gray-400 mb-1">
              {msg.role === 'user' ? 'You' : 'EMORA'}
              {msg.failed && <span className="text-red-300"> · not answered</span>}
              {msg.quick && <span title="The AI was busy, so EMORA sent a short standard reply. It will reply properly once the AI is back."> · quick reply while the AI reconnects</span>}
            </div>
            <div className="text-sm whitespace-pre-wrap">
              {msg.text}
              {msg.streaming && <span className="inline-block w-2 h-4 ml-0.5 align-middle bg-cyan-300/80 animate-pulse" />}
              {msg.streaming && !msg.text && <span className="text-gray-500">thinking…</span>}
            </div>
          </motion.div>
        ))}
      </div>

      {chatError && <ErrorDisplay message={chatError} onRetry={messages.some((m) => m.failed) ? retryLast : () => setChatError(null)} />}
      {voice.error && <ErrorDisplay message={voice.error} onRetry={() => void voice.start()} />}
      {recorder.error && <ErrorDisplay message={recorder.error} onRetry={() => recorder.reset()} />}

      {actions.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-3">
          {actions
            .filter((a) => ACTION_LINKS[a])
            .map((a) => (
              <Link key={a} to={ACTION_LINKS[a].to} className="text-xs px-3 py-1 rounded-full border border-slate-600 text-gray-300 hover:border-cyan-400">
                {ACTION_LINKS[a].label}
              </Link>
            ))}
        </div>
      )}

      {agentOn ? (
        <div className="rounded-xl border border-cyan-500/40 bg-slate-900/70 p-4 text-center" aria-live="polite" data-testid="agent-panel">
          <motion.div
            className="mx-auto mb-3 w-16 h-16 rounded-full flex items-center justify-center"
            style={{ background: `${accent}22`, border: `2px solid ${accent}` }}
            animate={agent.state === 'speaking' ? { scale: [1, 1.05, 0.97, 1.05, 1] } : { scale: [1, 1.1, 1] }}
            transition={{ duration: agent.state === 'speaking' ? 0.9 : 1.6, repeat: Infinity }}
          >
            <AudioLines size={26} style={{ color: accent }} />
          </motion.div>
          <div className="text-sm font-semibold text-white">{AGENT_LABEL[agent.state]}</div>
          <div className="text-xs text-gray-400 mt-1">Natural voice by ElevenLabs. What you say is saved here and checked for safety.</div>
          <button onClick={() => void agent.stop()} className="mt-3 px-3 py-1.5 rounded-lg border border-red-500/60 text-red-300 text-sm hover:bg-red-500/10">
            <PhoneOff size={14} className="inline mr-1" /> End call
          </button>
        </div>
      ) : voiceOn ? (
        <div className="rounded-xl border border-cyan-500/40 bg-slate-900/70 p-4 text-center" aria-live="polite">
          <motion.div
            className="mx-auto mb-3 w-16 h-16 rounded-full flex items-center justify-center"
            style={{ background: `${accent}22`, border: `2px solid ${accent}` }}
            animate={
              voice.state === 'listening'
                ? { scale: [1, 1.12, 1], boxShadow: [`0 0 0px ${accent}`, `0 0 25px ${accent}`, `0 0 0px ${accent}`] }
                : voice.state === 'speaking'
                  ? { scale: [1, 1.05, 0.97, 1.05, 1] }
                  : { opacity: [1, 0.5, 1] }
            }
            transition={{ duration: voice.state === 'speaking' ? 0.9 : 1.6, repeat: Infinity }}
          >
            <Mic size={26} style={{ color: accent }} />
          </motion.div>
          <div className="text-sm font-semibold text-white">{VOICE_LABEL[voice.state] || ''}</div>
          <div className="text-sm text-gray-300 min-h-[1.5rem] mt-1 italic">{voice.state === 'listening' ? voice.interim : ''}</div>
          <div className="flex justify-center gap-2 mt-3">
            {voice.state === 'speaking' && (
              <button onClick={voice.interrupt} className="px-3 py-1.5 rounded-lg border border-slate-600 text-gray-200 text-sm hover:bg-slate-800">
                <MicOff size={14} className="inline mr-1" /> Interrupt
              </button>
            )}
            <button onClick={voice.stop} className="px-3 py-1.5 rounded-lg border border-red-500/60 text-red-300 text-sm hover:bg-red-500/10">
              <PhoneOff size={14} className="inline mr-1" /> End voice chat
            </button>
          </div>
        </div>
      ) : (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void send(inputText);
            }}
            className="flex gap-2 mb-2"
          >
            <input
              type="text"
              value={inputText}
              maxLength={4000}
              onChange={(e) => setInputText(e.target.value)}
              placeholder={transcribing ? 'Transcribing…' : t('chat.placeholder')}
              aria-label="Message"
              className="flex-1 bg-slate-800/50 border border-slate-700 rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-cyan-400"
              disabled={busy || recorder.isRecording}
            />
            <NeonButton type="submit" disabled={busy || recorder.isRecording || !inputText.trim()}>
              <Send size={18} />
            </NeonButton>
          </form>
          {voice.supported ? (
            <NeonButton onClick={() => void voice.start()} disabled={busy} className="w-full">
              <Mic className="inline mr-2" size={18} />
              Start voice conversation
            </NeonButton>
          ) : (
            <>
              <NeonButton
                onClick={recorder.isRecording ? recorder.stopRecording : () => recorder.startRecording(15000)}
                active={recorder.isRecording}
                disabled={busy || transcribing || speechToTextAvailable === false}
                className="w-full"
              >
                <Mic className="inline mr-2" size={18} />
                {recorder.isRecording ? 'Stop & send' : 'Speak instead'}
              </NeonButton>
              <p className="text-xs text-gray-500 mt-2">Hands-free conversation needs Chrome, Edge or Safari.</p>
            </>
          )}
          {voice.supported && <p className="text-xs text-gray-500 mt-2">Talk naturally; EMORA replies out loud and keeps listening until you end it.</p>}
          {agent.available && (
            <button onClick={() => void agent.start(`The person's chosen language is ${({ en: 'English', te: 'Telugu', hi: 'Hindi' } as const)[lang]}. Reply in it.`)}
              disabled={busy} className="mt-2 w-full inline-flex items-center justify-center gap-2 rounded-xl border border-cyan-500/60 py-2 text-sm text-cyan-200 hover:bg-cyan-500/10">
              <AudioLines size={16} /> Talk with the natural voice
            </button>
          )}
          {agent.error && <p className="text-xs text-red-300 mt-2">{agent.error}</p>}
        </>
      )}

      <AnimatePresence>
        {historyOpen && (
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -20 }}
            className="absolute inset-0 z-20 bg-slate-950/95 rounded-xl border border-slate-700 p-4 flex flex-col"
            role="dialog"
            aria-label="Chat history"
          >
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-semibold text-white flex items-center gap-2">
                <History size={16} /> Chat history
              </h3>
              <button aria-label="Close history" onClick={() => setHistoryOpen(false)} className="text-gray-400 hover:text-white">
                <X size={18} />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto space-y-2">
              {!history && <p className="text-sm text-gray-400">Loading…</p>}
              {history && history.length === 0 && <p className="text-sm text-gray-400">No conversations yet.</p>}
              {history?.map((c) => (
                <div key={c.id} className={`flex items-center gap-2 p-2 rounded-lg border ${c.id === conversationId ? 'border-cyan-400/60 bg-cyan-400/10' : 'border-slate-800 hover:border-slate-600'}`}>
                  <button
                    className="flex-1 text-left"
                    onClick={() => {
                      void loadConversation(c.id).then(() => setHistoryOpen(false));
                    }}
                  >
                    <div className="text-sm text-white truncate">{c.title}</div>
                    <div className="text-xs text-gray-500">{fmtDate(c.updated_at)}</div>
                  </button>
                  <button aria-label={`Delete conversation ${c.title}`} onClick={() => void deleteConversation(c.id)} className="p-1 text-gray-500 hover:text-red-300">
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
