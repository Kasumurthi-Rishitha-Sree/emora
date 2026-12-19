import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Heart, Lock, Send } from 'lucide-react';
import { liveApi, messagesApi, type Conversation, type DM } from '../api/community';
import { onLive } from '../context/LiveContext';
import { errorMessage } from '../api/client';
import type { Safety } from '../api/types';
import { CrisisResources, Notice, PageShell } from '../components/ui';
import { Avatar } from '../components/community';

const POLL_MS = 30000; // live updates do the real work; this is only a safety net
const time = (iso: string) => {
  const d = new Date(iso);
  const today = new Date().toDateString() === d.toDateString();
  return today ? d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : d.toLocaleDateString([], { day: 'numeric', month: 'short' });
};

export const Messages = () => {
  const { username } = useParams();
  const navigate = useNavigate();
  const [convs, setConvs] = useState<Conversation[] | null>(null);
  const [note, setNote] = useState('');
  const [thread, setThread] = useState<{ items: DM[]; can_message: boolean; display_name: string; support: Safety | null } | null>(null);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [safety, setSafety] = useState<Safety | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const [typing, setTyping] = useState(false);
  const [online, setOnline] = useState<Record<string, boolean>>({});
  const typingTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastTypingSent = useRef(0);
  const lastCount = useRef(0);

  const loadConvs = useCallback(() => {
    messagesApi.list().then((r) => {
      setConvs(r.items);
      setNote(r.note);
    }).catch((e) => setError(errorMessage(e)));
  }, []);

  const loadThread = useCallback(() => {
    if (!username) return;
    messagesApi.thread(username).then((t) => {
      setThread({ items: t.items, can_message: t.can_message, display_name: t.with.display_name, support: t.support as Safety | null });
      window.dispatchEvent(new Event('emora:social-changed'));
    }).catch((e) => setError(errorMessage(e)));
  }, [username]);

  useEffect(() => {
    setThread(null);
    setSafety(null);
    lastCount.current = 0;
    loadConvs();
    loadThread();
    const t = setInterval(() => {
      loadConvs();
      loadThread();
    }, POLL_MS);
    return () => clearInterval(t);
  }, [loadConvs, loadThread]);

  // live: new messages and typing from the person you're talking to
  useEffect(() => onLive((ev) => {
    if (ev.type === 'message') {
      loadConvs();
      if (ev.from === username) {
        setTyping(false);
        loadThread();
      }
    } else if (ev.type === 'typing' && ev.from === username) {
      setTyping(true);
      if (typingTimer.current) clearTimeout(typingTimer.current);
      typingTimer.current = setTimeout(() => setTyping(false), 3500);
    }
  }), [username, loadConvs, loadThread]);

  // who is online (close friends only)
  useEffect(() => {
    const names = (convs || []).filter((c) => c.can_message).map((c) => c.username);
    if (!names.length) return;
    const check = () => liveApi.presence(names).then((r) => setOnline(r.online)).catch(() => undefined);
    void check();
    const t = setInterval(check, 30000);
    return () => clearInterval(t);
  }, [convs]);

  const onType = (v: string) => {
    setText(v);
    const now = Date.now();
    if (username && v && now - lastTypingSent.current > 2500) {
      lastTypingSent.current = now;
      void liveApi.typing(username).catch(() => undefined);
    }
  };

  useEffect(() => {
    if (thread && thread.items.length !== lastCount.current) {
      lastCount.current = thread.items.length;
      bottom.current?.scrollIntoView({ block: 'end' });
    }
  }, [thread]);

  const send = async () => {
    const body = text.trim();
    if (!body || !username) return;
    setSending(true);
    setError(null);
    try {
      const r = await messagesApi.send(username, body);
      setText('');
      setSafety(r.safety);
      setThread((t) => (t ? { ...t, items: [...t.items, r.message] } : t));
      loadConvs();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSending(false);
    }
  };

  return (
    <PageShell title="Messages" subtitle="Talk with your close friends.">
      <div className="grid md:grid-cols-3 gap-4 min-h-[60vh]">
        <div className={`rounded-2xl border border-slate-700 bg-slate-900/60 p-2 ${username ? 'hidden md:block' : ''}`}>
          {convs === null ? (
            <p className="text-sm text-gray-400 p-3">Loading…</p>
          ) : convs.length === 0 ? (
            <div className="text-sm text-gray-400 p-3">
              No close friends yet. In <Link to="/community" className="text-cyan-300 underline">Community</Link>, tap the heart next to someone you follow. When they accept, you can message each other here.
            </div>
          ) : (
            <ul aria-label="Conversations">
              {convs.map((c) => (
                <li key={c.username}>
                  <button onClick={() => navigate(`/messages/${c.username}`)}
                    className={`w-full flex items-center gap-3 rounded-xl p-2 text-left hover:bg-slate-800 ${c.username === username ? 'bg-slate-800' : ''}`}>
                    <span className="relative">
                      <Avatar name={c.display_name} username={c.username} size={40} />
                      {online[c.username] && <span aria-label="online" className="absolute bottom-0 right-0 h-3 w-3 rounded-full bg-emerald-500 border-2 border-slate-900" />}
                    </span>
                    <span className="flex-1 min-w-0">
                      <span className="flex items-center gap-1 text-white text-sm font-semibold">
                        {c.display_name}
                        {c.can_message ? <Heart size={12} className="text-red-500" fill="currentColor" /> : <Lock size={12} className="text-gray-500" />}
                      </span>
                      <span className={`block text-xs truncate ${c.unread ? 'text-white font-semibold' : 'text-gray-500'}`}>
                        {c.last ? `${c.last.mine ? 'You: ' : ''}${c.last.body}` : 'Say hi'}
                      </span>
                    </span>
                    {c.unread > 0 && <span className="min-w-[20px] h-5 px-1.5 rounded-full bg-pink-500 text-onaccent text-xs leading-5 text-center">{c.unread}</span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className={`md:col-span-2 rounded-2xl border border-slate-700 bg-slate-900/60 flex flex-col ${username ? '' : 'hidden md:flex'}`}>
          {!username ? (
            <div className="m-auto text-sm text-gray-500 p-6 text-center">Choose a close friend to start talking.</div>
          ) : (
            <>
              <div className="flex items-center gap-3 border-b border-slate-800 p-3">
                <button onClick={() => navigate('/messages')} className="md:hidden text-gray-400" aria-label="Back to conversations"><ArrowLeft size={18} /></button>
                <Avatar name={thread?.display_name || username} username={username} size={34} />
                <span className="flex flex-col">
                  <Link to={`/u/${username}`} className="text-white font-semibold hover:underline">{thread?.display_name || `@${username}`}</Link>
                  <span className="text-xs text-gray-500" data-testid="dm-status">{typing ? 'typing…' : online[username] ? 'online' : ''}</span>
                </span>
              </div>
              <div className="flex-1 overflow-y-auto p-3 space-y-2 max-h-[55vh]" aria-label="Messages" role="log">
                {thread?.items.length === 0 && <p className="text-sm text-gray-500 text-center mt-6">No messages yet. Say hi!</p>}
                {thread?.items.map((m) => (
                  <div key={m.id} className={`flex ${m.mine ? 'justify-end' : 'justify-start'}`}>
                    <div className={`max-w-[75%] rounded-2xl px-3 py-2 text-sm ${m.mine ? 'bg-cyan-500 text-onaccent rounded-br-sm' : 'bg-slate-800 text-gray-100 rounded-bl-sm'}`}>
                      <div className="whitespace-pre-wrap break-words">{m.body}</div>
                      <div className={`text-[10px] mt-0.5 ${m.mine ? 'text-onaccent/75 text-right' : 'text-gray-500'}`}>
                        {time(m.created_at)}{m.mine && m.read ? ' · seen' : ''}
                      </div>
                    </div>
                  </div>
                ))}
                <div ref={bottom} />
              </div>
              {thread?.support && (
                <div className="px-3">
                  <Notice tone="warn">Your friend may be going through a hard time. Reaching out kindly helps. If they might be in danger, call 112. Tele-MANAS (14416) can also advise you.</Notice>
                </div>
              )}
              {safety && <div className="px-3"><CrisisResources resources={safety.resources} message={safety.message} /></div>}
              {error && <div className="px-3"><Notice tone="warn">{error}</Notice></div>}
              {thread && !thread.can_message ? (
                <div className="p-3 text-sm text-gray-400 flex items-center gap-2"><Lock size={14} /> You can only message close friends.</div>
              ) : (
                <form className="flex gap-2 p-3 border-t border-slate-800" onSubmit={(e) => { e.preventDefault(); void send(); }}>
                  <input value={text} onChange={(e) => onType(e.target.value)} maxLength={2000} placeholder="Message…" aria-label="Write a message"
                    className="flex-1 bg-slate-800/60 border border-slate-700 rounded-full px-4 py-2 text-sm text-white focus:outline-none focus:border-cyan-400" />
                  <button type="submit" disabled={sending || !text.trim()} aria-label="Send" className="rounded-full p-2.5 bg-cyan-600 text-onaccent disabled:opacity-40">
                    <Send size={16} />
                  </button>
                </form>
              )}
            </>
          )}
        </div>
      </div>
      {note && <p className="text-[11px] text-gray-500 mt-3">{note}</p>}
    </PageShell>
  );
};
