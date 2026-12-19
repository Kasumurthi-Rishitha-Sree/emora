import { useCallback, useEffect, useState } from 'react';
import { EyeOff, Flag, Plus, Send, Users } from 'lucide-react';
import { circlesApi, type CircleInfo, type CirclePostItem } from '../api/together';
import { errorMessage } from '../api/client';
import type { Safety } from '../api/types';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { PageSkeleton } from '../components/Skeleton';
import { GlassCard, Notice, PageShell, Pill } from '../components/ui';
import { onLive } from '../context/LiveContext';

const LANGS: Record<string, string> = { en: 'English', te: '\u0c24\u0c46\u0c32\u0c41\u0c17\u0c41', hi: '\u0939\u093f\u0902\u0926\u0940' };
const input = 'w-full rounded-xl border border-slate-700 bg-slate-900/40 px-3 py-2 text-sm text-gray-100 placeholder:text-gray-500';

/** Small moderated groups (up to 8 people) by language and topic. Members start anonymous. */
export const Circles = () => {
  const [items, setItems] = useState<CircleInfo[] | null>(null);
  const [topics, setTopics] = useState<Record<string, string>>({});
  const [lang, setLang] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ name: '', topic: 'exam_stress', language: 'en', description: '' });

  const load = useCallback(() => {
    circlesApi.list(lang || undefined).then((r) => { setItems(r.items); setTopics(r.topics); }).catch((e) => setError(errorMessage(e)));
  }, [lang]);
  useEffect(load, [load]);

  const create = async () => {
    try {
      const c = await circlesApi.create({ ...form, description: form.description || undefined });
      setCreating(false);
      setForm({ ...form, name: '', description: '' });
      load();
      setOpen(c.id);
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const join = async (id: string) => {
    try {
      await circlesApi.join(id);
      load();
      setOpen(id);
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  if (open) return <CircleRoom id={open} onBack={() => { setOpen(null); load(); }} />;

  return (
    <PageShell title="Circles" subtitle="Small groups of up to 8 people, by language and topic. You start with a friendly anonymous name.">
      {error && <ErrorDisplay message={error} onRetry={() => { setError(null); load(); }} />}
      <div className="flex flex-wrap items-center gap-2 mb-4">
        {['', 'en', 'te', 'hi'].map((l) => (
          <button key={l || 'all'} onClick={() => setLang(l)} aria-pressed={lang === l}
            className={`text-xs px-3 py-1.5 rounded-full border ${lang === l ? 'border-cyan-400 text-cyan-200 bg-cyan-500/10' : 'border-slate-600 text-gray-300'}`}>
            {l ? LANGS[l] : 'All languages'}
          </button>
        ))}
        <button onClick={() => setCreating(!creating)} className="ml-auto inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-sm font-semibold bg-cyan-500 text-onaccent">
          <Plus size={15} /> Start a circle
        </button>
      </div>
      {creating && (
        <GlassCard title="New circle" className="mb-6">
          <div className="grid sm:grid-cols-3 gap-3">
            <input className={input} placeholder="Circle name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <select className={input} value={form.topic} onChange={(e) => setForm({ ...form, topic: e.target.value })} aria-label="Topic">
              {Object.entries(topics).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select className={input} value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })} aria-label="Language">
              {Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
          <input className={`${input} mt-3`} placeholder="What is this circle for? (optional)" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <p className="text-xs text-gray-500 mt-2">You'll be the moderator: you can hide posts that break the circle's kindness rule.</p>
          <button onClick={() => void create()} disabled={form.name.trim().length < 3} className="mt-3 rounded-xl px-4 py-2 text-sm font-semibold bg-cyan-500 text-onaccent disabled:opacity-50">Create circle</button>
        </GlassCard>
      )}
      {!items ? <PageSkeleton /> : items.length === 0 ? (
        <p className="text-sm text-gray-400">No circles yet. Start the first one.</p>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4" data-testid="circle-list">
          {items.map((c) => (
            <GlassCard key={c.id} title={c.name} icon={<Users size={18} />}>
              <div className="flex flex-wrap gap-1 mb-2"><Pill>{c.topic_label}</Pill><Pill>{LANGS[c.language] || c.language}</Pill><Pill>{c.members}/{c.max_members}</Pill></div>
              {c.description && <p className="text-sm text-gray-300 mb-3">{c.description}</p>}
              {c.joined ? (
                <button onClick={() => setOpen(c.id)} className="text-sm px-3 py-1.5 rounded-xl border border-cyan-500 text-cyan-200">Open</button>
              ) : c.members >= c.max_members ? (
                <span className="text-xs text-gray-500">Full</span>
              ) : (
                <button onClick={() => void join(c.id)} className="text-sm px-3 py-1.5 rounded-xl bg-cyan-500 text-onaccent">Join</button>
              )}
            </GlassCard>
          ))}
        </div>
      )}
    </PageShell>
  );
};

const CircleRoom = ({ id, onBack }: { id: string; onBack: () => void }) => {
  const [circle, setCircle] = useState<CircleInfo | null>(null);
  const [posts, setPosts] = useState<CirclePostItem[]>([]);
  const [text, setText] = useState('');
  const [safety, setSafety] = useState<Safety | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    circlesApi.posts(id).then((r) => { setCircle(r.circle); setPosts(r.items); }).catch((e) => setError(errorMessage(e)));
  }, [id]);
  useEffect(load, [load]);
  useEffect(() => onLive((ev) => { if (ev.circle === id) load(); }), [id, load]);

  const send = async () => {
    if (!text.trim()) return;
    try {
      const r = await circlesApi.post(id, text.trim());
      setText('');
      setSafety(r.safety);
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  if (!circle) return <PageShell title="Circle">{error ? <ErrorDisplay message={error} onRetry={load} /> : <PageSkeleton />}</PageShell>;
  const mod = circle.role === 'moderator';
  return (
    <PageShell title={circle.name} subtitle={`${circle.topic_label} · ${circle.members}/${circle.max_members} people · you appear as ${circle.show_name ? 'your name' : circle.alias}`}>
      <div className="flex flex-wrap gap-2 mb-4">
        <button onClick={onBack} className="text-sm px-3 py-1.5 rounded-xl border border-slate-600 text-gray-300">All circles</button>
        <button onClick={() => void act(() => circlesApi.showName(id, !circle.show_name))} className="text-sm px-3 py-1.5 rounded-xl border border-slate-600 text-gray-300">
          {circle.show_name ? 'Go back to my anonymous name' : 'Show my real name'}
        </button>
        <button onClick={() => void act(async () => { await circlesApi.leave(id); onBack(); })} className="text-sm px-3 py-1.5 rounded-xl border border-red-500/50 text-red-300">Leave circle</button>
      </div>
      {error && <ErrorDisplay message={error} onRetry={() => setError(null)} />}
      {circle.prompt && <Notice tone="info"><b>This week:</b> {circle.prompt}</Notice>}
      <div className="mt-4 space-y-2" role="log" aria-label="Circle posts">
        {posts.length === 0 && <p className="text-sm text-gray-500">No posts yet. Say hello, or answer this week's question.</p>}
        {posts.map((p) => (
          <div key={p.id} className={`rounded-xl border p-3 ${p.status === 'visible' ? 'border-slate-700' : 'border-amber-500/40 opacity-70'}`}>
            <div className="flex items-center gap-2 text-xs text-gray-400 mb-1">
              <span className="font-semibold text-gray-200">{p.mine ? 'You' : p.author}</span>
              {p.status !== 'visible' && <span className="text-amber-300">hidden from others</span>}
              {mod && p.reports ? <span>· {p.reports} report{p.reports > 1 ? 's' : ''}</span> : null}
              <span className="ml-auto flex gap-2">
                {!p.mine && <button title="Report" aria-label="Report post" onClick={() => void act(() => circlesApi.report(id, p.id))}><Flag size={13} /></button>}
                {mod && <button title={p.status === 'visible' ? 'Hide' : 'Show'} aria-label={p.status === 'visible' ? 'Hide post' : 'Show post'} onClick={() => void act(() => circlesApi.moderate(id, p.id, p.status === 'visible' ? 'hide' : 'show'))}><EyeOff size={13} /></button>}
              </span>
            </div>
            <p className="text-sm text-gray-100 whitespace-pre-wrap">{p.body}</p>
          </div>
        ))}
      </div>
      {safety?.crisis && <div className="mt-3"><Notice tone="bad">{safety.message}</Notice></div>}
      <form className="flex gap-2 mt-4" onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <input className={input} value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} aria-label="Write to the circle" placeholder="Write to the circle. Be kind." />
        <button type="submit" className="rounded-xl px-4 bg-cyan-500 text-onaccent" aria-label="Post"><Send size={16} /></button>
      </form>
      <p className="text-xs text-gray-500 mt-2">Two reports hide a post until the moderator checks it. If you're in danger, call 112 or Tele-MANAS 14416.</p>
    </PageShell>
  );
};
