import { useCallback, useEffect, useRef, useState } from 'react';

/** Hands-free voice conversation.
 *
 *  listening -> (you pause) -> thinking -> speaking -> listening ...
 *
 *  - Speech is recognised live by the browser (Chrome, Edge, Safari). When you stop talking for a
 *    moment, what you said is sent automatically.
 *  - Replies are spoken sentence by sentence as they arrive.
 *  - Start talking while EMORA is speaking and it stops and listens (barge-in).
 *  - Nothing to press until you want to end the conversation.
 */

export type VoiceState = 'off' | 'starting' | 'listening' | 'thinking' | 'speaking';

/* minimal typings for the Web Speech API (not in TypeScript's DOM lib everywhere) */
interface SRAlternative { transcript: string }
interface SRResult { isFinal: boolean; 0: SRAlternative; length: number }
interface SREvent { resultIndex: number; results: { length: number; [i: number]: SRResult } }
interface SRErrorEvent { error: string }
interface SR {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: SREvent) => void) | null;
  onerror: ((e: SRErrorEvent) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}
type SRCtor = new () => SR;

const getRecognitionCtor = (): SRCtor | null => {
  const w = window as unknown as { SpeechRecognition?: SRCtor; webkitSpeechRecognition?: SRCtor };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
};

const pickVoice = (lang: string): SpeechSynthesisVoice | null => {
  const voices = window.speechSynthesis?.getVoices() || [];
  if (!voices.length) return null;
  const base = lang.split('-')[0];
  const preferred = ['Google UK English Female', 'Google US English', 'Samantha', 'Karen', 'Moira', 'Veena', 'Rishi', 'Natural'];
  const sameLang = voices.filter((v) => v.lang?.toLowerCase().startsWith(base));
  for (const name of preferred) {
    const v = sameLang.find((x) => x.name.includes(name));
    if (v) return v;
  }
  return sameLang.find((v) => v.lang === lang) || sameLang[0] || null;
};

interface Options {
  onUtterance: (text: string) => void;
  lang?: string;
  /** pause (ms) after you stop speaking before the message is sent */
  silenceMs?: number;
  /** stop EMORA when you start talking over it */
  bargeIn?: boolean;
}

export const useVoiceConversation = ({ onUtterance, lang, silenceMs = 3000, bargeIn = true }: Options) => {
  const supported = typeof window !== 'undefined' && !!getRecognitionCtor() && 'speechSynthesis' in window;
  const [state, setStateRaw] = useState<VoiceState>('off');
  const [interim, setInterim] = useState('');
  const [error, setError] = useState<string | null>(null);

  const stateRef = useRef<VoiceState>('off');
  const recRef = useRef<SR | null>(null);
  const finalRef = useRef('');
  const silenceTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const queueRef = useRef<string[]>([]);
  const speakingRef = useRef(false);
  const replyDoneRef = useRef(false);
  const streamRef = useRef<MediaStream | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const monitorRef = useRef<number | null>(null);
  const onUtteranceRef = useRef(onUtterance);
  onUtteranceRef.current = onUtterance;
  const language = lang || (typeof navigator !== 'undefined' ? navigator.language : 'en-IN') || 'en-IN';

  const setState = (s: VoiceState) => {
    stateRef.current = s;
    setStateRaw(s);
  };

  const clearSilence = () => {
    if (silenceTimer.current) clearTimeout(silenceTimer.current);
    silenceTimer.current = null;
  };

  const stopRecognition = () => {
    const r = recRef.current;
    recRef.current = null;
    if (r) {
      r.onend = null;
      r.onresult = null;
      r.onerror = null;
      try {
        r.abort();
      } catch {
        /* already stopped */
      }
    }
  };

  const stopMonitor = () => {
    if (monitorRef.current) cancelAnimationFrame(monitorRef.current);
    monitorRef.current = null;
  };

  // ---------------- listening ----------------
  const listen = useCallback(() => {
    if (stateRef.current === 'off') return;
    stopMonitor();
    stopRecognition();
    clearSilence();
    finalRef.current = '';
    setInterim('');
    const Ctor = getRecognitionCtor();
    if (!Ctor) return;
    const rec = new Ctor();
    rec.lang = language;
    rec.continuous = true;
    rec.interimResults = true;
    let interimText = '';

    const commit = () => {
      const text = (finalRef.current + ' ' + interimText).replace(/\s+/g, ' ').trim();
      if (!text || stateRef.current !== 'listening') return;
      stopRecognition();
      setInterim('');
      setState('thinking');
      onUtteranceRef.current(text);
    };

    rec.onresult = (e: SREvent) => {
      let fin = '';
      interimText = '';
      for (let i = 0; i < e.results.length; i++) {
        const r = e.results[i];
        if (r.isFinal) fin += r[0].transcript + ' ';
        else interimText += r[0].transcript;
      }
      finalRef.current = fin;
      setInterim((fin + interimText).trim());
      clearSilence();
      silenceTimer.current = setTimeout(commit, silenceMs);
    };
    rec.onerror = (e: SRErrorEvent) => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        setError('Microphone permission was denied. Allow it in the browser settings to talk to EMORA.');
        stop(); // eslint-disable-line @typescript-eslint/no-use-before-define
      } else if (e.error === 'network') {
        setError('Live speech recognition needs an internet connection.');
      } else if (e.error === 'audio-capture') {
        setError('No microphone was found.');
        stop(); // eslint-disable-line @typescript-eslint/no-use-before-define
      }
      // 'no-speech' / 'aborted' are normal; onend restarts listening
    };
    rec.onend = () => {
      // browsers end recognition after a while; keep listening until the user ends the conversation
      if (stateRef.current === 'listening' && recRef.current === rec) {
        if (finalRef.current.trim()) commit();
        else setTimeout(() => stateRef.current === 'listening' && listen(), 150);
      }
    };
    recRef.current = rec;
    setState('listening');
    try {
      rec.start();
    } catch {
      setTimeout(() => stateRef.current === 'listening' && listen(), 300);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [language, silenceMs]);

  // ---------------- barge-in: you talk while EMORA speaks ----------------
  const startMonitor = useCallback(() => {
    if (!bargeIn || !analyserRef.current) return;
    const analyser = analyserRef.current;
    const data = new Float32Array(analyser.fftSize);
    let loudSince = 0;
    const startedAt = performance.now();
    const tick = () => {
      if (stateRef.current !== 'speaking') return;
      analyser.getFloatTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
      const rms = Math.sqrt(sum / data.length);
      const now = performance.now();
      // ignore the first half second (speaker start-up), then require ~350 ms of clear speech
      if (now - startedAt > 500 && rms > 0.06) {
        if (!loudSince) loudSince = now;
        if (now - loudSince > 350) {
          interrupt(); // eslint-disable-line @typescript-eslint/no-use-before-define
          return;
        }
      } else {
        loudSince = 0;
      }
      monitorRef.current = requestAnimationFrame(tick);
    };
    monitorRef.current = requestAnimationFrame(tick);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bargeIn]);

  // ---------------- speaking ----------------
  const speakNext = useCallback(() => {
    if (stateRef.current === 'off') return;
    const next = queueRef.current.shift();
    if (!next) {
      speakingRef.current = false;
      if (replyDoneRef.current) listen();
      return;
    }
    speakingRef.current = true;
    if (stateRef.current !== 'speaking') {
      setState('speaking');
      startMonitor();
    }
    const u = new SpeechSynthesisUtterance(next);
    const v = pickVoice(language);
    if (v) u.voice = v;
    u.lang = v?.lang || language;
    u.rate = 1.02;
    u.onend = () => speakNext();
    u.onerror = () => speakNext();
    window.speechSynthesis.speak(u);
  }, [language, listen, startMonitor]);

  /** Feed reply text as it streams in; it is spoken sentence by sentence.
   *  `replyId` (from beginReply) makes sure text from an interrupted reply is never spoken. */
  const pendingRef = useRef('');
  const replyIdRef = useRef(0);
  const speakChunk = useCallback(
    (text: string, replyId: number) => {
      if (stateRef.current === 'off' || replyId !== replyIdRef.current) return;
      pendingRef.current += text;
      const m = pendingRef.current.match(/^([\s\S]*?[.!?…])(\s+|$)([\s\S]*)$/);
      if (m && m[1].trim().length >= 12) {
        queueRef.current.push(m[1].trim());
        pendingRef.current = m[3];
        if (!speakingRef.current) speakNext();
      }
    },
    [speakNext],
  );

  /** Call when the reply has fully arrived (or failed, with `say` as a short spoken message). */
  const endOfReply = useCallback(
    (replyId: number, say?: string) => {
      if (stateRef.current === 'off' || replyId !== replyIdRef.current) return;
      const rest = (say ?? pendingRef.current).trim();
      pendingRef.current = '';
      if (rest) queueRef.current.push(rest);
      replyDoneRef.current = true;
      if (!speakingRef.current) {
        if (queueRef.current.length) speakNext();
        else listen();
      }
    },
    [listen, speakNext],
  );

  /** Starts a new reply turn and returns its id; anything still arriving for older turns is ignored. */
  const beginReply = useCallback(() => {
    replyIdRef.current += 1;
    replyDoneRef.current = false;
    pendingRef.current = '';
    queueRef.current = [];
    return replyIdRef.current;
  }, []);

  /** Stop EMORA talking and listen again. */
  const interrupt = useCallback(() => {
    replyIdRef.current += 1; // the rest of the interrupted reply will not be spoken
    stopMonitor();
    queueRef.current = [];
    pendingRef.current = '';
    replyDoneRef.current = true;
    speakingRef.current = false;
    window.speechSynthesis?.cancel();
    if (stateRef.current !== 'off') listen();
  }, [listen]);

  const stop = useCallback(() => {
    setState('off');
    stopRecognition();
    stopMonitor();
    clearSilence();
    queueRef.current = [];
    pendingRef.current = '';
    speakingRef.current = false;
    window.speechSynthesis?.cancel();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    ctxRef.current?.close().catch(() => undefined);
    ctxRef.current = null;
    analyserRef.current = null;
    setInterim('');
  }, []);

  const start = useCallback(async () => {
    setError(null);
    if (!supported) {
      setError('Hands-free voice needs Chrome, Edge or Safari.');
      return false;
    }
    setState('starting');
    try {
      // one microphone permission prompt; this stream (with echo cancellation) is only used to notice barge-in
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      streamRef.current = stream;
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new Ctx();
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      src.connect(analyser);
      ctxRef.current = ctx;
      analyserRef.current = analyser;
    } catch {
      setState('off');
      setError('Microphone permission was denied. Allow it in the browser settings to talk to EMORA.');
      return false;
    }
    window.speechSynthesis.getVoices(); // warm up the voice list
    stateRef.current = 'listening';
    listen();
    return true;
  }, [listen, supported]);

  useEffect(() => stop, [stop]);

  return { supported, state, interim, error, start, stop, interrupt, beginReply, speakChunk, endOfReply };
};
