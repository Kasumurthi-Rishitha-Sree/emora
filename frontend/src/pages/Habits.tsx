import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Sparkles, Trash2, Target, TrendingUp } from 'lucide-react';
import { habitsApi, type HabitKind, type HabitSeries, type HabitToday } from '../api/community';
import { errorMessage } from '../api/client';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { PageSkeleton } from '../components/Skeleton';
import { GlassCard, Notice, PageShell, SmallButton, inputCls } from '../components/ui';
import { HABIT_META, HabitCharts, LevelRing, XpBar } from '../components/community';

const QUICK: Record<HabitKind, { label: string; value: number; tag?: string }[]> = {
  water: [{ label: '+250 ml', value: 250 }, { label: '+500 ml', value: 500 }],
  sleep: [{ label: '6 h', value: 6 }, { label: '7 h', value: 7 }, { label: '8 h', value: 8 }],
  exercise: [{ label: '+15 min', value: 15 }, { label: '+30 min', value: 30 }],
  caffeine: [],
  steps: [{ label: '+1,000', value: 1000 }, { label: '+5,000', value: 5000 }],
};

const progressOf = (k: HabitKind, t: HabitToday) => {
  const v = t.totals[k];
  const g = t.goals;
  if (k === 'water') return { pct: v / g.water, text: `${v} / ${g.water} ml` };
  if (k === 'exercise') return { pct: v / g.exercise, text: `${v} / ${g.exercise} min` };
  if (k === 'steps') return { pct: v / g.steps, text: `${v.toLocaleString()} / ${g.steps.toLocaleString()}` };
  if (k === 'sleep') return { pct: v / g.sleep_min, text: `${v} h (aim for ${g.sleep_min}-${g.sleep_max} h)` };
  return { pct: v / g.caffeine_limit, text: `${v} / ${g.caffeine_limit} mg limit` };
};

export const Habits = () => {
  const [today, setToday] = useState<HabitToday | null>(null);
  const [series, setSeries] = useState<HabitSeries | null>(null);
  const [days, setDays] = useState(30);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [custom, setCustom] = useState<Record<HabitKind, string>>({ water: '', sleep: '', exercise: '', caffeine: '', steps: '' });
  const [goals, setGoals] = useState<{ water: string; exercise: string; steps: string } | null>(null);

  const load = useCallback(() => {
    habitsApi.today().then(setToday).catch((e) => setError(errorMessage(e)));
    habitsApi.trends(days).then(setSeries).catch((e) => setError(errorMessage(e)));
  }, [days]);
  useEffect(load, [load]);

  const log = async (kind: HabitKind, value: number, label?: string) => {
    setNotice(null);
    try {
      const r = await habitsApi.log(kind, value, label);
      setToday(r);
      if (r.xp_gained) setNotice(r.xp_gained > 0 ? `+${r.xp_gained} XP` : `${r.xp_gained} XP`);
      habitsApi.trends(days).then(setSeries).catch(() => undefined);
    } catch (e) {
      setNotice(errorMessage(e));
    }
  };

  const remove = async (id: string) => {
    try {
      const r = await habitsApi.remove(id);
      setToday(r);
      if (r.xp_gained) setNotice(r.xp_gained > 0 ? `+${r.xp_gained} XP` : `${r.xp_gained} XP`);
      habitsApi.trends(days).then(setSeries).catch(() => undefined);
    } catch (e) {
      setNotice(errorMessage(e));
    }
  };

  const saveGoals = async () => {
    if (!goals) return;
    try {
      await habitsApi.setGoals({ water: Number(goals.water), exercise: Number(goals.exercise), steps: Number(goals.steps) });
      setGoals(null);
      load();
    } catch (e) {
      setNotice(errorMessage(e));
    }
  };

  if (error) return <PageShell title="Habits"><ErrorDisplay message={error} onRetry={load} /></PageShell>;
  if (!today) return <PageShell title="Habits"><PageSkeleton /></PageShell>;

  return (
    <PageShell title="Habits" subtitle="Log water, sleep, exercise, caffeine and steps. The closer you get to a healthy goal, the more XP you earn.">
      <div className="rounded-2xl border border-cyan-400/30 bg-slate-900/60 p-4 mb-4 flex flex-wrap items-center gap-4" data-testid="habit-xp-card">
        <LevelRing level={today.progress.level} progress={today.progress.progress} />
        <div className="flex-1 min-w-[220px]">
          <div className="flex items-center gap-2 text-white font-semibold">
            <Sparkles size={16} className="text-cyan-300" />
            <span data-testid="xp-today">{today.progress.xp_today} XP today</span>
            <span className="text-xs text-gray-400 font-normal">(max {today.progress.daily_cap}) · {today.progress.xp} XP in total</span>
          </div>
          <XpBar p={today.progress} />
          <div className="text-xs text-gray-400 mt-1">
            From habits today:{' '}
            <span className="text-white">
              {(() => {
                const v = Object.values(today.xp).map((x) => x?.xp ?? 0);
                const plus = v.filter((x) => x > 0).reduce((a, b) => a + b, 0);
                const minus = Math.max(v.filter((x) => x < 0).reduce((a, b) => a + b, 0), -15);
                return (v.length ? 5 : 0) + plus + minus;
              })()} XP
            </span>
            {' '}(5 for logging + each habit below)
          </div>
        </div>
      </div>
      {notice && (
        <div className="mb-4">
          <Notice tone={notice.startsWith('+') ? 'ok' : 'warn'}>{notice.startsWith('-') ? `${notice}: too much caffeine or too little sleep takes a little away.` : notice}</Notice>
        </div>
      )}
      <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4 mb-6">
        {(Object.keys(HABIT_META) as HabitKind[]).map((k) => {
          const meta = HABIT_META[k];
          const Icon = meta.icon;
          const p = progressOf(k, today);
          const met = today.met[k];
          const over = k === 'caffeine' && today.totals.caffeine > today.goals.caffeine_limit;
          return (
            <div key={k} className="rounded-2xl border border-slate-700 bg-slate-900/60 p-4" data-testid={`habit-${k}`}>
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2 font-semibold" style={{ color: meta.color }}>
                  <Icon size={18} /> {meta.label}
                </div>
                {met && (
                  <span className="text-xs text-emerald-300 flex items-center gap-1">
                    <CheckCircle2 size={14} /> {k === 'caffeine' ? 'within limit' : 'goal met'}
                  </span>
                )}
                {over && <span className="text-xs text-red-300">over the limit</span>}
              </div>
              {today.xp[k] && (
                <div className={`text-xs mb-1 font-semibold ${today.xp[k]!.xp > 0 ? 'text-cyan-300' : today.xp[k]!.xp < 0 ? 'text-red-300' : 'text-gray-400'}`} data-testid={`habit-xp-${k}`}>
                  {today.xp[k]!.xp > 0 ? '+' : ''}{today.xp[k]!.xp} XP <span className="font-normal text-gray-400">· {today.xp[k]!.why}</span>
                </div>
              )}
              <div className="h-2 rounded-full bg-slate-800 overflow-hidden mb-1">
                <div className="h-full transition-all" style={{ width: `${Math.min(100, Math.round(p.pct * 100))}%`, background: over ? '#ef4444' : meta.color }} />
              </div>
              <div className="text-xs text-gray-400 mb-3">{p.text}</div>
              <div className="flex flex-wrap gap-2">
                {k === 'caffeine'
                  ? Object.entries(today.caffeine_presets).map(([name, mg]) => (
                      <SmallButton key={name} onClick={() => void log('caffeine', mg, name)}>
                        {name}{mg ? ` (${mg} mg)` : ''}
                      </SmallButton>
                    ))
                  : QUICK[k].map((q) => (
                      <SmallButton key={q.label} onClick={() => void log(k, q.value)}>
                        {q.label}
                      </SmallButton>
                    ))}
              </div>
              <form
                className="flex gap-2 mt-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  const v = Number(custom[k]);
                  if (v > 0) {
                    void log(k, v);
                    setCustom({ ...custom, [k]: '' });
                  }
                }}
              >
                <input type="number" min={0} step="any" aria-label={`${meta.label} amount`} placeholder={`amount (${meta.unit || 'steps'})`}
                  value={custom[k]} onChange={(e) => setCustom({ ...custom, [k]: e.target.value })} className={`${inputCls} !py-1 text-sm`} />
                <SmallButton type="submit" tone="accent">Log</SmallButton>
              </form>
            </div>
          );
        })}
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <GlassCard title="Trends" icon={<TrendingUp size={20} />} className="lg:col-span-2"
          right={<div className="flex gap-1">{[7, 30, 90].map((d) => <SmallButton key={d} tone={d === days ? 'accent' : 'default'} onClick={() => setDays(d)}>{d} days</SmallButton>)}</div>}>
          {series ? <HabitCharts series={series} /> : <LoadingSpinner />}
          <p className="text-xs text-gray-500 mt-3">Dashed lines show your goal (sleep: 7 h minimum; caffeine: 400 mg limit).</p>
        </GlassCard>

        <div className="space-y-6">
          <GlassCard title="Today's entries">
            {today.logs.length === 0 ? (
              <p className="text-sm text-gray-400">Nothing logged yet today.</p>
            ) : (
              <ul className="space-y-1 text-sm">
                {today.logs.map((l) => (
                  <li key={l.id} className="flex items-center justify-between text-gray-300">
                    <span>
                      <span style={{ color: HABIT_META[l.kind].color }}>{HABIT_META[l.kind].label}</span> {l.value} {HABIT_META[l.kind].unit}
                      {l.label ? ` · ${l.label}` : ''}
                    </span>
                    <button onClick={() => void remove(l.id)} aria-label={`Delete ${HABIT_META[l.kind].label} entry`} className="text-gray-500 hover:text-red-300">
                      <Trash2 size={14} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </GlassCard>
          <GlassCard title="Your goals" icon={<Target size={20} />}>
            {goals ? (
              <div className="space-y-2 text-sm">
                {(['water', 'exercise', 'steps'] as const).map((g) => (
                  <label key={g} className="flex items-center justify-between gap-2 text-gray-300">
                    {HABIT_META[g].label}
                    <input type="number" value={goals[g]} onChange={(e) => setGoals({ ...goals, [g]: e.target.value })} className={`${inputCls} !py-1 !w-28`} />
                  </label>
                ))}
                <div className="flex gap-2 pt-1">
                  <SmallButton tone="accent" onClick={() => void saveGoals()}>Save goals</SmallButton>
                  <SmallButton onClick={() => setGoals(null)}>Cancel</SmallButton>
                </div>
                <p className="text-[11px] text-gray-500">Water 1,000-4,000 ml · exercise 10-120 min · steps 2,000-20,000.</p>
              </div>
            ) : (
              <div className="text-sm text-gray-300 space-y-1">
                <div>Water: {today.goals.water} ml</div>
                <div>Sleep: {today.goals.sleep_min}-{today.goals.sleep_max} hours</div>
                <div>Exercise: {today.goals.exercise} minutes</div>
                <div>Caffeine: at most {today.goals.caffeine_limit} mg</div>
                <div>Steps: {today.goals.steps.toLocaleString()}</div>
                <SmallButton onClick={() => setGoals({ water: String(today.goals.water), exercise: String(today.goals.exercise), steps: String(today.goals.steps) })}>
                  Change goals
                </SmallButton>
                <p className="text-[11px] text-gray-500 pt-1">
                  How habit XP works: water, exercise and steps earn up to 10 XP each, in proportion to your goal (half the goal = 5 XP). Sleep: 7-9 hours = 10 XP, 6-7 or 9-10 hours = 5, under 5 hours = -5. Caffeine: at or under 400 mg (the FDA's general limit for healthy adults) = 5 XP, over it = -5, over 600 mg = -10. Habits can take away at most 15 XP a day, and your level never goes down below 1.
                </p>
              </div>
            )}
          </GlassCard>
        </div>
      </div>
    </PageShell>
  );
};
