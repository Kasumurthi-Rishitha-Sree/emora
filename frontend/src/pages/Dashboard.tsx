import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Brain, HeartHandshake, ShieldCheck, Smile } from 'lucide-react';
import { dashboardApi, reachOutApi, Dashboard as DashboardData, type ReachOutSummary } from '../api';
import { errorMessage } from '../api/client';
import { CheckInWidget } from '../components/CheckInWidget';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { EmotionChip, GlassCard, Notice, PageShell } from '../components/ui';
import { fmtDate } from '../utils/theme';
import { useLang } from '../context/LanguageContext';

/** Prototype home: a quick check-in, a way into the live session, the last result and the safety net. */
export const Dashboard = () => {
  const { t } = useLang();
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reach, setReach] = useState<ReachOutSummary | null>(null);

  const load = useCallback(() => {
    setError(null);
    dashboardApi.get().then(setData).catch((e) => setError(errorMessage(e)));
    reachOutApi.summary().then(setReach).catch(() => undefined);
  }, []);

  useEffect(load, [load]);

  if (error) return <PageShell title="Dashboard"><ErrorDisplay message={error} onRetry={load} /></PageShell>;
  if (!data) return <PageShell title="Dashboard"><LoadingSpinner /></PageShell>;

  const hour = new Date().getHours();
  const greet = t(hour < 12 ? 'greet.morning' : hour < 17 ? 'greet.afternoon' : 'greet.evening');
  const last = data.last_assessment;
  const strain = last?.strain && last.strain.status === 'ok' ? last.strain : null;

  return (
    <PageShell title={`${greet}, ${data.user.display_name}`} subtitle={t('dash.subtitle')}>
      <div className="grid lg:grid-cols-3 gap-6">
        <GlassCard title={data.checkin.today ? t('dash.checkAgain') : t('dash.howFeeling')} icon={<Smile size={20} />} className="lg:col-span-2">
          {data.checkin.latest && (
            <div className="mb-4 text-sm text-gray-400 flex flex-wrap items-center gap-2">
              Last check-in {fmtDate(data.checkin.latest.created_at)}:
              {data.checkin.latest.emotions.map((e) => <EmotionChip key={e} emotion={e} small />)}
              {data.checkin.latest.intensity && <span>({data.checkin.latest.intensity}/5)</span>}
            </div>
          )}
          <CheckInWidget onSaved={load} />
        </GlassCard>

        <div className="space-y-6">
          <GlassCard title={t('dash.liveSession')} icon={<Brain size={20} />} delay={0.05}>
            {last ? (
              <>
                <div className="text-xs text-gray-500 mb-2">{t('dash.lastSession')} {fmtDate(last.completed_at)}</div>
                {strain && (
                  <div className="text-3xl font-bold text-gray-100" data-testid="last-strain">
                    {strain.score} <span className="text-sm font-medium capitalize text-gray-400">{strain.level} strain</span>
                  </div>
                )}
                {last.comparison && <p className="text-sm text-gray-300 mt-1">{last.comparison.message}</p>}
              </>
            ) : (
              <p className="text-sm text-gray-400">{t('dash.liveIntro')}</p>
            )}
            <Link to="/session" className="mt-4 inline-flex items-center justify-center w-full rounded-xl py-2.5 font-semibold bg-cyan-500 text-onaccent hover:bg-cyan-600 shadow-soft">
              {t('dash.startSession')}
            </Link>
          </GlassCard>

          {reach && (
            <GlassCard title={t('dash.reached')} icon={<HeartHandshake size={20} />} delay={0.07}>
              <div className="text-3xl font-bold text-gray-100" data-testid="dash-reach">{reach.week.count}</div>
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
      </div>
    </PageShell>
  );
};
