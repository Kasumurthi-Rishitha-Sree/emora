import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity as ActivityIcon, BookOpen, Brain, FileText, Flame, HeartHandshake, HeartPulse, Leaf, ShieldCheck, Smile, Trophy } from 'lucide-react';
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from 'recharts';
import { dashboardApi, reachOutApi, wellnessApi, Dashboard as DashboardData, type ReachOutSummary } from '../api';
import { errorMessage } from '../api/client';
import type { Activity } from '../api/types';
import { CheckInWidget } from '../components/CheckInWidget';
import { ReportDownload } from '../components/ReportDownload';
import { LevelRing, XpBar } from '../components/community';
import { socialApi, type MyCommunity } from '../api/community';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { PageSkeleton } from '../components/Skeleton';
import { EmotionChip, GlassCard, Notice, PageShell, Pill, SourceBadge, Unavailable } from '../components/ui';
import { VALENCE_COLORS, fmtDate } from '../utils/theme';
import { useLang } from '../context/LanguageContext';
import { useCached } from '../hooks/useCached';

export const Dashboard = () => {
  const { t } = useLang();
  const dash = useCached<DashboardData>('dashboard', dashboardApi.get);
  const data = dash.data;
  const [recs, setRecs] = useState<Activity[] | null>(null);
  const error = dash.error;
  const [recError, setRecError] = useState<string | null>(null);
  const [community, setCommunity] = useState<MyCommunity | null>(null);
  const [reach, setReach] = useState<ReachOutSummary | null>(null);

  const load = useCallback(() => {
    socialApi.me().then(setCommunity).catch(() => undefined);
    reachOutApi.summary().then(setReach).catch(() => undefined);
    wellnessApi
      .recommendations()
      .then((r) => setRecs(r.items.slice(0, 3)))
      .catch((e) => setRecError(errorMessage(e)));
  }, []);

  useEffect(load, [load]);

  if (error) return <PageShell title="Dashboard"><ErrorDisplay message={error} onRetry={load} /></PageShell>;
  if (!data) return <PageShell title="Dashboard"><PageSkeleton /></PageShell>;

  const hour = new Date().getHours();
  const greet = t(hour < 12 ? 'greet.morning' : hour < 17 ? 'greet.afternoon' : 'greet.evening');

  return (
    <PageShell title={`${greet}, ${data.user.display_name}`} subtitle="Your space to check in, reflect and look after yourself.">
      <div className="grid lg:grid-cols-3 gap-6">
        <GlassCard title={data.checkin.today ? t('dash.checkAgain') : t('dash.howFeeling')} icon={<Smile size={20} />} className="lg:col-span-2">
          {data.checkin.latest && (
            <div className="mb-4 text-sm text-gray-400 flex flex-wrap items-center gap-2">
              Last check-in {fmtDate(data.checkin.latest.created_at)}:
              {data.checkin.latest.emotions.map((e) => <EmotionChip key={e} emotion={e} small />)}
              {data.checkin.latest.intensity && <span>({data.checkin.latest.intensity}/5)</span>}
            </div>
          )}
          <CheckInWidget onSaved={() => { void dash.reload(); load(); }} />
        </GlassCard>

        <div className="space-y-6">
          <GlassCard title="Streak" icon={<Flame size={20} />} delay={0.05}>
            <div className="text-4xl font-bold text-white">{data.checkin.streak_days}</div>
            <div className="text-sm text-gray-400">{data.checkin.streak_days === 1 ? 'day' : 'days'} in a row with a check-in</div>
          </GlassCard>
          {community && (
            <GlassCard title="Level & XP" icon={<Trophy size={20} />} delay={0.06} right={<Link to="/community" className="text-xs text-cyan-300 underline">Community</Link>}>
              <div className="flex items-center gap-3">
                <LevelRing level={community.progress.level} progress={community.progress.progress} size={60} />
                <div className="flex-1">
                  <div className="text-sm text-gray-300">{community.progress.xp_today} XP today · {community.progress.badges.length} badges</div>
                  <XpBar p={community.progress} />
                </div>
              </div>
            </GlassCard>
          )}
          <GlassCard title="Your report" icon={<FileText size={20} />} delay={0.08}>
            <ReportDownload />
          </GlassCard>
          {reach && (
            <GlassCard title={t('dash.reached')} icon={<HeartHandshake size={20} />} delay={0.07}>
              <div className="text-4xl font-bold text-white" data-testid="dash-reach">{reach.week.count}</div>
              <div className="text-sm text-gray-400">{reach.week.count === 1 ? t('dash.reachedTime') : t('dash.reachedTimes')}</div>
              {reach.nudges[0] && <p className="text-sm text-gray-300 mt-2">{t('reach.nudge').replace('{name}', reach.nudges[0].name)}</p>}
              <Link to="/reach-out" className="text-sm text-cyan-300 hover:text-cyan-100 underline mt-3 inline-block">{t('dash.helpSay')}</Link>
            </GlassCard>
          )}
          <GlassCard title={t('dash.safetyNet')} icon={<ShieldCheck size={20} />} delay={0.1}>
            {data.safety_net.contacts_ready > 0 ? (
              <p className="text-sm text-gray-300">
                {data.safety_net.contacts_ready} confirmed trusted {data.safety_net.contacts_ready === 1 ? 'contact' : 'contacts'} will be alerted if you press SOS.
              </p>
            ) : (
              <Notice tone="warn">
                {data.safety_net.contacts_total
                  ? 'Your trusted contacts have not confirmed yet, so SOS cannot alert anyone.'
                  : 'No trusted contacts yet. Add someone so SOS can alert them.'}
              </Notice>
            )}
            <Link to="/contacts" className="text-sm text-cyan-300 hover:text-cyan-100 underline mt-3 inline-block">{t('dash.manageContacts')}</Link>
          </GlassCard>
        </div>

        <GlassCard title="This week" icon={<ActivityIcon size={20} />} right={<SourceBadge kind="computed" />} className="lg:col-span-2" delay={0.1}>
          {data.week.sufficiency.days_with_data === 0 ? (
            <p className="text-sm text-gray-400">No check-ins or analysed journal entries this week yet.</p>
          ) : (
            <>
              <div className="h-48">
                <ResponsiveContainer>
                  <BarChart data={data.week.timeline}>
                    <XAxis dataKey="date" stroke="#64748b" fontSize={11} tickFormatter={(d) => d.slice(5)} />
                    <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: 'var(--glass-strong)', border: '1px solid var(--glass-border)', borderRadius: 12, color: 'rgb(var(--c-n-100))', backdropFilter: 'blur(12px)' }} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="pleasant" stackId="a" fill={VALENCE_COLORS.pleasant} maxBarSize={48} />
                    <Bar dataKey="unpleasant" stackId="a" fill={VALENCE_COLORS.unpleasant} maxBarSize={48} />
                    <Bar dataKey="other" stackId="a" fill={VALENCE_COLORS.other} maxBarSize={48} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {!data.week.sufficiency.enough_for_trends && (
                <p className="text-xs text-gray-500 mt-2">Only {data.week.sufficiency.days_with_data} day(s) of data, too few to call it a trend.</p>
              )}
              <ul className="mt-3 space-y-1 text-sm text-gray-300">
                {data.week.observations.map((o) => <li key={o}>• {o}</li>)}
              </ul>
            </>
          )}
          <Link to="/insights" className="text-sm text-cyan-300 hover:text-cyan-100 underline mt-3 inline-block">Open insights</Link>
        </GlassCard>

        <GlassCard title="Suggested for you" icon={<Leaf size={20} />} delay={0.15}>
          {recError && <Notice tone="bad">{recError}</Notice>}
          {!recs && !recError && <LoadingSpinner />}
          <div className="space-y-3">
            {recs?.map((r) => (
              <Link key={r.activity_id} to={r.link || `/wellness?activity=${r.activity_id}`} className="block p-3 rounded-lg border border-slate-700 hover:border-slate-500 bg-slate-800/40">
                <div className="font-semibold text-white text-sm">{r.title}</div>
                <div className="text-xs text-gray-400">{r.reason}</div>
              </Link>
            ))}
          </div>
        </GlassCard>

        <GlassCard title="Journal" icon={<BookOpen size={20} />} right={<Pill>{data.journal.total} entries</Pill>} className="lg:col-span-2" delay={0.15}>
          {data.journal.recent.length === 0 ? (
            <p className="text-sm text-gray-400">You have not written anything yet. Writing for a few minutes can help untangle a busy mind.</p>
          ) : (
            <div className="space-y-3">
              {data.journal.recent.map((j) => (
                <Link key={j.id} to={`/journal/${j.id}`} className="block p-3 rounded-lg border border-slate-700 hover:border-slate-500 bg-slate-800/40">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-white">{j.title}</span>
                    <span className="text-xs text-gray-500">{fmtDate(j.updated_at)}</span>
                  </div>
                  <div className="text-sm text-gray-400 truncate">{j.preview || '(empty)'}</div>
                  {j.emotions && (
                    <div className="flex flex-wrap gap-1 mt-2">
                      {[j.emotions.primary, ...j.emotions.secondary].map((e) => <EmotionChip key={e} emotion={e} small />)}
                    </div>
                  )}
                </Link>
              ))}
            </div>
          )}
          <Link to="/journal" className="text-sm text-cyan-300 hover:text-cyan-100 underline mt-3 inline-block">Write in your journal</Link>
        </GlassCard>

        <div className="space-y-6">
          <GlassCard title="Last assessment" icon={<Brain size={20} />} delay={0.2}>
            {data.last_assessment ? (
              <>
                <div className="text-xs text-gray-500 mb-2">{fmtDate(data.last_assessment.completed_at)}</div>
                <p className="text-sm text-gray-300">{data.last_assessment.summary}</p>
              </>
            ) : (
              <p className="text-sm text-gray-400">No assessments yet.</p>
            )}
            <Link to="/session" className="text-sm text-cyan-300 hover:text-cyan-100 underline mt-3 inline-block">Start a session</Link>
          </GlassCard>
          <GlassCard title="Stress evaluation" icon={<HeartPulse size={20} />} delay={0.25}>
            {data.stress.available ? (
              <p className="text-sm text-gray-300">Stress Evaluator V2 ({data.stress.version}) is available.</p>
            ) : (
              <Unavailable title={data.stress.message || 'Stress evaluation not available'} message="Stress Evaluator V2 (a validated stress model) is not connected yet. Live sessions show a separate, labelled emotional strain estimate." />
            )}
          </GlassCard>
        </div>
      </div>
    </PageShell>
  );
};
