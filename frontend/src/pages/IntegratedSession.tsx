import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Camera, CameraOff, CheckCircle2, Mic, Send, Volume2, VolumeX, Plus } from 'lucide-react';
import { assessmentsApi, chatApi, speechApi } from '../api';
import { ApiError, errorMessage } from '../api/client';
import type { AssessmentSession, ModalityPrediction, ModelStatus, Safety } from '../api/types';
import { useAudioRecorder } from '../hooks/useAudioRecorder';
import { useTextToSpeech } from '../hooks/useTextToSpeech';
import { useCameraFrames } from '../hooks/useCameraFrames';
import { useTheme } from '../context/ThemeContext';
import { useAuth } from '../context/AuthContext';
import { NeonButton } from '../components/NeonButton';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { EmotionRing } from '../components/EmotionRing';
import { CrisisResources, Meter, Notice, Pill, SourceBadge, Unavailable } from '../components/ui';
import { convertWebmToWav } from '../utils/audioConverter';
import { accentHex, borderRgba, emotionColor, glow } from '../utils/theme';

interface Message {
  role: 'user' | 'assistant';
  text: string;
  failed?: boolean;
}

const CONV_KEY = 'emora_conversation_id';

const ACTION_LINKS: Record<string, { label: string; to: string }> = {
  breathing: { label: 'Try box breathing', to: '/wellness?activity=box_breathing' },
  short_break: { label: 'Take a short break', to: '/wellness?activity=short_break' },
  contact_trusted_person: { label: 'Your trusted contacts', to: '/contacts' },
  journal: { label: 'Write it in your journal', to: '/journal' },
  crisis_resources: { label: 'Find professional support', to: '/consultation' },
  sos: { label: 'Open SOS', to: '/sos' },
};

const toWavFile = async (blob: Blob) => {
  let wav: Blob = blob;
  if (blob.type.includes('webm') || blob.type.includes('ogg')) wav = await convertWebmToWav(blob);
  if (!wav.size) throw new Error('No audio was recorded.');
  return new File([wav], 'recording.wav', { type: 'audio/wav' });
};

export const IntegratedSession = () => {
  const { colors } = useTheme();
  const { user } = useAuth();
  const cardStyle = { borderColor: borderRgba(colors), boxShadow: `0 0 20px ${glow(colors, '0.2')}` };
  const hover = { boxShadow: `0 0 30px ${glow(colors, '0.3')}` };

  // ---------------- companion chat ----------------
  const [messages, setMessages] = useState<Message[]>([{ role: 'assistant', text: "How are you feeling today? What's on your mind?" }]);
  const [conversationId, setConversationId] = useState<string | null>(() => sessionStorage.getItem(CONV_KEY));
  const [inputText, setInputText] = useState('');
  const [mode, setMode] = useState<'support' | 'listen'>('support');
  const [useContext, setUseContext] = useState(true);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [safety, setSafety] = useState<Safety | null>(null);
  const [actions, setActions] = useState<string[]>([]);
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const chatRecorder = useAudioRecorder();
  const { speak, stop: stopSpeech } = useTextToSpeech();
  const lastChatBlobRef = useRef<Blob | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!conversationId) return;
    chatApi
      .conversation(conversationId)
      .then((c) => c.messages.length && setMessages(c.messages.map((m) => ({ role: m.role, text: m.content }))))
      .catch(() => {
        sessionStorage.removeItem(CONV_KEY);
        setConversationId(null);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, chatLoading]);

  useEffect(() => () => stopSpeech(), [stopSpeech]);

  const send = async (text: string) => {
    if (!text.trim() || chatLoading) return;
    setMessages((p) => [...p, { role: 'user', text }]);
    setInputText('');
    setChatLoading(true);
    setChatError(null);
    try {
      const r = await chatApi.send({ message: text, conversation_id: conversationId, mode, use_context: useContext });
      setConversationId(r.conversation_id);
      sessionStorage.setItem(CONV_KEY, r.conversation_id);
      setMessages((p) => [...p, { role: 'assistant', text: r.assistant_message.content }]);
      setSafety(r.safety);
      setActions(r.suggested_actions);
      if (voiceEnabled) speak(r.assistant_message.content);
    } catch (err) {
      setChatError(`${errorMessage(err)} Your message was saved; you can try again.`);
      setMessages((p) => p.map((m, i) => (i === p.length - 1 ? { ...m, failed: true } : m)));
      if (err instanceof ApiError) {
        const d = err.details as { conversation_id?: string; safety?: Safety } | undefined;
        if (d?.conversation_id) {
          setConversationId(d.conversation_id);
          sessionStorage.setItem(CONV_KEY, d.conversation_id);
        }
        if (d?.safety) setSafety(d.safety);
      }
    } finally {
      setChatLoading(false);
    }
  };

  const retryLast = () => {
    const last = [...messages].reverse().find((m) => m.role === 'user' && m.failed);
    if (!last) return;
    setMessages((p) => p.filter((m) => m !== last));
    void send(last.text);
  };

  // voice input for chat: transcribe, then let the user review before sending
  useEffect(() => {
    const b = chatRecorder.audioBlob;
    if (!b || chatRecorder.isRecording || b === lastChatBlobRef.current) return;
    lastChatBlobRef.current = b;
    (async () => {
      setTranscribing(true);
      setChatError(null);
      try {
        const r = await speechApi.transcribe(await toWavFile(b));
        if (r.status === 'ok' && r.text) setInputText((t) => (t ? `${t} ${r.text}` : r.text || ''));
        else setChatError(r.message || 'No speech detected.');
      } catch (err) {
        setChatError(errorMessage(err));
      } finally {
        setTranscribing(false);
        chatRecorder.reset();
      }
    })();
  }, [chatRecorder.audioBlob, chatRecorder.isRecording, chatRecorder]);

  const newConversation = () => {
    sessionStorage.removeItem(CONV_KEY);
    setConversationId(null);
    setMessages([{ role: 'assistant', text: "Let's start fresh. What's on your mind?" }]);
    setSafety(null);
    setActions([]);
  };

  // ---------------- assessment session ----------------
  const [session, setSession] = useState<AssessmentSession | null>(null);
  const [models, setModels] = useState<{ face: ModelStatus; voice: ModelStatus; speech: ModelStatus } | null>(null);
  const [assessError, setAssessError] = useState<string | null>(null);
  const [lastFace, setLastFace] = useState<ModalityPrediction | null>(null);
  const [faceUnavailable, setFaceUnavailable] = useState<string | null>(null);
  const [frames, setFrames] = useState({ sent: 0, usable: 0 });
  const [audioResult, setAudioResult] = useState<{ voice: ModalityPrediction; speech: ModalityPrediction } | null>(null);
  const [audioLoading, setAudioLoading] = useState(false);
  const [completing, setCompleting] = useState(false);
  const [result, setResult] = useState<AssessmentSession | null>(null);
  const sessionRef = useRef<AssessmentSession | null>(null);
  const emotionRecorder = useAudioRecorder();
  const lastEmotionBlobRef = useRef<Blob | null>(null);

  useEffect(() => {
    assessmentsApi.models().then(setModels).catch(() => undefined);
  }, []);

  const onFrame = useCallback(async (blob: Blob) => {
    const s = sessionRef.current;
    if (!s) return;
    try {
      const r = await assessmentsApi.frame(s.id, blob);
      if (r.status === 'unavailable') {
        setFaceUnavailable(('message' in r && r.message) || 'Facial-expression model not available.');
        return;
      }
      const p = r as ModalityPrediction;
      setLastFace(p);
      setFrames((f) => ({ sent: f.sent + 1, usable: f.usable + (p.status === 'ok' ? 1 : 0) }));
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) return; // frame throttle; next frame will go through
      setAssessError(errorMessage(err));
    }
  }, []);

  const camera = useCameraFrames(onFrame);

  const ensureSession = async () => {
    if (sessionRef.current && sessionRef.current.status === 'active') return sessionRef.current;
    const s = await assessmentsApi.start();
    sessionRef.current = s;
    setSession(s);
    if (s.models) setModels(s.models);
    setResult(null);
    setLastFace(null);
    setFrames({ sent: 0, usable: 0 });
    setAudioResult(null);
    setFaceUnavailable(null);
    return s;
  };

  const startFace = async () => {
    setAssessError(null);
    try {
      await ensureSession();
      await camera.start();
    } catch (err) {
      setAssessError(errorMessage(err));
    }
  };

  useEffect(() => {
    const b = emotionRecorder.audioBlob;
    if (!b || emotionRecorder.isRecording || b === lastEmotionBlobRef.current) return;
    lastEmotionBlobRef.current = b;
    (async () => {
      setAudioLoading(true);
      setAssessError(null);
      try {
        const s = await ensureSession();
        const r = await assessmentsApi.audio(s.id, await toWavFile(b));
        setAudioResult(r);
        if (r.safety) setSafety(r.safety);
      } catch (err) {
        setAssessError(errorMessage(err));
      } finally {
        setAudioLoading(false);
        emotionRecorder.reset();
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [emotionRecorder.audioBlob, emotionRecorder.isRecording]);

  const finish = async () => {
    const s = sessionRef.current;
    if (!s) return;
    camera.stop();
    setCompleting(true);
    try {
      const done = await assessmentsApi.complete(s.id);
      setResult(done);
      sessionRef.current = null;
      setSession(null);
    } catch (err) {
      setAssessError(errorMessage(err));
    } finally {
      setCompleting(false);
    }
  };

  const faceProbs = lastFace?.status === 'ok' ? lastFace.probabilities : null;
  const dominant = faceProbs ? Object.entries(faceProbs).reduce((a, b) => (a[1] > b[1] ? a : b))[0] : null;
  const faceModel = models?.face;

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-black p-4">
      <div className="container mx-auto max-w-7xl">
        {safety && (
          <div className="mb-6">
            <CrisisResources resources={safety.resources} message={safety.message} />
            <Link to="/sos" className="inline-block mt-2 text-sm text-red-300 underline">Open SOS to alert your trusted contacts</Link>
          </div>
        )}
        <div className="grid lg:grid-cols-3 gap-6">
          {/* ---------- companion ---------- */}
          <motion.div initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 transition-all duration-300" style={cardStyle} whileHover={hover}>
            <div className="flex items-center justify-between mb-3">
              <h2 className={`text-2xl font-bold text-${colors.primaryText}`} style={{ color: accentHex(colors) }}>Talk to EMORA</h2>
              <div className="flex gap-1">
                <button onClick={newConversation} title="New conversation" className="p-2 rounded-lg border border-slate-700 text-gray-400 hover:text-white">
                  <Plus size={18} />
                </button>
                <button
                  onClick={() => {
                    if (voiceEnabled) stopSpeech();
                    setVoiceEnabled(!voiceEnabled);
                  }}
                  className="p-2 rounded-lg border border-slate-700 text-gray-400 hover:text-white"
                  title={voiceEnabled ? 'Stop reading replies aloud' : 'Read replies aloud'}
                >
                  {voiceEnabled ? <Volume2 size={18} /> : <VolumeX size={18} />}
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

            <div ref={scrollRef} className="h-96 overflow-y-auto mb-4 space-y-3">
              {messages.map((msg, idx) => (
                <motion.div
                  key={idx}
                  initial={{ opacity: 0, x: msg.role === 'user' ? 20 : -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  className={`p-3 rounded-lg ${msg.role === 'user' ? `bg-${colors.primary}/20 border ml-auto max-w-[80%]` : 'bg-slate-800/50 border border-slate-700 max-w-[90%]'}`}
                  style={msg.role === 'user' ? { borderColor: colors.primaryGlow } : {}}
                >
                  <div className="text-xs text-gray-400 mb-1">
                    {msg.role === 'user' ? 'You' : 'EMORA'}
                    {msg.failed && <span className="text-red-300"> · not answered</span>}
                  </div>
                  <div className="text-sm whitespace-pre-wrap">{msg.text}</div>
                </motion.div>
              ))}
              {chatLoading && <LoadingSpinner />}
            </div>

            {chatError && <ErrorDisplay message={chatError} onRetry={messages.some((m) => m.failed) ? retryLast : () => setChatError(null)} />}
            {chatRecorder.error && <ErrorDisplay message={chatRecorder.error} onRetry={() => chatRecorder.reset()} />}
            {actions.length > 0 && (
              <div className="flex flex-wrap gap-2 mb-3">
                {actions.filter((a) => ACTION_LINKS[a]).map((a) => (
                  <Link key={a} to={ACTION_LINKS[a].to} className="text-xs px-3 py-1 rounded-full border border-slate-600 text-gray-300 hover:border-cyan-400">
                    {ACTION_LINKS[a].label}
                  </Link>
                ))}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                void send(inputText.trim());
              }}
              className="flex gap-2 mb-2"
            >
              <input
                type="text"
                value={inputText}
                maxLength={4000}
                onChange={(e) => setInputText(e.target.value)}
                placeholder={transcribing ? 'Transcribing…' : 'Type your message...'}
                aria-label="Message"
                className={`flex-1 bg-slate-800/50 border border-slate-700 rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-${colors.primary}`}
                disabled={chatLoading || chatRecorder.isRecording}
              />
              <NeonButton type="submit" disabled={chatLoading || chatRecorder.isRecording || !inputText.trim()}>
                <Send size={18} />
              </NeonButton>
            </form>
            <NeonButton
              onClick={chatRecorder.isRecording ? chatRecorder.stopRecording : () => chatRecorder.startRecording(15000)}
              active={chatRecorder.isRecording}
              disabled={chatLoading || transcribing || models?.speech.available === false}
              className="w-full"
            >
              <Mic className="inline mr-2" size={18} />
              {chatRecorder.isRecording ? 'Stop & transcribe' : 'Speak instead'}
            </NeonButton>
            {models?.speech.available === false && <p className="text-xs text-gray-500 mt-2">Voice input unavailable: {models.speech.message}</p>}
          </motion.div>

          {/* ---------- face ---------- */}
          <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 transition-all duration-300" style={cardStyle} whileHover={hover}>
            <h2 className="text-2xl font-bold mb-4" style={{ color: accentHex(colors) }}>Live Face Analysis</h2>
            {faceModel && !faceModel.available ? (
              <Unavailable title="Facial-expression model not available" message={faceModel.message} />
            ) : (
              <NeonButton onClick={camera.state === 'on' ? camera.stop : startFace} disabled={camera.state === 'starting'} active={camera.state === 'on'} className="w-full mb-4">
                {camera.state === 'on' ? (
                  <>
                    <CameraOff className="inline mr-2" size={18} /> Pause camera
                  </>
                ) : (
                  <>
                    <Camera className="inline mr-2" size={18} /> {session ? 'Resume camera' : 'Start face analysis'}
                  </>
                )}
              </NeonButton>
            )}
            {camera.error && <Notice tone="warn">{camera.error}</Notice>}
            {faceUnavailable && <Notice tone="warn">{faceUnavailable}</Notice>}
            <video ref={camera.videoRef} muted playsInline className={`w-full rounded-lg border border-slate-700 mb-3 -scale-x-100 ${camera.state === 'on' ? '' : 'hidden'}`} />
            {camera.state === 'on' && (
              <div className="text-xs text-gray-400 mb-2">
                Frames analysed: {frames.sent} · usable: {frames.usable}
                {lastFace && lastFace.status !== 'ok' && <span className="text-amber-300"> · {lastFace.message}</span>}
              </div>
            )}
            {faceProbs && (
              <>
                <EmotionRing emotions={faceProbs} />
                {dominant && (
                  <div className="mb-2 p-4 bg-slate-800/50 rounded-lg border text-center" style={{ borderColor: borderRgba(colors) }}>
                    <div className="text-sm text-gray-400 mb-1">Most visible expression</div>
                    <div className="text-2xl font-bold capitalize" style={{ color: emotionColor(dominant) }}>
                      {dominant}
                    </div>
                    <div className="text-sm text-gray-400 mt-1">{Math.round((faceProbs[dominant] || 0) * 100)}%</div>
                  </div>
                )}
                <p className="text-xs text-gray-500 text-center">Facial expressions are not always how you feel inside.</p>
              </>
            )}
            {camera.state !== 'on' && !faceProbs && !(faceModel && !faceModel.available) && (
              <div className="text-center text-gray-500 py-12">
                <Camera size={48} className="mx-auto mb-4 opacity-50" />
                <p className="text-sm">Your camera stays in your browser; only single frames are analysed and are not stored as images.</p>
              </div>
            )}
          </motion.div>

          {/* ---------- voice ---------- */}
          <motion.div initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 transition-all duration-300" style={cardStyle} whileHover={hover}>
            <h2 className="text-2xl font-bold mb-4" style={{ color: accentHex(colors) }}>Voice Sample</h2>
            {models && !models.voice.available && (
              <div className="mb-4">
                <Unavailable title="Voice emotion model not available" message="Recordings are still transcribed (if speech-to-text is available), but no voice emotion is predicted." />
              </div>
            )}
            <NeonButton
              onClick={emotionRecorder.isRecording ? emotionRecorder.stopRecording : () => emotionRecorder.startRecording(10000)}
              active={emotionRecorder.isRecording}
              disabled={audioLoading}
              className="w-full mb-4"
            >
              <Mic className="inline mr-2" size={18} />
              {emotionRecorder.isRecording ? 'Stop recording' : 'Record a voice sample (10 s)'}
            </NeonButton>
            {audioLoading && <LoadingSpinner />}
            {emotionRecorder.error && <ErrorDisplay message={emotionRecorder.error} onRetry={() => emotionRecorder.reset()} />}
            {audioResult && (
              <div className="space-y-3 text-sm">
                <div>
                  <div className="text-gray-400 mb-1">Voice emotion</div>
                  {audioResult.voice.status === 'ok' && audioResult.voice.probabilities ? (
                    Object.entries(audioResult.voice.probabilities).map(([k, v]) => <Meter key={k} label={k} value={v} color={emotionColor(k)} />)
                  ) : (
                    <Pill tone="muted">{audioResult.voice.message || audioResult.voice.status}</Pill>
                  )}
                </div>
                <div>
                  <div className="text-gray-400 mb-1">What you said</div>
                  {audioResult.speech.status === 'ok' ? (
                    <p className="text-gray-200 italic">“{audioResult.speech.transcript}”</p>
                  ) : (
                    <Pill tone={audioResult.speech.status === 'error' ? 'bad' : 'muted'}>{audioResult.speech.message || audioResult.speech.status}</Pill>
                  )}
                </div>
              </div>
            )}
            {!audioResult && !audioLoading && (
              <div className="text-center text-gray-500 py-8">
                <Mic size={48} className="mx-auto mb-4 opacity-50" />
                <p className="text-sm">Record a short sample to add speech to this assessment.</p>
              </div>
            )}
          </motion.div>
        </div>

        {/* ---------- consolidated result ---------- */}
        <div className="mt-6 bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6" style={cardStyle}>
          <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
            <h2 className="text-xl font-bold" style={{ color: accentHex(colors) }}>Assessment</h2>
            <div className="flex items-center gap-2">
              {session && <Pill tone="info">in progress · {frames.usable} usable frames{audioResult ? ' · voice sample added' : ''}</Pill>}
              <NeonButton onClick={finish} disabled={!session || completing}>
                <CheckCircle2 className="inline mr-2" size={18} />
                {completing ? 'Saving…' : 'Finish & save'}
              </NeonButton>
            </div>
          </div>
          {assessError && <ErrorDisplay message={assessError} onRetry={() => setAssessError(null)} />}
          {!session && !result && <p className="text-sm text-gray-400">Start the camera and/or record a voice sample, then finish to save a combined result. Any modality you skip is simply marked as missing.</p>}
          {result?.consolidated && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2 items-center">
                <SourceBadge kind="rules" />
                {result.consolidated.available_modalities.map((m) => (
                  <Pill key={m} tone="ok">{m}: available</Pill>
                ))}
                {result.consolidated.missing_modalities.map((m) => (
                  <Pill key={m} tone="muted">{m}: missing</Pill>
                ))}
                <Pill tone={result.consolidated.fusion.overall_reliability === 'high' ? 'ok' : result.consolidated.fusion.overall_reliability === 'medium' ? 'info' : 'warn'}>
                  reliability: {result.consolidated.fusion.overall_reliability}
                </Pill>
              </div>
              <p className="text-gray-200">{result.consolidated.summary}</p>
              {result.consolidated.fusion.probabilities && (
                <div className="grid sm:grid-cols-5 gap-3">
                  {Object.entries(result.consolidated.fusion.probabilities).map(([k, v]) => (
                    <Meter key={k} label={k} value={v} color={emotionColor(k)} />
                  ))}
                </div>
              )}
              <p className="text-xs text-gray-500">{result.consolidated.disclaimer}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
