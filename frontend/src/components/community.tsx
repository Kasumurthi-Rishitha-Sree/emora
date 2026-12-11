import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity, Book, Brain, Coffee, Crown, Droplet, Flame, Footprints, Heart, Leaf, Lock, Moon, Sprout, Star, Trophy, Users,
} from 'lucide-react';
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { socialApi, type Badge, type HabitKind, type HabitSeries, type Profile, type Progress, type Relationship, type Streak } from '../api/community';
import { emotionColor } from '../utils/theme';

export const HABIT_META: Record<HabitKind, { label: string; unit: string; color: string; icon: typeof Droplet }> = {
  water: { label: 'Water', unit: 'ml', color: '#38bdf8', icon: Droplet },
  sleep: { label: 'Sleep', unit: 'h', color: '#a78bfa', icon: Moon },
  exercise: { label: 'Exercise', unit: 'min', color: '#34d399', icon: Activity },
  caffeine: { label: 'Caffeine', unit: 'mg', color: '#f59e0b', icon: Coffee },
  steps: { label: 'Steps', unit: '', color: '#f472b6', icon: Footprints },
};

const BADGE_ICONS: Record<string, typeof Star> = {
  sprout: Sprout, flame: Flame, crown: Crown, droplet: Droplet, moon: Moon, activity: Activity, footprints: Footprints,
  coffee: Coffee, leaf: Leaf, book: Book, brain: Brain, star: Star, trophy: Trophy, users: Users,
};

export const LevelRing = ({ level, progress, size = 72 }: { level: number; progress: number; size?: number }) => {
  const r = size / 2 - 5;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} aria-label={`Level ${level}`}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} style={{ stroke: 'rgb(var(--c-n-700))' }} strokeWidth={6} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} style={{ stroke: 'rgb(var(--c-a-500))' }} strokeWidth={6} fill="none" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - Math.max(0, Math.min(1, progress)))} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-[10px] text-gray-400 leading-none">LEVEL</span>
        <span className="text-xl font-bold text-white leading-tight">{level}</span>
      </div>
    </div>
  );
};

export const XpBar = ({ p }: { p: Pick<Progress, 'xp' | 'level_start' | 'next_level_at' | 'progress'> }) => (
  <div>
    <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
      <div className="h-full bg-gradient-to-r from-cyan-400 to-purple-400" style={{ width: `${Math.round(p.progress * 100)}%` }} />
    </div>
    <div className="text-[11px] text-gray-500 mt-1">
      {p.xp} XP · {p.next_level_at - p.xp} XP to the next level
    </div>
  </div>
);

export const StreakChip = ({ streak }: { streak: Streak }) => (
  <div className="inline-flex items-center gap-3 rounded-xl border border-slate-700 bg-slate-800/40 px-4 py-2" title="Any day you check in, journal, do an exercise, log a habit or save a live session keeps it going">
    <Flame size={22} style={{ color: streak.current ? '#fb923c' : '#64748b' }} />
    <div>
      <div className="text-lg font-bold text-white leading-tight">{streak.current} day{streak.current === 1 ? '' : 's'}</div>
      <div className="text-[11px] text-gray-400">streak · best {streak.best}{streak.current > 0 && !streak.done_today ? ' · do something today to keep it' : ''}</div>
    </div>
  </div>
);

const AVATAR_COLORS = ['#0891b2', '#7c3aed', '#db2777', '#059669', '#d97706', '#2563eb', '#dc2626', '#0d9488'];

/** Round avatar with the first letter of the name. */
export const Avatar = ({ name, username, size = 36 }: { name: string; username: string; size?: number }) => {
  let h = 0;
  for (const ch of username) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return (
    <span aria-hidden className="inline-flex items-center justify-center rounded-full text-onaccent font-semibold shrink-0 select-none"
      style={{ width: size, height: size, background: AVATAR_COLORS[h % AVATAR_COLORS.length], fontSize: size * 0.42 }}>
      {(name.trim()[0] || username[0] || '?').toUpperCase()}
    </span>
  );
};

/** The heart in the Following list: grey = not close, pink outline = request sent, red = close friends (both). */
export const HeartButton = ({ u, onDone }: { u: { username: string; display_name: string; relationship: Relationship }; onDone: (msg: string) => void }) => {
  const r = u.relationship;
  const run = async (fn: () => Promise<unknown>, msg: string) => {
    try {
      await fn();
      window.dispatchEvent(new Event('emora:social-changed'));
      onDone(msg);
    } catch (e) {
      onDone(e instanceof Error ? e.message : 'Something went wrong.');
    }
  };
  if (r.close)
    return (
      <button aria-label={`Close friends with ${u.display_name}. Remove from close friends`} title="Close friends. Click to remove."
        onClick={() => void run(() => socialApi.endClose(u.username), `${u.display_name} is no longer a close friend.`)}
        className="p-1.5 rounded-full hover:bg-red-500/10">
        <Heart size={20} className="text-red-500" fill="currentColor" />
      </button>
    );
  if (r.close_request === 'sent')
    return (
      <button aria-label={`Close friend request sent to ${u.display_name}. Cancel`} title="Request sent. Click to cancel."
        onClick={() => void run(() => socialApi.endClose(u.username), 'Close friend request cancelled.')}
        className="p-1.5 rounded-full hover:bg-slate-800">
        <Heart size={20} className="text-pink-400 animate-pulse" />
      </button>
    );
  return (
    <button aria-label={`Add ${u.display_name} to close friends`} title={r.close_request === 'received' ? 'They asked you already. Click to accept.' : 'Add to close friends'}
      onClick={() => void run(() => socialApi.requestClose(u.username),
        r.close_request === 'received' ? `You and ${u.display_name} are now close friends.` : `Close friend request sent to ${u.display_name}.`)}
      className="p-1.5 rounded-full hover:bg-slate-800">
      <Heart size={20} className="text-gray-500 hover:text-pink-400" />
    </button>
  );
};

export const BadgeGrid = ({ earned, all }: { earned: Badge[]; all?: Badge[] }) => {
  const have = new Set(earned.map((b) => b.id));
  const list = all ? all : earned;
  if (!list.length) return <p className="text-sm text-gray-500">No badges yet.</p>;
  return (
    <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
      {list.map((b) => {
        const Icon = BADGE_ICONS[b.icon] || Star;
        const got = have.has(b.id);
        return (
          <div key={b.id} title={b.description} className={`rounded-xl border p-2 text-center ${got ? 'border-amber-400/50 bg-amber-500/10' : 'border-slate-800 bg-slate-900/40 opacity-50'}`}>
            <div className="flex justify-center mb-1">{got ? <Icon size={20} className="text-amber-300" /> : <Lock size={18} className="text-gray-500" />}</div>
            <div className="text-[11px] font-semibold text-gray-200 leading-tight">{b.title}</div>
            <div className="text-[10px] text-gray-500 leading-tight mt-0.5">{b.description}</div>
          </div>
        );
      })}
    </div>
  );
};

const fmt = (d: string) => new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });

export const HabitCharts = ({ series, compact = false }: { series: HabitSeries; compact?: boolean }) => {
  const kinds = Object.keys(series.habits) as HabitKind[];
  if (!kinds.length) return <p className="text-sm text-gray-500">No habits shared.</p>;
  return (
    <div className={`grid ${compact ? 'sm:grid-cols-2' : 'md:grid-cols-2 xl:grid-cols-3'} gap-4`}>
      {kinds.map((k) => {
        const h = series.habits[k]!;
        const meta = HABIT_META[k];
        const goal = k === 'water' ? series.goals.water : k === 'exercise' ? series.goals.exercise : k === 'steps' ? series.goals.steps : null;
        const loggedPts = h.points.filter((p) => p.value !== null);
        const logged = loggedPts.length;
        const last = loggedPts[loggedPts.length - 1];
        return (
          <div key={k} className="rounded-xl border border-slate-700 bg-slate-800/30 p-3" data-testid={`habit-chart-${k}`}>
            <div className="flex justify-between text-sm mb-1">
              <span className="font-semibold" style={{ color: meta.color }}>{meta.label}</span>
              <span className="text-xs text-gray-400">goal met {h.days_met}/{h.points.length} days</span>
            </div>
            {last && (
              <div className="text-xs text-gray-300 mb-1">
                Latest: <b>{last.value?.toLocaleString()} {meta.unit}</b> on {fmt(last.date)} {last.met && <span className="text-emerald-300">· goal met</span>}
              </div>
            )}
            {logged === 0 ? (
              <p className="text-xs text-gray-500 py-6 text-center">Nothing logged in this period.</p>
            ) : (
              <div className="h-32">
                <ResponsiveContainer>
                  <LineChart data={h.points}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="date" tickFormatter={fmt} stroke="#64748b" fontSize={10} minTickGap={20} />
                    <YAxis stroke="#64748b" fontSize={10} width={36} />
                    <Tooltip contentStyle={{ backgroundColor: 'var(--glass-strong)', border: '1px solid var(--glass-border)', borderRadius: 12, color: 'rgb(var(--c-n-100))', backdropFilter: 'blur(12px)', fontSize: 12 }}
                      labelFormatter={(d) => fmt(String(d))} formatter={(v) => [`${v} ${meta.unit}`, meta.label]} />
                    {goal && <ReferenceLine y={goal} stroke={meta.color} strokeDasharray="4 4" strokeOpacity={0.6} />}
                    {k === 'sleep' && <ReferenceLine y={series.goals.sleep_min} stroke={meta.color} strokeDasharray="4 4" strokeOpacity={0.5} />}
                    {k === 'caffeine' && <ReferenceLine y={series.goals.caffeine_limit} stroke="#ef4444" strokeDasharray="4 4" strokeOpacity={0.6} />}
                    <Line type="monotone" dataKey="value" stroke={meta.color} strokeWidth={2} dot={{ r: 2 }} connectNulls />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};

export const MoodStrip = ({ mood }: { mood: NonNullable<Profile['mood']> }) => (
  <div>
    {mood.days.length === 0 ? (
      <p className="text-sm text-gray-500">No check-ins in the last two weeks.</p>
    ) : (
      <div className="flex flex-wrap gap-2">
        {mood.days.map((d) => (
          <div key={d.date} className="rounded-lg border border-slate-700 px-2 py-1.5 text-center min-w-[78px]">
            <div className="text-[10px] text-gray-500">{fmt(d.date)}</div>
            <div className="text-sm font-semibold capitalize" style={{ color: emotionColor(d.main_feeling) }}>{d.main_feeling}</div>
            <div className="text-[10px] text-gray-400">{d.tone}</div>
          </div>
        ))}
      </div>
    )}
    <p className="text-[11px] text-gray-500 mt-2">{mood.note}</p>
  </div>
);

export const UserLink = ({ username, children }: { username: string; children?: ReactNode }) => (
  <Link to={`/u/${username}`} className="hover:underline">{children ?? `@${username}`}</Link>
);
