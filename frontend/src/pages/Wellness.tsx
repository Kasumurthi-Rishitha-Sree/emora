import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Clock, Leaf, Play, X } from 'lucide-react';
import { wellnessApi } from '../api';
import { errorMessage } from '../api/client';
import type { Activity } from '../api/types';
import { BreathingExercise, GroundingExercise, TimedExercise } from '../components/Exercises';
import { WhyItWorks } from '../components/WhyItWorks';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { GlassCard, Notice, PageShell, Pill, SmallButton } from '../components/ui';
import { fmtDate } from '../utils/theme';

export const Wellness = () => {
  const [params, setParams] = useSearchParams();
  const [recs, setRecs] = useState<Activity[] | null>(null);
  const [catalog, setCatalog] = useState<Activity[]>([]);
  const [personal, setPersonal] = useState(false);
  const [history, setHistory] = useState<{ id: string; title: string; action: string; created_at: string }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<Activity | null>(null);
  const [completed, setCompleted] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    wellnessApi
      .recommendations()
      .then((r) => {
        setRecs(r.items);
        setCatalog(r.catalog);
        setPersonal(r.has_personal_context);
        const wanted = params.get('activity');
        if (wanted) {
          const a = r.catalog.find((c) => c.activity_id === wanted);
          if (a) open(a);
          setParams({}, { replace: true });
        }
      })
      .catch((e) => setError(errorMessage(e)));
    wellnessApi.history().then((h) => setHistory(h.items.slice(0, 10))).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(load, [load]);

  /** Refresh suggestions and history without re-reading the ?activity= link (which would reopen it). */
  const refresh = useCallback(() => {
    wellnessApi
      .recommendations()
      .then((r) => {
        setRecs(r.items);
        setCatalog(r.catalog);
        setPersonal(r.has_personal_context);
      })
      .catch((e) => setError(errorMessage(e)));
    wellnessApi.history().then((h) => setHistory(h.items.slice(0, 10))).catch(() => undefined);
  }, []);

  const [feedback, setFeedback] = useState<'helped' | 'not_helpful' | null>(null);
  const record = (a: Activity, action: 'started' | 'completed' | 'dismissed' | 'snoozed' | 'helped' | 'not_helpful') =>
    wellnessApi
      .record({ activity_id: a.activity_id, action, source: 'wellness', reason: a.reason || undefined, snooze_minutes: action === 'snoozed' ? 60 : undefined })
      .catch((e) => setNotice(`Could not record this: ${errorMessage(e)}`));

  const open = (a: Activity) => {
    setActive(a);
    setCompleted(false);
    setFeedback(null);
    void record(a, 'started');
  };

  const done = useCallback(() => {
    setCompleted(true);
    setActive((a) => {
      if (a) void record(a, 'completed').then(() => wellnessApi.history().then((h) => setHistory(h.items.slice(0, 10))).catch(() => undefined));
      return a;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const skip = async (a: Activity, action: 'dismissed' | 'snoozed') => {
    await record(a, action);
    setNotice(action === 'snoozed' ? `We'll hold off on “${a.title}” for an hour.` : `Okay, “${a.title}” won't be suggested today.`);
    refresh();
  };

  return (
    <PageShell title="Wellness" subtitle="Small, practical things you can do right now.">
      {error && <ErrorDisplay message={error} onRetry={load} />}
      {notice && (
        <div className="mb-4">
          <Notice>{notice}</Notice>
        </div>
      )}
      <div className="grid lg:grid-cols-3 gap-6">
        <GlassCard title={personal ? 'Suggested for you' : 'Good places to start'} icon={<Leaf size={20} />} className="lg:col-span-2">
          {!recs && !error && <LoadingSpinner />}
          {!personal && recs && <p className="text-sm text-gray-400 mb-4">Check in or write in your journal and suggestions will reflect how you are feeling.</p>}
          <div className="grid md:grid-cols-2 gap-4">
            {recs?.map((a) => (
              <div key={a.activity_id} className="rounded-xl border border-slate-700 bg-slate-800/40 p-4 flex flex-col">
                <div className="flex items-start justify-between gap-2">
                  <div className="font-semibold text-white">{a.title}</div>
                  {a.minutes > 0 && (
                    <Pill>
                      <Clock size={11} /> {a.minutes} min
                    </Pill>
                  )}
                </div>
                <p className="text-sm text-gray-300 mt-1 flex-1">{a.description}</p>
                <p className="text-xs text-gray-500 mt-2">{a.reason}</p>
                {a.personal_note && <p className="text-xs text-emerald-300/90 mt-1">{a.personal_note}</p>}
                <WhyItWorks activity={a} />
                <div className="flex flex-wrap gap-2 mt-3">
                  <SmallButton tone="accent" onClick={() => open(a)}>
                    <Play size={14} /> Start
                  </SmallButton>
                  <SmallButton onClick={() => void skip(a, 'snoozed')}>Later</SmallButton>
                  <SmallButton onClick={() => void skip(a, 'dismissed')}>Not today</SmallButton>
                </div>
              </div>
            ))}
          </div>
        </GlassCard>

        <div className="space-y-6">
          <GlassCard title="All activities">
            <div className="space-y-2">
              {catalog.map((a) => (
                <button key={a.activity_id} onClick={() => open(a)} className="w-full text-left p-2 rounded-lg border border-slate-800 hover:border-slate-600 text-sm text-gray-200 flex justify-between">
                  <span>{a.title}</span>
                  <span className="text-gray-500">{a.minutes ? `${a.minutes} min` : ''}</span>
                </button>
              ))}
            </div>
          </GlassCard>
          <GlassCard title="Recently">
            {history.length === 0 ? (
              <p className="text-sm text-gray-400">Nothing yet.</p>
            ) : (
              <ul className="space-y-1 text-sm">
                {history.map((h) => (
                  <li key={h.id} className="flex justify-between gap-2 text-gray-300">
                    <span>{h.title}</span>
                    <span className="text-gray-500 text-xs">
                      {h.action === 'not_helpful' ? 'not helpful' : h.action} · {fmtDate(h.created_at, { dateStyle: 'short', timeStyle: 'short' })}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </GlassCard>
        </div>
      </div>

      <AnimatePresence>
        {active && (
          <motion.div className="fixed inset-0 z-[250] bg-black/70 backdrop-blur-md flex items-center justify-center p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <motion.div initial={{ scale: 0.95 }} animate={{ scale: 1 }} role="dialog" aria-modal="true" aria-label={active.title} className="w-full max-w-lg bg-slate-900/95 border border-cyan-500/40 rounded-2xl p-6 relative">
              <button aria-label="Close" onClick={() => setActive(null)} className="absolute top-4 right-4 text-gray-400 hover:text-white">
                <X size={20} />
              </button>
              <h3 className="text-2xl font-bold text-cyan-300 mb-1">{active.title}</h3>
              <p className="text-sm text-gray-400">{active.description}</p>
              <WhyItWorks activity={active} />
              {active.activity_id === 'box_breathing' ? (
                <BreathingExercise onDone={done} />
              ) : active.activity_id === 'grounding_54321' ? (
                <GroundingExercise onDone={done} />
              ) : active.activity_id === 'talk_to_emora' ? (
                <div className="py-6 text-center">
                  <Link to="/session" onClick={done} className="px-4 py-2 rounded-lg border border-cyan-400 text-cyan-300">
                    Open the companion
                  </Link>
                </div>
              ) : active.activity_id === 'professional_support' ? (
                <div className="py-6 text-center">
                  <Link to="/consultation" onClick={done} className="px-4 py-2 rounded-lg border border-cyan-400 text-cyan-300">
                    Find support near you
                  </Link>
                </div>
              ) : (
                <>
                  <TimedExercise activity={active} onDone={done} />
                  {active.link === '/journal' && (
                    <div className="text-center mb-4">
                      <Link to="/journal" className="text-sm text-cyan-300 underline">
                        Open your journal
                      </Link>
                    </div>
                  )}
                </>
              )}
              {completed && (
                <div className="border-t border-slate-700 pt-4 space-y-3">
                  {feedback ? (
                    <p className="text-sm text-emerald-300">
                      {feedback === 'helped' ? "Thanks. We'll suggest this more often when you feel like this." : "Thanks. We'll suggest other things first next time."}
                    </p>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm text-gray-300 mr-1">Did this help?</span>
                      <SmallButton tone="accent" onClick={() => { setFeedback('helped'); void record(active, 'helped'); }}>
                        Yes, it helped
                      </SmallButton>
                      <SmallButton onClick={() => { setFeedback('not_helpful'); void record(active, 'not_helpful'); }}>Not really</SmallButton>
                    </div>
                  )}
                  <div className="flex justify-between items-center">
                    <span className="text-emerald-300 text-sm">Marked as completed.</span>
                    <SmallButton tone="accent" onClick={() => { setActive(null); refresh(); }}>
                      Close
                    </SmallButton>
                  </div>
                </div>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </PageShell>
  );
};
