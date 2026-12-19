import { useEffect, type ReactNode } from 'react';
import { API_BASE_URL } from '../api/client';
import { liveApi } from '../api/community';
import { useAuth } from './AuthContext';

export type LiveEvent = { type: 'message' | 'typing' | 'social' | 'circle' | 'listener'; from?: string; circle?: string; chat?: string };

/** Opens one Server-Sent Events stream per signed-in tab and re-broadcasts each event as a window event
 * ("emora:live"), so any page can react without polling. Reconnects with a fresh ticket if the stream drops. */
export const LiveProvider = ({ children }: { children: ReactNode }) => {
  const { user } = useAuth();

  useEffect(() => {
    if (!user || typeof EventSource === 'undefined') return;
    let es: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | null = null;
    let stopped = false;
    let delay = 2000;

    const open = async () => {
      try {
        const { ticket } = await liveApi.ticket();
        if (stopped) return;
        es = new EventSource(`${API_BASE_URL}/api/live/stream?ticket=${encodeURIComponent(ticket)}`);
        es.onopen = () => {
          delay = 2000;
        };
        es.onmessage = (m) => {
          try {
            const ev = JSON.parse(m.data) as LiveEvent;
            window.dispatchEvent(new CustomEvent<LiveEvent>('emora:live', { detail: ev }));
            if (ev.type === 'message' || ev.type === 'social') window.dispatchEvent(new Event('emora:social-changed'));
          } catch {
            /* ignore malformed events */
          }
        };
        es.onerror = () => {
          es?.close();
          es = null;
          if (!stopped) retry = setTimeout(() => void open(), delay);
          delay = Math.min(delay * 2, 60000);
        };
      } catch {
        if (!stopped) retry = setTimeout(() => void open(), delay);
        delay = Math.min(delay * 2, 60000);
      }
    };
    void open();
    return () => {
      stopped = true;
      if (retry) clearTimeout(retry);
      es?.close();
    };
  }, [user?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  return <>{children}</>;
};

export const onLive = (fn: (e: LiveEvent) => void) => {
  const h = (e: Event) => fn((e as CustomEvent<LiveEvent>).detail);
  window.addEventListener('emora:live', h);
  return () => window.removeEventListener('emora:live', h);
};
