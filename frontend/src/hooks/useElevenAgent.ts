import { useCallback, useEffect, useRef, useState } from 'react';
import type { Conversation } from '@elevenlabs/client';
import { voiceAgentApi } from '../api';
import { errorMessage } from '../api/client';

export type AgentState = 'off' | 'connecting' | 'listening' | 'speaking';

interface Options {
  /** a sentence the person said (final transcript) */
  onUserText: (text: string) => void;
  /** a sentence the agent said */
  onAgentText: (text: string) => void;
}

/**
 * Natural voice through an ElevenLabs agent. The browser asks EMORA for a short-lived signed URL;
 * the API key stays on the server. The SDK is loaded only when a call starts.
 */
export const useElevenAgent = ({ onUserText, onAgentText }: Options) => {
  const [available, setAvailable] = useState(false);
  const [state, setState] = useState<AgentState>('off');
  const [error, setError] = useState<string | null>(null);
  const convRef = useRef<Conversation | null>(null);
  const cbRef = useRef({ onUserText, onAgentText });
  cbRef.current = { onUserText, onAgentText };

  useEffect(() => {
    voiceAgentApi.status().then((s) => setAvailable(s.available)).catch(() => setAvailable(false));
  }, []);

  const stop = useCallback(async () => {
    const c = convRef.current;
    convRef.current = null;
    setState('off');
    if (c) await c.endSession().catch(() => undefined);
  }, []);

  const start = useCallback(async (contextNote?: string) => {
    setError(null);
    setState('connecting');
    try {
      await navigator.mediaDevices.getUserMedia({ audio: true });
      const cfg = await voiceAgentApi.session();
      const { Conversation: Conv } = await import('@elevenlabs/client');
      const conv = await Conv.startSession({
        signedUrl: cfg.signed_url,
        connectionType: 'websocket',
        dynamicVariables: cfg.dynamic_variables,
        ...(cfg.overrides ? { overrides: cfg.overrides as never } : {}),
        onMessage: (m) => {
          const text = (m.message || '').trim();
          if (!text) return;
          if (m.role === 'user' || m.source === 'user') cbRef.current.onUserText(text);
          else cbRef.current.onAgentText(text);
        },
        onModeChange: ({ mode }) => setState(mode === 'speaking' ? 'speaking' : 'listening'),
        onError: (message) => setError(typeof message === 'string' ? message : 'The natural voice had a problem.'),
        onDisconnect: () => {
          convRef.current = null;
          setState('off');
        },
      });
      convRef.current = conv;
      setState('listening');
      if (contextNote) conv.sendContextualUpdate(contextNote);
      return true;
    } catch (e) {
      setState('off');
      setError(`${errorMessage(e)} The built-in voice still works.`);
      return false;
    }
  }, []);

  /** tell the agent something without making it speak (e.g. a safety note) */
  const note = useCallback((text: string) => {
    convRef.current?.sendContextualUpdate(text);
  }, []);

  useEffect(() => () => {
    void convRef.current?.endSession().catch(() => undefined);
  }, []);

  return { available, state, error, start, stop, note };
};
