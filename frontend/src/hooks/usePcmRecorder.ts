import { useCallback, useRef, useState } from 'react';

/**
 * Records UNCOMPRESSED audio and returns a 16-bit PCM WAV blob (same interface as useAudioRecorder).
 *
 * Used for the voice-emotion sample. The voice model was trained on studio WAV files; measured on
 * held-out recordings, browser opus compression changed about 1 in 4 predictions and cost ~6 points
 * of accuracy, so this path avoids MediaRecorder entirely. Browser noise suppression, echo
 * cancellation and auto-gain are switched off for the same reason (they reshape the voice).
 */
export const encodeWav = (chunks: Float32Array[], sampleRate: number): Blob => {
  const length = chunks.reduce((n, c) => n + c.length, 0);
  const buffer = new ArrayBuffer(44 + length * 2);
  const view = new DataView(buffer);
  const write = (offset: number, s: string) => {
    for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i));
  };
  write(0, 'RIFF');
  view.setUint32(4, 36 + length * 2, true);
  write(8, 'WAVE');
  write(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  write(36, 'data');
  view.setUint32(40, length * 2, true);
  let offset = 44;
  for (const chunk of chunks) {
    for (let i = 0; i < chunk.length; i++, offset += 2) {
      const s = Math.max(-1, Math.min(1, chunk[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
  }
  return new Blob([buffer], { type: 'audio/wav' });
};

export const usePcmRecorder = () => {
  const [isRecording, setIsRecording] = useState(false);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const nodeRef = useRef<ScriptProcessorNode | null>(null);
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const chunksRef = useRef<Float32Array[]>([]);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activeRef = useRef(false);

  const cleanup = useCallback(() => {
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = null;
    nodeRef.current?.disconnect();
    sourceRef.current?.disconnect();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    const ctx = ctxRef.current;
    nodeRef.current = null;
    sourceRef.current = null;
    streamRef.current = null;
    ctxRef.current = null;
    if (ctx && ctx.state !== 'closed') void ctx.close();
  }, []);

  const stopRecording = useCallback(() => {
    if (!activeRef.current) return;
    activeRef.current = false;
    const rate = ctxRef.current?.sampleRate ?? 48000;
    const chunks = chunksRef.current;
    chunksRef.current = [];
    cleanup();
    setIsRecording(false);
    if (!chunks.length) {
      setError('No audio data recorded');
      return;
    }
    setAudioBlob(encodeWav(chunks, rate));
  }, [cleanup]);

  const startRecording = useCallback(
    async (duration: number = 10000) => {
      try {
        setError(null);
        setAudioBlob(null);
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        });
        streamRef.current = stream;
        const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        const ctx = new Ctx();
        ctxRef.current = ctx;
        if (ctx.state === 'suspended') await ctx.resume();
        const source = ctx.createMediaStreamSource(stream);
        const node = ctx.createScriptProcessor(4096, 1, 1);
        node.onaudioprocess = (e) => {
          if (activeRef.current) chunksRef.current.push(new Float32Array(e.inputBuffer.getChannelData(0)));
        };
        source.connect(node);
        node.connect(ctx.destination); // required for onaudioprocess to fire; output stays silent
        sourceRef.current = source;
        nodeRef.current = node;
        chunksRef.current = [];
        activeRef.current = true;
        setIsRecording(true);
        timerRef.current = setTimeout(stopRecording, duration);
      } catch (err) {
        activeRef.current = false;
        cleanup();
        setIsRecording(false);
        setError(err instanceof Error ? err.message : 'Failed to access microphone');
      }
    },
    [cleanup, stopRecording],
  );

  const reset = useCallback(() => {
    setAudioBlob(null);
    setError(null);
  }, []);

  return { isRecording, audioBlob, error, startRecording, stopRecording, reset };
};
