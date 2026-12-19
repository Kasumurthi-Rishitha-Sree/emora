import { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Camera, CameraOff, CheckCircle2, Mic, Pause, Play, Square, Trash2, TrendingDown, TrendingUp, Minus } from 'lucide-react';
import { assessmentsApi } from '../api';
import { ApiError, errorMessage } from '../api/client';
import type { AssessmentSession, ModalityPrediction, ModelStatus, Safety, Strain, WellbeingAlert } from '../api/types';
import { useCameraFrames } from '../hooks/useCameraFrames';
import { useSpeechSegments } from '../hooks/useSpeechSegments';
import type { VoiceState } from '../hooks/useVoiceConversation';
import { useTheme } from '../context/ThemeContext';
import { useLang } from '../context/LanguageContext';
import { NeonButton } from '../components/NeonButton';
import { LOCAL_FACE_VERSION, analyseLocally, loadLocalFace } from '../services/localFace';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { EmotionRing } from '../components/EmotionRing';
import { CompanionChat, type CompanionControl } from '../components/CompanionChat';
import { CrisisPanel } from '../components/CrisisPanel';
import { BreathingPopup } from '../components/BreathingPopup';
import { Meter, Notice, Pill, SourceBadge, Unavailable } from '../components/ui';
import { accentHex, borderRgba, emotionColor, glow } from '../utils/theme';

type Phase = 'idle' | 'starting' | 'running' | 'paused' | 'ending' | 'saving';
type Models = { face: ModelStatus; voice: ModelStatus; speech: ModelStatus; face_lab?: boolean; face_in_browser?: boolean };

const STRAIN_POLL_MS = 8000;
const BREATHING_COOLDOWN_MS = 10 * 60 * 1000;
const LEVEL_COLOR: Record<string, string> = { low: '#34d399', moderate: '#fbbf24', high: '#f87171' };

const fmtTime = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
const top = (p: Record<string, number>) => Object.entries(p).reduce((a, b) => (a[1] > b[1] ? a : b))[0];

const StrainGauge = ({ strain }: { strain: Strain | null }) => {
  if (!strain || strain.status !== 'ok' || strain.score === null) {
    return (
      <div className="text-sm text-gray-400">
        Not enough signal yet. Keep talking{strain?.excluded_modalities?.face ? '' : ' or stay in view of the camera'}; the estimate uses the last 90 seconds.
      </div>
    );
  }
  const color = LEVEL_COLOR[strain.level || 'low'];
  const TrendIcon = strain.trend === 'rising' ? TrendingUp : strain.trend === 'falling' ? TrendingDown : Minus;
  return (
    <div>
      <div className="flex items-end gap-3">
        <div className="text-5xl font-bold" style={{ color }}>{strain.score}</div>
        <div className="pb-1">
          <div className="text-sm font-semibold capitalize" style={{ color }}>{strain.level}</div>
          {strain.trend && (
            <div className="text-xs text-gray-400 flex items-center gap-1">
              <TrendIcon size={12} /> {strain.trend}
            </div>
          )}
        </div>
      </div>
      <div className="h-2 rounded-full bg-slate-800 mt-3 overflow-hidden">
        <motion.div className="h-full" style={{ background: color }} animate={{ width: `${strain.score}%` }} transition={{ duration: 0.6 }} />
      </div>
      <div className="flex flex-wrap gap-1 mt-3">
        {strain.used_modalities.map((m) => (
          <Pill key={m} tone="ok">{m}</Pill>
        ))}
        {Object.keys(strain.excluded_modalities).map((m) => (
          <Pill key={m} tone="muted">{m}: not used</Pill>
        ))}
      </div>
      {strain.comparison && (
        <p className="text-xs text-gray-400 mt-2" data-testid="strain-comparison">{strain.comparison.message}</p>
      )}
      {strain.disagreement && (
        <div className="mt-3 rounded-lg border p-2 text-xs text-gray-200" style={{ borderColor: 'var(--glass-border)' }} data-testid="masking-note">
          <span className="font-semibold">{strain.disagreement.kind === 'masking' ? 'Calm face, heavy words' : strain.disagreement.kind === 'happy_words' ? 'Upset face, happy words' : 'Face and words differ'}</span>
          {' · '}{strain.disagreement.message}
        </div>
      )}
    </div>
  );
};

export const IntegratedSession = () => {
  const { colors } = useTheme();
  const { t } = useLang();
  const cardStyle = { borderColor: borderRgba(colors), boxShadow: `0 0 20px ${glow(colors, '0.2')}` };
  const accent = accentHex(colors);

  const [models, setModels] = useState<Models | null>(null);
  const [phase, setPhaseRaw] = useState<Phase>('idle');
  const phaseRef = useRef<Phase>('idle');
  const setPhase = (p: Phase) => {
    phaseRef.current = p;
    setPhaseRaw(p);
  };
  const [session, setSession] = useState<AssessmentSession | null>(null);
  const sessionRef = useRef<AssessmentSession | null>(null);
  const [cameraWanted, setCameraWanted] = useState(true);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [safety, setSafety] = useState<Safety | null>(null);
  const [autoAlert, setAutoAlert] = useState<WellbeingAlert | null>(null);
  const [lastFace, setLastFace] = useState<ModalityPrediction | null>(null);
  const [faceUnavailable, setFaceUnavailable] = useState<string | null>(null);
  const [frames, setFrames] = useState({ sent: 0, usable: 0 });
  const [voiceStats, setVoiceStats] = useState<{ clips: number; last: ModalityPrediction | null }>({ clips: 0, last: null });
  const [textStats, setTextStats] = useState<{ count: number; last: ModalityPrediction | null }>({ count: 0, last: null });
  const [strain, setStrain] = useState<Strain | null>(null);
  const [breathing, setBreathing] = useState<{ open: boolean; reason?: string }>({ open: false });
  const lastBreathingRef = useRef(0);
  const [result, setResult] = useState<AssessmentSession | null>(null);
  const [voiceState, setVoiceState] = useState<VoiceState>('off');
  const chatCtl = useRef<CompanionControl | null>(null);
  const uploadChain = useRef<Promise<void>>(Promise.resolve());

  useEffect(() => {
    assessmentsApi.models().then(setModels).catch(() => undefined);
  }, []);

  // face analysis on this device when the browser model is installed (video never leaves the device)
  const [localFace, setLocalFace] = useState(false);
  const localFaceRef = useRef(false);
  useEffect(() => {
    if (!models?.face_in_browser) return;
    let alive = true;
    void loadLocalFace().then((ok) => {
      if (!alive) return;
      localFaceRef.current = ok;
      setLocalFace(ok);
    });
    return () => {
      alive = false;
    };
  }, [models?.face_in_browser]);

  // ---------------- face ----------------
  const onFrame = useCallback(async (blob: Blob) => {
    const s = sessionRef.current;
    if (!s || phaseRef.current !== 'running') return;
    try {
      if (localFaceRef.current) {
        const local = await analyseLocally(blob);
        const p = await assessmentsApi.faceResult(s.id, { ...local, model_version: LOCAL_FACE_VERSION });
        setLastFace(p);
        setFrames((f) => ({ sent: f.sent + 1, usable: f.usable + (p.status === 'ok' ? 1 : 0) }));
        return;
      }
      const r = await assessmentsApi.frame(s.id, blob);
      if (r.status === 'unavailable') {
        setFaceUnavailable(('message' in r && r.message) || 'Facial-expression model not available.');
        return;
      }
      const p = r as ModalityPrediction;
      setLastFace(p);
      setFrames((f) => ({ sent: f.sent + 1, usable: f.usable + (p.status === 'ok' ? 1 : 0) }));
    } catch (err) {
      if (err instanceof ApiError && (err.status === 429 || err.status === 409)) return;
      setError(errorMessage(err));
    }
  }, []);
  const camera = useCameraFrames(onFrame, 2000);
  const faceAvailable = models ? models.face.available || localFace : true;

  // ---------------- voice emotion from the same speech ----------------
  const voiceModelOn = !!models?.voice.available;
  const onSegment = useCallback((wav: Blob) => {
    const s = sessionRef.current;
    if (!s || phaseRef.current !== 'running') return;
    uploadChain.current = uploadChain.current.then(async () => {
      try {
        const r = await assessmentsApi.audio(s.id, new File([wav], 'segment.wav', { type: 'audio/wav' }), { transcribe: false });
        setVoiceStats((v) => ({ clips: v.clips + 1, last: r.voice }));
      } catch (err) {
        if (!(err instanceof ApiError && (err.status === 429 || err.status === 409))) setError(errorMessage(err));
      }
    });
  }, []);
  const segments = useSpeechSegments({
    onSegment,
    // only while EMORA is listening (never while it is speaking, so its own voice is not scored)
    allowed: () => {
      if (phaseRef.current !== 'running') return false;
      const vs = chatCtl.current?.voiceState() ?? 'off';
      return vs === 'listening' || (vs === 'off' && !window.speechSynthesis?.speaking);
    },
  });

  // ---------------- speech text emotion ----------------
  const onUserMessage = useCallback((text: string) => {
    const s = sessionRef.current;
    if (!s || phaseRef.current !== 'running') return;
    assessmentsApi
      .text(s.id, text)
      .then((r) => {
        setTextStats((t) => ({ count: t.count + 1, last: r.text }));
        if (r.crisis_alert) setAutoAlert(r.crisis_alert);
      })
      .catch(() => undefined); // the chat itself still works; this only adds a signal
  }, []);

  // ---------------- controls ----------------
  // `withVoice` is passed in so a session started before the model list arrived still records voice.
  const startInputs = async (withVoice = voiceModelOn) => {
    if (withVoice) segments.prime(); // must happen inside the click (Safari)
    if (cameraWanted && faceAvailable) await camera.start();
    await chatCtl.current?.startVoice();
    if (withVoice) await segments.start();
  };
  const stopInputs = () => {
    camera.stop();
    chatCtl.current?.stopVoice();
    segments.stop();
  };

  const startSession = async () => {
    setError(null);
    setResult(null);
    setPhase('starting');
    if (voiceModelOn) segments.prime(); // inside the click: Safari blocks audio started later
    try {
      const s = await assessmentsApi.start();
      sessionRef.current = s;
      setSession(s);
      if (s.models) setModels(s.models);
      setFrames({ sent: 0, usable: 0 });
      setLastFace(null);
      setVoiceStats({ clips: 0, last: null });
      setTextStats({ count: 0, last: null });
      setStrain(null);
      setElapsed(0);
      setPhase('running');
      await startInputs(s.models ? !!s.models.voice.available : voiceModelOn);
    } catch (err) {
      setPhase('idle');
      setError(errorMessage(err));
    }
  };

  const pause = () => {
    stopInputs();
    setPhase('paused');
  };
  const resume = async () => {
    setPhase('running');
    await startInputs();
  };
  const end = () => {
    stopInputs();
    setPhase('ending');
  };

  const toggleCamera = async () => {
    const next = !cameraWanted;
    setCameraWanted(next);
    if (phaseRef.current !== 'running') return;
    if (next && faceAvailable) await camera.start();
    else camera.stop();
  };

  const save = async () => {
    const s = sessionRef.current;
    if (!s) return;
    setPhase('saving');
    try {
      const done = await assessmentsApi.complete(s.id);
      setResult(done);
      sessionRef.current = null;
      setSession(null);
      setPhase('idle');
    } catch (err) {
      setError(errorMessage(err));
      setPhase('ending');
    }
  };
  const discard = async () => {
    const s = sessionRef.current;
    if (!s) return;
    try {
      await assessmentsApi.discard(s.id);
    } catch (err) {
      setError(errorMessage(err));
      return;
    }
    sessionRef.current = null;
    setSession(null);
    setStrain(null);
    setPhase('idle');
  };

  // timer
  useEffect(() => {
    if (phase !== 'running') return;
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [phase]);

  // live strain + breathing pop-up
  useEffect(() => {
    if (phase !== 'running' || !session) return;
    const poll = async () => {
      try {
        const st = await assessmentsApi.strain(session.id);
        setStrain(st);
        const rising = st.trend === 'rising' && st.level !== 'low';
        if (st.status === 'ok' && (st.level === 'high' || rising) && Date.now() - lastBreathingRef.current > BREATHING_COOLDOWN_MS) {
          lastBreathingRef.current = Date.now();
          setBreathing({ open: true, reason: st.level === 'high' ? 'Your strain estimate is high right now.' : 'Your strain estimate is rising.' });
        }
      } catch {
        /* next poll */
      }
    };
    const t = setInterval(poll, STRAIN_POLL_MS);
    void poll();
    return () => clearInterval(t);
  }, [phase, session]);

  const faceProbs = lastFace?.status === 'ok' ? lastFace.probabilities : null;
  const running = phase === 'running';
  const active = phase === 'running' || phase === 'paused' || phase === 'ending' || phase === 'saving';
  const crisis = safety && (safety.crisis || safety.flag === 'immediate_danger');

  return (
    <div className="min-h-screen p-4">
      <BreathingPopup open={breathing.open} reason={breathing.reason} onClose={() => setBreathing({ open: false })} />
      <div className="container mx-auto max-w-7xl">
        {crisis && safety && (
          <div className="mb-6">
            <CrisisPanel safety={safety} autoAlert={autoAlert} />
          </div>
        )}

        {/* ---------- one-click controls ---------- */}
        <div className="mb-6 bg-slate-900/60 backdrop-blur-md border rounded-2xl p-4 flex flex-wrap items-center gap-3" style={cardStyle}>
          <div className="mr-auto">
            <h1 className="text-2xl font-bold" style={{ color: accent }}>{t('session.title')}</h1>
            <p className="text-xs text-gray-400">
              {active
                ? `${phase === 'running' ? 'Recording' : phase === 'paused' ? 'Paused' : 'Ending'} · ${fmtTime(elapsed)}${!cameraWanted ? ' · camera off (public mode)' : ''}`
                : 'One click starts the camera, the microphone and the hands-free chat together.'}
            </p>
          </div>
          {!active && (
            <NeonButton onClick={startSession} disabled={phase === 'starting'} className="px-6">
              <Play className="inline mr-2" size={18} /> {phase === 'starting' ? 'Starting…' : t('session.start')}
            </NeonButton>
          )}
          {active && (
            <>
              {running ? (
                <NeonButton onClick={pause}>
                  <Pause className="inline mr-2" size={18} /> Pause
                </NeonButton>
              ) : phase === 'paused' ? (
                <NeonButton onClick={resume}>
                  <Play className="inline mr-2" size={18} /> Resume
                </NeonButton>
              ) : null}
              <button onClick={end} disabled={phase === 'ending' || phase === 'saving'} className="px-4 py-2 rounded-lg border border-red-500/60 text-red-300 hover:bg-red-500/10 disabled:opacity-50">
                <Square className="inline mr-2" size={16} /> End session
              </button>
            </>
          )}
          <button
            onClick={toggleCamera}
            aria-pressed={!cameraWanted}
            title="Turn the camera off when you are in public; the estimate then uses voice and speech only"
            className={`px-4 py-2 rounded-lg border text-sm ${cameraWanted ? 'border-slate-600 text-gray-300 hover:bg-slate-800' : 'border-amber-400/60 text-amber-200 bg-amber-500/10'}`}
          >
            {cameraWanted ? <Camera className="inline mr-2" size={16} /> : <CameraOff className="inline mr-2" size={16} />}
            {cameraWanted ? 'Camera on' : 'Camera off (public)'}
          </button>
        </div>

        {/* ---------- end: save or discard ---------- */}
        <AnimatePresence>
          {(phase === 'ending' || phase === 'saving') && (
            <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="mb-6 rounded-2xl border border-cyan-400/40 bg-slate-900/80 p-5">
              <h2 className="text-lg font-semibold text-white mb-1">Save this session?</h2>
              <p className="text-sm text-gray-400 mb-4">
                {fmtTime(elapsed)} · {frames.usable} usable camera frames · {voiceStats.clips} voice clips · {textStats.count} things you said.
                Saving keeps the combined result and strain estimate in your history. Discarding deletes everything recorded in this session.
              </p>
              <div className="flex flex-wrap gap-2">
                <NeonButton onClick={save} disabled={phase === 'saving'}>
                  <CheckCircle2 className="inline mr-2" size={18} /> {phase === 'saving' ? 'Saving…' : 'Save'}
                </NeonButton>
                <button onClick={discard} disabled={phase === 'saving'} className="px-4 py-2 rounded-lg border border-slate-600 text-gray-300 hover:bg-slate-800">
                  <Trash2 className="inline mr-2" size={16} /> Discard
                </button>
                <button onClick={resume} disabled={phase === 'saving'} className="px-4 py-2 rounded-lg text-gray-400 hover:text-white">
                  Keep going
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {error && (
          <div className="mb-4">
            <ErrorDisplay message={error} onRetry={() => setError(null)} />
          </div>
        )}

        <div className="grid lg:grid-cols-3 gap-6">
          {/* ---------- companion ---------- */}
          <div className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6" style={cardStyle}>
            <CompanionChat
              onSafety={setSafety}
              speechToTextAvailable={models?.speech.available}
              onUserMessage={onUserMessage}
              onCrisisAlert={setAutoAlert}
              onVoiceState={setVoiceState}
              controlRef={chatCtl}
            />
          </div>

          {/* ---------- face ---------- */}
          <div className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6" style={cardStyle}>
            <h2 className="text-xl font-bold mb-3" style={{ color: accent }}>{t('session.face')}</h2>
            {models && !faceAvailable ? (
              <Unavailable title="Facial-expression model not available" message={models.face.message} />
            ) : !cameraWanted ? (
              <Unavailable title="Camera off (public mode)" message="Your face is not analysed. The strain estimate uses your voice and what you say." />
            ) : null}
            {camera.error && <Notice tone="warn">{camera.error}</Notice>}
            {faceUnavailable && <Notice tone="warn">{faceUnavailable}</Notice>}
            <video ref={camera.videoRef} muted playsInline className={`w-full rounded-lg border border-slate-700 mb-3 -scale-x-100 ${camera.state === 'on' ? '' : 'hidden'}`} />
            {camera.state === 'on' && (
              <div className="text-xs text-gray-400 mb-2">
                Frames analysed{localFace ? ' on this device' : ''}: {frames.sent} · usable: {frames.usable}
                {lastFace && lastFace.status !== 'ok' && <span className="text-amber-300"> · {lastFace.message}</span>}
              </div>
            )}
            {faceProbs && cameraWanted && <EmotionRing emotions={faceProbs} />}
            {camera.state !== 'on' && cameraWanted && faceAvailable && (
              <div className="text-center text-gray-500 py-10">
                <Camera size={44} className="mx-auto mb-3 opacity-50" />
                <p className="text-sm">
                  {models?.face_lab
                    ? 'The camera starts with the session.'
                    : localFace
                      ? 'The camera starts with the session. Your face is analysed on this device; the video never leaves it.'
                      : 'The camera starts with the session. Frames are analysed once and never stored as images.'}
                </p>
              </div>
            )}
            {models?.face_lab && (
              <p className="mt-3 text-xs text-amber-300" data-testid="face-lab-notice">
                Face Lab demo mode is on: small copies of each frame and their measurements are kept on this computer for the
                analysis view (localhost:8000/face-lab). Turn off FACE_LAB in the backend settings to stop this.
              </p>
            )}
          </div>

          {/* ---------- signals ---------- */}
          <div className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 space-y-5" style={cardStyle}>
            <div>
              <div className="flex items-center justify-between mb-2">
                <h2 className="text-xl font-bold" style={{ color: accent }}>{t('session.strain')}</h2>
                <Pill tone="info">estimate</Pill>
              </div>
              {active ? <StrainGauge strain={strain} /> : <p className="text-sm text-gray-400">Shown live once the session starts.</p>}
              <p className="text-[11px] text-gray-500 mt-2">
                From facial, voice and speech emotion signals. Not a medical or psychological measure of stress.
              </p>
            </div>

            <div>
              <div className="flex items-center gap-2 text-gray-300 text-sm font-semibold mb-2">
                <Mic size={16} /> Voice emotion
                {running && voiceModelOn && segments.active && (
                  <span className="inline-block h-2 rounded bg-cyan-400/80 transition-all" style={{ width: `${8 + segments.level * 60}px` }} aria-hidden />
                )}
              </div>
              {models && !models.voice.available ? (
                <Unavailable title="Voice emotion model not available" message="The chat still works; no voice emotion is predicted." />
              ) : voiceStats.last?.status === 'ok' && voiceStats.last.probabilities ? (
                <>
                  {Object.entries(voiceStats.last.probabilities).map(([k, v]) => (
                    <Meter key={k} label={k} value={v} color={emotionColor(k)} />
                  ))}
                  <p className="text-[11px] text-gray-500 mt-1">From your last spoken sentence · {voiceStats.clips} clips so far. About 58% accurate on unseen speakers in testing.</p>
                </>
              ) : voiceStats.last ? (
                <>
                  <Pill tone="muted">{voiceStats.last.message || voiceStats.last.status}</Pill>
                  <p className="text-[11px] text-gray-500 mt-1">{voiceStats.clips} clips sent so far.</p>
                </>
              ) : running && segments.suspended ? (
                <button onClick={segments.unlock} className="text-xs text-amber-300 underline text-left">
                  Your browser paused the microphone for voice emotion. Click here to turn it on.
                </button>
              ) : running && voiceModelOn ? (
                <p className="text-xs text-gray-500">
                  {segments.error
                    ? `Voice emotion could not use the microphone: ${segments.error}`
                    : segments.active
                      ? 'Listening for your voice. Speak in full sentences (over 1.5 s) while EMORA is listening. 0 clips so far.'
                      : 'Starting voice emotion…'}
                </p>
              ) : (
                <p className="text-xs text-gray-500">
                  {segments.error ? segments.error : voiceState === 'off' && active ? 'Start talking to EMORA to add your voice.' : 'Measured from what you say to EMORA (sentences over 1.5 s).'}
                </p>
              )}
            </div>

            <div>
              <div className="text-gray-300 text-sm font-semibold mb-2">What you said</div>
              {textStats.last?.status === 'ok' && textStats.last.probabilities ? (
                <div className="text-xs text-gray-400">
                  Last sentence leaned <span className="font-semibold capitalize" style={{ color: emotionColor(top(textStats.last.probabilities)) }}>{top(textStats.last.probabilities)}</span> · {textStats.count} rated
                </div>
              ) : textStats.last ? (
                <Pill tone="muted">{textStats.last.message || textStats.last.status}</Pill>
              ) : (
                <p className="text-xs text-gray-500">Each thing you say or type during the session is rated for emotional tone.</p>
              )}
            </div>
          </div>
        </div>

        {/* ---------- saved result ---------- */}
        {result?.consolidated && (
          <div className="mt-6 bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 space-y-4" style={cardStyle}>
            <div className="flex flex-wrap gap-2 items-center">
              <h2 className="text-xl font-bold mr-2" style={{ color: accent }}>Session saved</h2>
              <SourceBadge kind="rules" />
              {result.consolidated.available_modalities.map((m) => (
                <Pill key={m} tone="ok">{m}: available</Pill>
              ))}
              {result.consolidated.missing_modalities.map((m) => (
                <Pill key={m} tone="muted">{m}: missing</Pill>
              ))}
            </div>
            {result.consolidated.strain?.status === 'ok' && (
              <div className="text-sm text-gray-200">
                Session strain estimate:{' '}
                <span className="font-bold" style={{ color: LEVEL_COLOR[result.consolidated.strain.level || 'low'] }}>
                  {result.consolidated.strain.score} ({result.consolidated.strain.level})
                </span>
              </div>
            )}
            {result.consolidated.personal?.comparison && (
              <p className="text-sm text-gray-200" data-testid="result-comparison">Compared with your usual: {result.consolidated.personal.comparison.message}</p>
            )}
            {result.consolidated.personal?.disagreement && (
              <p className="text-sm text-gray-200" data-testid="result-masking">{result.consolidated.personal.disagreement.message}</p>
            )}
            {Object.values(result.consolidated.personal?.signals ?? {}).filter((x) => x.message).map((x) => (
              <p key={x.message} className="text-xs text-gray-400">{x.message}</p>
            ))}
            {result.consolidated.personal && !result.consolidated.personal.baseline && (
              <p className="text-xs text-gray-400">After 3 saved sessions, EMORA will compare you with your own usual range.</p>
            )}
            <p className="text-gray-200">{result.consolidated.summary}</p>
            {result.consolidated.fusion.probabilities && (
              <div className="grid sm:grid-cols-5 gap-3">
                {Object.entries(result.consolidated.fusion.probabilities).map(([k, v]) => (
                  <Meter key={k} label={k} value={v} color={emotionColor(k)} />
                ))}
              </div>
            )}
            {result.strain_checkin && (
              <Notice tone="info">
                Your strain has been high across several sessions, so as you asked, we sent a gentle check-in to{' '}
                {result.strain_checkin.recipients.map((r) => r.name).join(', ')}. No scores or details were shared.
              </Notice>
            )}
            <p className="text-xs text-gray-500">{result.consolidated.disclaimer}</p>
          </div>
        )}
      </div>
    </div>
  );
};
