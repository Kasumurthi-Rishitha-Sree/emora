import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CalendarDays, Home, MapPin, Plus, ShieldCheck, Users } from 'lucide-react';
import { meetupsApi, type MeetupInfo } from '../api/together';
import { errorMessage } from '../api/client';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { PageSkeleton } from '../components/Skeleton';
import { GlassCard, Notice, PageShell, Pill } from '../components/ui';

const CATS: Record<string, string> = { walk: 'Walk', study: 'Study together', sport: 'Sport', tea: 'Tea or coffee', workshop: 'Workshop', other: 'Other' };
const input = 'w-full rounded-xl border border-slate-700 bg-slate-900/40 px-3 py-2 text-sm text-gray-100 placeholder:text-gray-500';
const when = (s: string, e: string) => {
  const a = new Date(s);
  const b = new Date(e);
  return `${a.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })}, ${a.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })} to ${b.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}`;
};

/** Group meetups in public places, with verified people and a "home safe" check. */
export const Meetups = () => {
  const [items, setItems] = useState<MeetupInfo[] | null>(null);
  const [canJoin, setCanJoin] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ title: '', category: 'walk', area: '', venue: '', date: '', start: '10:00', end: '12:00', max_people: 8, women_only: false, public_place: false, adult: false, description: '' });
  const [ack, setAck] = useState({ adult: false, woman: false });

  const load = useCallback(() => {
    meetupsApi.list().then((r) => { setItems(r.items); setCanJoin(r.can_join); }).catch((e) => setError(errorMessage(e)));
  }, []);
  useEffect(load, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const create = () => act(async () => {
    const starts = new Date(`${form.date}T${form.start}`);
    const ends = new Date(`${form.date}T${form.end}`);
    await meetupsApi.create({
      title: form.title, category: form.category, area: form.area, venue: form.venue, description: form.description || undefined,
      starts_at: starts.toISOString(), ends_at: ends.toISOString(), max_people: form.max_people, women_only: form.women_only,
      public_place: form.public_place, adult: form.adult,
    });
    setCreating(false);
  });

  return (
    <PageShell title="Meetups" subtitle="Small group meetups in public places, in the daytime, with people who have a trusted contact. EMORA checks you got home safe.">
      <div className="grid md:grid-cols-4 gap-3 mb-5 text-xs text-gray-300">
        {[['Groups only', 'At least 4 people, never one-to-one'], ['Public and daytime', 'Start 7 am to 8 pm, end by 10 pm'], ['Verified people', 'Everyone has a confirmed trusted contact'], ['Home safe', 'No check-out 2 hours after? Your contacts are told']].map(([a, b]) => (
          <div key={a} className="rounded-xl border border-slate-700 p-3"><ShieldCheck size={14} className="inline mr-1 text-cyan-300" /><b className="text-gray-100">{a}</b><br />{b}</div>
        ))}
      </div>
      {!canJoin && <Notice tone="warn">To host or join meetups, add a trusted contact who has confirmed. <Link to="/contacts" className="underline">Add one</Link></Notice>}
      {error && <div className="mt-3"><ErrorDisplay message={error} onRetry={() => { setError(null); load(); }} /></div>}
      <div className="flex justify-end my-4">
        <button onClick={() => setCreating(!creating)} className="inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-sm font-semibold bg-cyan-500 text-onaccent"><Plus size={15} /> Host a meetup</button>
      </div>
      {creating && (
        <GlassCard title="New meetup" className="mb-6">
          <div className="grid sm:grid-cols-2 gap-3">
            <input className={input} placeholder="Title, e.g. Sunday morning walk" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            <select className={input} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} aria-label="Kind of meetup">
              {Object.entries(CATS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <input className={input} placeholder="Area everyone sees, e.g. Benz Circle, Vijayawada" value={form.area} onChange={(e) => setForm({ ...form, area: e.target.value })} />
            <input className={input} placeholder="Exact public place (shown only to accepted people)" value={form.venue} onChange={(e) => setForm({ ...form, venue: e.target.value })} />
            <input className={input} type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} aria-label="Date" />
            <div className="flex gap-2">
              <input className={input} type="time" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} aria-label="Start time" />
              <input className={input} type="time" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} aria-label="End time" />
            </div>
          </div>
          <div className="flex flex-wrap gap-4 mt-3 text-sm text-gray-300">
            <label><input type="checkbox" checked={form.public_place} onChange={(e) => setForm({ ...form, public_place: e.target.checked })} /> It's a public place</label>
            <label><input type="checkbox" checked={form.adult} onChange={(e) => setForm({ ...form, adult: e.target.checked })} /> I'm 18 or older</label>
            <label><input type="checkbox" checked={form.women_only} onChange={(e) => setForm({ ...form, women_only: e.target.checked })} /> Women only</label>
          </div>
          <button onClick={() => void create()} className="mt-3 rounded-xl px-4 py-2 text-sm font-semibold bg-cyan-500 text-onaccent">Create meetup</button>
        </GlassCard>
      )}
      {!items ? <PageSkeleton /> : items.length === 0 ? <p className="text-sm text-gray-400">No meetups coming up. Host the first one.</p> : (
        <div className="grid md:grid-cols-2 gap-4" data-testid="meetup-list">
          {items.map((m) => (
            <GlassCard key={m.id} title={m.title} icon={<Users size={18} />}>
              <div className="flex flex-wrap gap-1 mb-2">
                <Pill>{CATS[m.category]}</Pill>
                <Pill tone={m.confirmed ? 'ok' : 'muted'}>{m.people}/{m.max_people} people{m.confirmed ? ' · confirmed' : ` · needs ${m.min_people}`}</Pill>
                {m.women_only && <Pill>Women only</Pill>}
                {m.status !== 'open' && <Pill tone="bad">{m.status}</Pill>}
              </div>
              <p className="text-sm text-gray-300"><CalendarDays size={13} className="inline mr-1" />{when(m.starts_at, m.ends_at)}</p>
              <p className="text-sm text-gray-300"><MapPin size={13} className="inline mr-1" />{m.venue ? `${m.venue} (${m.area})` : `${m.area} · exact place shared once you're accepted`}</p>
              <p className="text-xs text-gray-500 mt-1">Hosted by {m.is_host ? 'you' : m.host}</p>
              <div className="flex flex-wrap gap-2 mt-3">
                {m.is_host || m.my_rsvp?.status === 'accepted' ? (
                  <>
                    {!m.my_rsvp?.checked_in && m.my_rsvp && <button onClick={() => void act(() => meetupsApi.checkIn(m.id))} className="text-sm px-3 py-1.5 rounded-xl border border-cyan-500 text-cyan-200">I'm here</button>}
                    {m.my_rsvp?.checked_in && !m.my_rsvp.home_safe && <button onClick={() => void act(() => meetupsApi.homeSafe(m.id))} className="text-sm px-3 py-1.5 rounded-xl bg-cyan-500 text-onaccent"><Home size={13} className="inline mr-1" />I'm home safe</button>}
                    {m.my_rsvp?.home_safe && <span className="text-sm text-emerald-300">Home safe, thank you</span>}
                  </>
                ) : m.my_rsvp && m.my_rsvp.status !== 'cancelled' ? (
                  <span className="text-sm text-gray-400">Request {m.my_rsvp.status}</span>
                ) : canJoin && m.status === 'open' ? (
                  <>
                    <label className="text-xs text-gray-300"><input type="checkbox" checked={ack.adult} onChange={(e) => setAck({ ...ack, adult: e.target.checked })} /> I'm 18+</label>
                    {m.women_only && <label className="text-xs text-gray-300"><input type="checkbox" checked={ack.woman} onChange={(e) => setAck({ ...ack, woman: e.target.checked })} /> I'm a woman</label>}
                    <button disabled={!ack.adult} onClick={() => void act(() => meetupsApi.rsvp(m.id, ack))} className="text-sm px-3 py-1.5 rounded-xl bg-cyan-500 text-onaccent disabled:opacity-50">Ask to join</button>
                  </>
                ) : null}
                <button onClick={() => void act(() => meetupsApi.report(m.id, 'reported'))} className="text-xs px-2 py-1 rounded-lg border border-slate-600 text-gray-400">Report</button>
                {(m.is_host || m.my_rsvp) && m.status === 'open' && <button onClick={() => void act(() => meetupsApi.cancel(m.id))} className="text-xs px-2 py-1 rounded-lg border border-slate-600 text-gray-400">{m.is_host ? 'Cancel meetup' : 'Leave'}</button>}
              </div>
              {m.is_host && m.requests && m.requests.filter((r) => r.status !== 'host').length > 0 && (
                <ul className="mt-3 space-y-1 text-sm">
                  {m.requests.filter((r) => r.status !== 'host').map((r) => (
                    <li key={r.id} className="flex items-center gap-2 text-gray-300">
                      {r.name} · {r.status}{r.checked_in ? ' · here' : ''}{r.home_safe ? ' · home safe' : ''}
                      {r.status === 'requested' && (
                        <span className="ml-auto flex gap-1">
                          <button onClick={() => void act(() => meetupsApi.answer(m.id, r.id, 'accept'))} className="text-xs px-2 py-0.5 rounded border border-cyan-500 text-cyan-200">Accept</button>
                          <button onClick={() => void act(() => meetupsApi.answer(m.id, r.id, 'decline'))} className="text-xs px-2 py-0.5 rounded border border-slate-600 text-gray-400">Decline</button>
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </GlassCard>
          ))}
        </div>
      )}
    </PageShell>
  );
};
