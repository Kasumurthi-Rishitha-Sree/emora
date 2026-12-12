import { useCallback, useEffect, useRef, useState } from 'react';
import { encodeWav } from './usePcmRecorder';

/**
 * Cuts what you say during a live session into sentence-sized WAV clips for the voice-emotion model,
 * from the SAME speech you say to the companion (no separate recording step).
 *
 * - Raw microphone samples (no browser noise suppression / echo cancellation / auto-gain), as the
 *   voice model was trained on unprocessed studio audio.
 * - A simple energy detector finds speech: a clip starts when the level rises clearly above the
 *   background and ends after ~0.8 s of quiet. Clips shorter than 1.5 s are dropped; long speech is
 *   cut every 10 s.
 * - `allowed()` is checked continuously: a clip that overlaps a moment when it returns false (for
 *   example while EMORA itself is speaking, so its voice is never scored as yours) is thrown away.
 */
const MIN_SECONDS = 1.5;
const MAX_SECONDS = 10;
const END_SILENCE_SECONDS = 0.8;
const PREROLL_BUFFERS = 4;

export const useSpeechSegments = ({ onSegment, allowed }: { onSegment: (wav: Blob, seconds: number) => void; allowed: () => boolean }) => {
  const [active, setActive] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [level, setLevel] = useState(0);
  const [suspended, setSuspended] = useState(false);
  const ctxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const nodeRef = useRef<ScriptProcessorNode | null>(null);
  const srcRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const onSegmentRef = useRef(onSegment);
  const allowedRef = useRef(allowed);
  onSegmentRef.current = onSegment;
  allowedRef.current = allowed;

  const stop = useCallback(() => {
    nodeRef.current?.disconnect();
    srcRef.current?.disconnect();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    const ctx = ctxRef.current;
    nodeRef.current = srcRef.current = streamRef.current = ctxRef.current = null;
    if (ctx && ctx.state !== 'closed') void ctx.close();
    setActive(false);
    setLevel(0);
    setSuspended(false);
  }, []);

  /** Create the audio engine during the click itself. Safari only lets a page start audio inside the
   * user's gesture; by the time the camera and the voice chat have started, that moment has passed. */
  const prime = useCallback(() => {
    if (ctxRef.current) return;
    const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    try {
      const ctx = new Ctx();
      void ctx.resume().catch(() => undefined);
      ctxRef.current = ctx;
    } catch {
      /* start() will try again */
    }
  }, []);

  /** Resume a context the browser paused (called from any later click on the page). */
  const unlock = useCallback(() => {
    const ctx = ctxRef.current;
    if (ctx && ctx.state === 'suspended') {
      void ctx.resume().then(() => setSuspended(ctx.state !== 'running')).catch(() => undefined);
    }
  }, []);

  const start = useCallback(async () => {
    if (streamRef.current) return true;
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = ctxRef.current && ctxRef.current.state !== 'closed' ? ctxRef.current : new Ctx();
      if (ctx.state === 'suspended') {
        try {
          await ctx.resume();
        } catch {
          /* resumed later by unlock() */
        }
      }
      setSuspended(ctx.state !== 'running');
      ctx.onstatechange = () => setSuspended(ctx.state === 'suspended');
      const src = ctx.createMediaStreamSource(stream);
      const node = ctx.createScriptProcessor(2048, 1, 1);
      const rate = ctx.sampleRate;
      const bufSeconds = 2048 / rate;
      const endSilence = Math.ceil(END_SILENCE_SECONDS / bufSeconds);
      let floor = 0.005;
      let inSpeech = false;
      let loudRun = 0;
      let quiet = 0;
      let tainted = false;
      let clip: Float32Array[] = [];
      const preroll: Float32Array[] = [];
      let meterTick = 0;

      const flush = () => {
        const seconds = clip.reduce((n, c) => n + c.length, 0) / rate;
        if (!tainted && seconds >= MIN_SECONDS) onSegmentRef.current(encodeWav(clip, rate), seconds);
        clip = [];
        tainted = false;
      };

      node.onaudioprocess = (e) => {
        const data = new Float32Array(e.inputBuffer.getChannelData(0));
        let sum = 0;
        for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
        const rms = Math.sqrt(sum / data.length);
        if (++meterTick % 4 === 0) setLevel(Math.min(1, rms * 8));
        const threshold = Math.max(0.012, floor * 3);
        const ok = allowedRef.current();
        if (!inSpeech) {
          preroll.push(data);
          if (preroll.length > PREROLL_BUFFERS) preroll.shift();
          if (rms > threshold) loudRun += 1;
          else {
            loudRun = 0;
            floor = floor * 0.97 + rms * 0.03; // follow the background level
          }
          if (loudRun >= 2 && ok) {
            inSpeech = true;
            quiet = 0;
            tainted = false;
            clip = [...preroll];
            preroll.length = 0;
          }
          return;
        }
        clip.push(data);
        if (!ok) tainted = true;
        quiet = rms > threshold * 0.7 ? 0 : quiet + 1;
        const seconds = (clip.length * data.length) / rate;
        if (quiet >= endSilence || seconds >= MAX_SECONDS) {
          inSpeech = quiet < endSilence; // still talking after a 10 s cut: continue with a new clip
          flush();
          loudRun = 0;
        }
      };
      src.connect(node);
      node.connect(ctx.destination); // needed for onaudioprocess; output is silent
      ctxRef.current = ctx;
      streamRef.current = stream;
      nodeRef.current = node;
      srcRef.current = src;
      setActive(true);
      return true;
    } catch (err) {
      stop();
      setError(err instanceof Error ? err.message : 'Microphone not available');
      return false;
    }
  }, [stop]);

  useEffect(() => stop, [stop]);

  return { active, error, level, suspended, prime, unlock, start, stop };
};
