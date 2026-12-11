import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Camera, CameraOff, CheckCircle2, Mic } from 'lucide-react';
import { assessmentsApi } from '../api';
import { ApiError, errorMessage } from '../api/client';
import type { AssessmentSession, ModalityPrediction, ModelStatus, Safety } from '../api/types';
import { usePcmRecorder } from '../hooks/usePcmRecorder';
import { useCameraFrames } from '../hooks/useCameraFrames';
import { useTheme } from '../context/ThemeContext';
import { NeonButton } from '../components/NeonButton';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { EmotionRing } from '../components/EmotionRing';
import { CompanionChat } from '../components/CompanionChat';
import { CrisisResources, Meter, Notice, Pill, SourceBadge, Unavailable } from '../components/ui';
import { convertWebmToWav } from '../utils/audioConverter';
import { accentHex, borderRgba, emotionColor, glow } from '../utils/theme';

const toWavFile = async (blob: Blob) => {
  let wav: Blob = blob;
  if (blob.type.includes('webm') || blob.type.includes('ogg')) wav = await convertWebmToWav(blob);
  if (!wav.size) throw new Error('No audio was recorded.');
  return new File([wav], 'recording.wav', { type: 'audio/wav' });
};

export const IntegratedSession = () => {
  const { colors } = useTheme();
  const cardStyle = { borderColor: borderRgba(colors), boxShadow: `0 0 20px ${glow(colors, '0.2')}` };
  const hover = { boxShadow: `0 0 30px ${glow(colors, '0.3')}` };

  const [safety, setSafety] = useState<Safety | null>(null);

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
  const emotionRecorder = usePcmRecorder();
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
            <CompanionChat onSafety={setSafety} speechToTextAvailable={models?.speech.available} />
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
            {models && models.voice.available && (
              <p className="mb-4 text-xs text-gray-400">
                Voice emotion is an estimate (about 58% accurate on unseen speakers in testing, with acted studio speech;
                everyday microphones may do worse). Speak naturally for a few seconds in a quiet room.
              </p>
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
