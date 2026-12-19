import { API_BASE_URL, ApiError, tokenStore } from './client';
import type { ChatMessage, Safety, WellbeingAlert } from './types';

export interface StreamStart {
  conversation_id: string;
  user_message: ChatMessage;
  safety: Safety | null;
  crisis_alert?: WellbeingAlert | null;
  context_used: boolean;
}

export interface StreamDone {
  assistant_message: ChatMessage;
  suggested_actions: string[];
  model: string;
  /** Every AI model was busy: this is a labelled standard reply, not AI output. */
  fallback?: boolean;
  /** The AI reply was cut off; the part that arrived is kept. */
  cut_off?: boolean;
}

export interface StreamHandlers {
  onStart?: (s: StreamStart) => void;
  onDelta?: (text: string) => void;
}

/** POST /api/chat/stream: the reply arrives word by word (newline-delimited JSON events). */
export async function streamChat(
  body: { message: string; conversation_id?: string | null; mode: 'support' | 'listen'; use_context?: boolean; voice?: boolean; language?: string },
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<StreamDone> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/api/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${tokenStore.get() || ''}` },
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e;
    throw new ApiError(0, 'network_error', 'Cannot reach the EMORA server. Check your connection and try again.');
  }
  if (!res.ok || !res.body) {
    let err: { code?: string; message?: string; details?: Record<string, unknown> } = {};
    try {
      err = (await res.json()).error || {};
    } catch {
      /* not JSON */
    }
    if (res.status === 401) window.dispatchEvent(new CustomEvent('emora:unauthorized'));
    throw new ApiError(res.status, err.code || 'http_error', err.message || `Server error (${res.status}).`, err.details);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let start: StreamStart | null = null;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let nl: number;
    while ((nl = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, nl).trim();
      buffer = buffer.slice(nl + 1);
      if (!line) continue;
      const ev = JSON.parse(line);
      if (ev.type === 'start') {
        start = ev;
        handlers.onStart?.(ev);
      } else if (ev.type === 'delta') {
        handlers.onDelta?.(ev.text);
      } else if (ev.type === 'done') {
        return ev as StreamDone;
      } else if (ev.type === 'error') {
        throw new ApiError(ev.status || 502, ev.code || 'ai_error', ev.message || 'The AI could not reply.', {
          conversation_id: start?.conversation_id,
          safety: start?.safety,
          partial: ev.partial,
        });
      }
    }
  }
  throw new ApiError(502, 'stream_interrupted', 'The reply was interrupted. Please try again.', {
    conversation_id: start?.conversation_id,
    safety: start?.safety,
  });
}
