import { useCallback, useEffect, useState } from 'react';
import { Award, Ear, Send, Star } from 'lucide-react';
import { listenersApi, type ListenerCard, type ListenerChatInfo, type ListenerProfileInfo } from '../api/together';
import { errorMessage } from '../api/client';
import type { Safety } from '../api/types';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { PageSkeleton } from '../components/Skeleton';
import { GlassCard, Notice, PageShell, Pill } from '../components/ui';
import { onLive } from '../context/LiveContext';

const LEVEL: Record<string, string> = { listener: 'Listener', trusted: 'Trusted Listener', mentor: 'Mentor' };
const LANGS: Record<string, string> = { en: 'English', te: '\u0c24\u0c46\u0c32\u0c41\u0c17\u0c41', hi: '\u0939\u093f\u0902\u0926\u0940' };
const input = 'w-full rounded-xl border border-slate-700 bg-slate-900/40 px-3 py-2 text-sm text-gray-100 placeholder:text-gray-500';

/** Talk to a trained peer listener, or become one. Listeners are ranked by the people they helped. */
export const Listeners = () => {
  const [tab, setTab] = useState<'find' | 'become'>('find');
  const [chatId, setChatId] = useState<string | null>(null);
  const [listeners, setListeners] = useState<ListenerCard[] | null>(null);
  const [chats, setChats] = useState<ListenerChatInfo[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    listenersApi.find().then((r) => setListeners(r.items)).catch((e) => setError(errorMessage(e)));
    listenersApi.chats().then((r) => setChats(r.items)).catch(() => undefined);
  }, []);
  useEffect(load, [load]);
  useEffect(() => onLive((ev) => { if (ev.type === 'listener') load(); }), [load]);

  const start = async (username: string) => {
    try {
      const c = await listenersApi.start(username);
      setChatId(c.id);
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  if (chatId) return <ListenerChat id={chatId} onBack={() => { setChatId(null); load(); }} />;

  return (
    <PageShell title="Peer listeners" subtitle="Trained students who listen without judging. Not counsellors: for emergencies call 112 or Tele-MANAS 14416.">
      <div className="flex gap-2 mb-4">
        {(['find', 'become'] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)} aria-pressed={tab === t}
            className={`text-sm px-3 py-1.5 rounded-full border ${tab === t ? 'border-cyan-400 text-cyan-200 bg-cyan-500/10' : 'border-slate-600 text-gray-300'}`}>
            {t === 'find' ? 'Talk to a listener' : 'Become a listener'}
          </button>
        ))}
      </div>
      {error && <ErrorDisplay message={error} onRetry={() => { setError(null); load(); }} />}
      {tab === 'become' ? <BecomeListener /> : (
        <div className="grid lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-3">
            {!listeners ? <PageSkeleton /> : listeners.length === 0 ? (
              <p className="text-sm text-gray-400">No listeners are available yet.</p>
            ) : listeners.map((l) => (
              <GlassCard key={l.username} title={l.display_name} icon={<Ear size={18} />}>
                <div className="flex flex-wrap gap-1 mb-2">
                  {l.level && <Pill tone="ok"><Award size={11} /> {LEVEL[l.level]}</Pill>}
                  {l.online && <Pill tone="ok">online</Pill>}
                  {l.languages.map((x) => <Pill key={x}>{LANGS[x] || x}</Pill>)}
                  {l.ratings > 0 && <Pill><Star size={11} /> {l.score} · {l.ratings} ratings</Pill>}
                </div>
                {l.bio && <p className="text-sm text-gray-300 mb-3">{l.bio}</p>}
                <button onClick={() => void start(l.username)} className="text-sm px-3 py-1.5 rounded-xl bg-cyan-500 text-onaccent">Talk to {l.display_name}</button>
              </GlassCard>
            ))}
          </div>
          <GlassCard title="Your conversations">
            {chats.length === 0 ? <p className="text-sm text-gray-400">None yet.</p> : (
              <ul className="space-y-2">
                {chats.map((c) => (
                  <li key={c.id}>
                    <button onClick={() => setChatId(c.id)} className="w-full text-left rounded-xl border border-slate-700 p-2 text-sm text-gray-200 hover:bg-slate-800">
                      {c.role === 'listener' ? 'You listened to ' : 'With '}{c.with.display_name}
                      <span className="block text-xs text-gray-500">{c.status === 'open' ? 'open' : 'ended'}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </GlassCard>
        </div>
      )}
    </PageShell>
  );
};

const BecomeListener = () => {
  const [profile, setProfile] = useState<ListenerProfileInfo | null | undefined>(undefined);
  const [quiz, setQuiz] = useState<{ q: string; options: string[] }[]>([]);
  const [answers, setAnswers] = useState<number[]>([]);
  const [langs, setLangs] = useState<string[]>(['en']);
  const [bio, setBio] = useState('');
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    listenersApi.me().then((r) => { setProfile(r.profile); setQuiz(r.quiz); setAnswers(r.quiz.map(() => -1)); }).catch(() => setProfile(null));
  }, []);

  if (profile === undefined) return <PageSkeleton />;
  if (!profile) {
    return (
      <GlassCard title="Step 1: about you">
        <p className="text-sm text-gray-300 mb-3">Which languages can you listen in?</p>
        <div className="flex gap-2 mb-3">
          {Object.entries(LANGS).map(([k, v]) => (
            <label key={k} className="text-sm text-gray-300 flex items-center gap-1">
              <input type="checkbox" checked={langs.includes(k)} onChange={(e) => setLangs(e.target.checked ? [...langs, k] : langs.filter((x) => x !== k))} /> {v}
            </label>
          ))}
        </div>
        <input className={input} placeholder="A line about you (optional)" value={bio} onChange={(e) => setBio(e.target.value)} maxLength={200} />
        <button disabled={!langs.length} onClick={() => void listenersApi.become({ languages: langs, bio: bio || undefined }).then(setProfile)}
          className="mt-3 rounded-xl px-4 py-2 text-sm font-semibold bg-cyan-500 text-onaccent disabled:opacity-50">Continue to training</button>
      </GlassCard>
    );
  }
  if (profile.status === 'training') {
    return (
      <GlassCard title="Step 2: safety training">
        <p className="text-sm text-gray-400 mb-4">Five short questions. You need all five right to start listening.</p>
        <ol className="space-y-4" data-testid="listener-quiz">
          {quiz.map((q, i) => (
            <li key={i}>
              <p className="text-sm font-semibold text-gray-100 mb-1">{i + 1}. {q.q}</p>
              {q.options.map((o, j) => (
                <label key={j} className="block text-sm text-gray-300">
                  <input type="radio" name={`q${i}`} checked={answers[i] === j} onChange={() => setAnswers(answers.map((a, k) => (k === i ? j : a)))} /> {o}
                </label>
              ))}
            </li>
          ))}
        </ol>
        {msg && <div className="mt-3"><Notice tone="warn">{msg}</Notice></div>}
        <button disabled={answers.includes(-1)} onClick={() => void listenersApi.training(answers).then((r) => {
          if (r.passed) setProfile(r.profile);
          else setMsg(`Not quite: have another look at question${r.wrong.length > 1 ? 's' : ''} ${r.wrong.join(', ')}.`);
        })} className="mt-3 rounded-xl px-4 py-2 text-sm font-semibold bg-cyan-500 text-onaccent disabled:opacity-50">Submit</button>
      </GlassCard>
    );
  }
  return (
    <GlassCard title="Your listener profile" icon={<Award size={18} />}>
      <div className="flex flex-wrap gap-2 mb-3">
        <Pill tone={profile.status === 'active' ? 'ok' : 'muted'}>{profile.status}</Pill>
        {profile.level && <Pill tone="ok">{LEVEL[profile.level]}</Pill>}
        <Pill>{profile.ratings} ratings{profile.score ? ` · ${profile.score}/5` : ''}</Pill>
        {profile.would_talk_again_pct !== null && <Pill>{profile.would_talk_again_pct}% would talk again</Pill>}
      </div>
      {profile.paused_reason && <Notice tone="warn">{profile.paused_reason}</Notice>}
      <p className="text-sm text-gray-400 mt-2">Levels: Listener, then Trusted Listener after 5 ratings averaging 4 or more, then Mentor after 20 ratings averaging 4.5. Recent ratings count more.</p>
      {!profile.paused_reason && (
        <button onClick={() => void listenersApi.pause(profile.status === 'active').then(setProfile)} className="mt-3 text-sm px-3 py-1.5 rounded-xl border border-slate-600 text-gray-300">
          {profile.status === 'active' ? 'Take a break' : 'Start listening again'}
        </button>
      )}
    </GlassCard>
  );
};

const ListenerChat = ({ id, onBack }: { id: string; onBack: () => void }) => {
  const [data, setData] = useState<Awaited<ReturnType<typeof listenersApi.read>> | null>(null);
  const [text, setText] = useState('');
  const [safety, setSafety] = useState<Safety | null>(null);
  const [rating, setRating] = useState({ heard: 0, kind: 0, again: true });
  const [rated, setRated] = useState(false);
  const load = useCallback(() => { listenersApi.read(id).then(setData).catch(() => undefined); }, [id]);
  useEffect(load, [load]);
  useEffect(() => onLive((ev) => { if (ev.chat === id) load(); }), [id, load]);

  if (!data) return <PageShell title="Conversation"><PageSkeleton /></PageShell>;
  const { chat } = data;
  const send = async () => {
    if (!text.trim()) return;
    const r = await listenersApi.send(id, text.trim());
    setText('');
    setSafety(r.safety);
    load();
  };
  return (
    <PageShell title={`With ${chat.with.display_name}`} subtitle={chat.role === 'listener' ? 'You are listening. Be kind, don\'t judge, and never give medical advice.' : 'A trained peer listener. Not a counsellor.'}>
      <div className="flex gap-2 mb-3">
        <button onClick={onBack} className="text-sm px-3 py-1.5 rounded-xl border border-slate-600 text-gray-300">Back</button>
        {chat.status === 'open' && <button onClick={() => void listenersApi.end(id).then(load)} className="text-sm px-3 py-1.5 rounded-xl border border-slate-600 text-gray-300">End conversation</button>}
        <button onClick={() => void listenersApi.report(id, 'reported from chat').then(load)} className="text-sm px-3 py-1.5 rounded-xl border border-red-500/50 text-red-300">Report</button>
      </div>
      {data.handover && <Notice tone="bad">{data.handover}</Notice>}
      <div className="space-y-2 my-3" role="log" aria-label="Listener conversation">
        {data.items.map((m) => (
          <div key={m.id} className={`flex ${m.mine ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[75%] rounded-2xl px-3 py-2 text-sm ${m.mine ? 'bg-cyan-500 text-onaccent' : 'bg-slate-800 text-gray-100'}`}>{m.body}</div>
          </div>
        ))}
      </div>
      {safety?.crisis && <Notice tone="bad">{safety.message}</Notice>}
      {chat.status === 'open' ? (
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void send(); }}>
          <input className={input} value={text} onChange={(e) => setText(e.target.value)} aria-label="Write a message" maxLength={2000} />
          <button type="submit" className="rounded-xl px-4 bg-cyan-500 text-onaccent" aria-label="Send"><Send size={16} /></button>
        </form>
      ) : chat.role === 'seeker' && !chat.rated && !rated ? (
        <GlassCard title="How was it?">
          {(['heard', 'kind'] as const).map((k) => (
            <div key={k} className="mb-2 text-sm text-gray-300">
              {k === 'heard' ? 'Did you feel heard?' : 'Were they kind?'}{' '}
              {[1, 2, 3, 4, 5].map((n) => (
                <button key={n} aria-label={`${k} ${n}`} onClick={() => setRating({ ...rating, [k]: n })} className={`mx-0.5 ${rating[k] >= n ? 'text-amber-300' : 'text-gray-600'}`}>
                  <Star size={16} fill={rating[k] >= n ? 'currentColor' : 'none'} />
                </button>
              ))}
            </div>
          ))}
          <label className="text-sm text-gray-300"><input type="checkbox" checked={rating.again} onChange={(e) => setRating({ ...rating, again: e.target.checked })} /> I would talk to them again</label>
          <button disabled={!rating.heard || !rating.kind} onClick={() => void listenersApi.rate(id, rating).then(() => setRated(true)).catch(() => setRated(true))}
            className="mt-3 block rounded-xl px-4 py-2 text-sm font-semibold bg-cyan-500 text-onaccent disabled:opacity-50">Send rating</button>
        </GlassCard>
      ) : (
        <p className="text-sm text-gray-500">This conversation has ended.{rated || chat.rated ? ' Thanks for your rating.' : ''}</p>
      )}
    </PageShell>
  );
};
