import { useCallback, useEffect, useRef, useState } from 'react';

export type CameraState = 'off' | 'starting' | 'on' | 'denied' | 'no_camera' | 'unsupported' | 'error';

/** Opens the user's own camera in the browser and hands JPEG frames to `onFrame` at a fixed interval.
 * Nothing is recorded; each frame is sent once for expression analysis. */
export const useCameraFrames = (onFrame: (blob: Blob) => Promise<void> | void, intervalMs = 1500) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const busyRef = useRef(false);
  const onFrameRef = useRef(onFrame);
  const [state, setState] = useState<CameraState>('off');
  const [error, setError] = useState<string | null>(null);

  onFrameRef.current = onFrame;

  const stop = useCallback(() => {
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setState((s) => (s === 'on' || s === 'starting' ? 'off' : s));
  }, []);

  const capture = useCallback(() => {
    const v = videoRef.current;
    if (!v || busyRef.current || v.readyState < 2 || !v.videoWidth) return;
    const w = 480;
    const h = Math.round((v.videoHeight / v.videoWidth) * w);
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(v, 0, 0, w, h);
    canvas.toBlob(
      async (blob) => {
        if (!blob) return;
        busyRef.current = true; // never queue frames faster than the server answers
        try {
          await onFrameRef.current(blob);
        } finally {
          busyRef.current = false;
        }
      },
      'image/jpeg',
      0.8,
    );
  }, []);

  const start = useCallback(async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setState('unsupported');
      setError('This browser cannot access a camera.');
      return false;
    }
    setState('starting');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' }, audio: false });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => undefined);
      }
      setState('on');
      timerRef.current = setInterval(capture, intervalMs);
      return true;
    } catch (err) {
      const name = err instanceof DOMException ? err.name : '';
      if (name === 'NotAllowedError' || name === 'SecurityError') {
        setState('denied');
        setError('Camera permission was denied. You can allow it in your browser settings, or continue with voice only.');
      } else if (name === 'NotFoundError' || name === 'OverconstrainedError') {
        setState('no_camera');
        setError('No camera was found on this device.');
      } else {
        setState('error');
        setError('The camera could not be started (it may be in use by another app).');
      }
      return false;
    }
  }, [capture, intervalMs]);

  useEffect(() => stop, [stop]);

  return { videoRef, state, error, start, stop };
};
