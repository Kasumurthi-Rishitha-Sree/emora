import { useRef, useCallback } from 'react';

export const useTextToSpeech = (lang = 'en-IN') => {
  const synthRef = useRef<SpeechSynthesis | null>(null);
  const isSpeakingRef = useRef(false);

  const speak = useCallback((text: string, onEnd?: () => void) => {
    if (!text || text.trim().length === 0) return;

    if ('speechSynthesis' in window) {
      if (synthRef.current) {
        window.speechSynthesis.cancel();
      }

      synthRef.current = window.speechSynthesis;
      const utterance = new SpeechSynthesisUtterance(text);
      
      utterance.rate = 1.0;
      utterance.pitch = 1.0;
      utterance.volume = 0.9;
      utterance.lang = lang;

      utterance.onstart = () => {
        isSpeakingRef.current = true;
      };

      utterance.onend = () => {
        isSpeakingRef.current = false;
        if (onEnd) onEnd();
      };

      utterance.onerror = (event) => {
        console.error('Speech synthesis error:', event);
        isSpeakingRef.current = false;
        if (onEnd) onEnd();
      };

      try {
        window.speechSynthesis.speak(utterance);
      } catch (err) {
        console.error('Failed to speak:', err);
        isSpeakingRef.current = false;
        if (onEnd) onEnd();
      }
    } else {
      console.warn('Speech synthesis not supported in this browser');
    }
  }, [lang]);

  const stop = useCallback(() => {
    if (synthRef.current) {
      window.speechSynthesis.cancel();
      isSpeakingRef.current = false;
    }
  }, []);

  const isSpeaking = () => isSpeakingRef.current;

  return {
    speak,
    stop,
    isSpeaking,
  };
};

