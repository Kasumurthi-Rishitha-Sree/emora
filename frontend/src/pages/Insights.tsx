import { useCallback, useEffect, useState } from 'react';
import { BarChart3, Brain, Download, HeartPulse, Leaf, Sparkles } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { insightsApi } from '../api';
import { errorMessage } from '../api/client';
import type { EmotionCount, Insights as InsightsData } from '../api/types';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { GlassCard, Notice, PageShell, Pill, SmallButton, SourceBadge, Unavailable } from '../components/ui';
import { VALENCE_COLORS, emotionColor, fmtDate } from '../utils/theme';

const RANGES = [7, 30, 90, 365];
// one quiet hue in several shades, told apart by dash pattern as well as tone
const SERIES = ['#6f66e0', '#9a93ee', '#4d45b0', '#b9b5d6', '#7f7b99'];
const DASHES = ['', '6 4', '2 3', '10 4 2 4', '4 2'];
const SOURCE_LABEL: Record<string, string> = { 'check-in': 'Check-in', journal: 'Journal', 'live session': 'Live session' };
const fmtDay = (iso: string, long = false) => {
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, long ? { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' } : { day: 'numeric', month: 'short' });
};
const tooltipStyle = { backgroundColor: 'var(--glass-strong)', border: '1px solid var(--glass-border)', borderRadius: 12, color: 'rgb(var(--c-n-100))', backdropFilter: 'blur(12px)' };

const FrequencyChart = ({ data }: { data: EmotionCount[] }) => (
  <div className="h-56">
    <ResponsiveContainer>
      <BarChart data={data.slice(0, 10)} layout="vertical" margin={{ left: 20 }}>
        <XAxis type="number" stroke="#64748b" fontSize={11} allowDecimals={false} />
        <YAxis type="category" dataKey="emotion" stroke="#94a3b8" fontSize={12} width={90} />
        <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
        <Bar dataKey="count" radius={[0, 4, 4, 0]} maxBarSize={32}>
          {data.slice(0, 10).map((d) => (
            <Cell key={d.emotion} fill={emotionColor(d.emotion)} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  </div>
);

export const Insights = () => {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<InsightsData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<{ text: string; model: string } | null>(null);
  const [summaryState, setSummaryState] = useState<{ loading: boolean; error: string | null }>({ loading: false, error: null });
  const [pdfState, setPdfState] = useState<{ loading: boolean; error: string | null }>({ loading: false, error: null });

  const load = useCallback(() => {
    setError(null);
    setData(null);
    setSummary(null);
    insightsApi.get(days).then(setData).catch((e) => setError(errorMessage(e)));
  }, [days]);

  useEffect(load, [load]);

  const getSummary = async () => {
    setSummaryState({ loading: true, error: null });
    try {
      const r = await insightsApi.summary(days);
      setSummary({ text: r.summary, model: r.model });
      setSummaryState({ loading: false, error: null });
    } catch (e) {
      setSummaryState({ loading: false, error: errorMessage(e) });
    }
  };

  const downloadPdf = async () => {
    setPdfState({ loading: true, error: null });
    try {
      const blob = await insightsApi.pdf(days);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `emora-report-${new Date().toISOString().slice(0, 10)}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
      setPdfState({ loading: false, error: null });
    } catch (e) {
      setPdfState({ loading: false, error: errorMessage(e, 'The PDF could not be generated.') });
    }
  };

  return (
    <PageShell
      title="Insights"
      subtitle="Patterns from your own check-ins, journal and assessments."
      actions={
        <>
          {RANGES.map((r) => (
            <SmallButton key={r} tone={r === days ? 'accent' : 'default'} onClick={() => setDays(r)}>
              {r === 365 ? "1 year" : `${r} days`}
            </SmallButton>
          ))}
          <SmallButton onClick={downloadPdf} disabled={pdfState.loading}>
            <Download size={14} /> {pdfState.loading ? 'Preparing…' : 'PDF report'}
          </SmallButton>
        </>
      }
    >
      {pdfState.error && <ErrorDisplay message={pdfState.error} onRetry={downloadPdf} />}
      {error && <ErrorDisplay message={error} onRetry={load} />}
      {!data && !error && <LoadingSpinner />}
      {data && (
        <div className="grid lg:grid-cols-2 gap-6">
          <GlassCard title="Overview" icon={<BarChart3 size={20} />} right={<SourceBadge kind="computed" />} className="lg:col-span-2">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-4">
              {[
                ['Check-ins', data.sufficiency.checkins],
                ['Journal entries analysed', data.sufficiency.journal_analyzed],
                ['Assessments', data.sufficiency.assessments],
                ['Days with data', data.sufficiency.days_with_data],
              ].map(([label, v]) => (
                <div key={label as string} className="rounded-xl border border-slate-700 bg-slate-800/40 p-4">
                  <div className="text-3xl font-bold text-white">{v}</div>
                  <div className="text-xs text-gray-400">{label}</div>
                </div>
              ))}
            </div>
            {data.sufficiency.days_with_data === 0 ? (
              <Notice>No records in the last {days} days. Check in or write a journal entry to start seeing patterns.</Notice>
            ) : !data.sufficiency.enough_for_trends ? (
              <Notice tone="warn">
                Only {data.sufficiency.days_with_data} day(s) with data. Trends need at least {data.sufficiency.min_days_for_trends} days, so treat what you see as a snapshot.
              </Notice>
            ) : null}
            {data.observations.length > 0 && (
              <ul className="mt-4 space-y-1 text-sm text-gray-300">
                {data.observations.map((o) => (
                  <li key={o}>• {o}</li>
                ))}
              </ul>
            )}
          </GlassCard>

          {data.timeline.length > 0 && (
            <GlassCard title="Emotional balance by day" right={<SourceBadge kind="computed" />} className="lg:col-span-2">
              <div className="h-64">
                <ResponsiveContainer>
                  <BarChart data={data.timeline}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="date" stroke="#64748b" fontSize={11} tickFormatter={(d) => d.slice(5)} />
                    <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="pleasant" stackId="a" fill={VALENCE_COLORS.pleasant} maxBarSize={48} />
                    <Bar dataKey="unpleasant" stackId="a" fill={VALENCE_COLORS.unpleasant} maxBarSize={48} />
                    <Bar dataKey="other" stackId="a" fill={VALENCE_COLORS.other} maxBarSize={48} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <p className="text-xs text-gray-500 mt-2">Counts of emotion labels from check-ins and analysed journal entries. Days without records are left out rather than shown as zero.</p>
              {data.timeline.filter((t) => t.avg_checkin_intensity !== null).length >= 2 && (
                <div className="h-40 mt-4">
                  <ResponsiveContainer>
                    <LineChart data={data.timeline.filter((t) => t.avg_checkin_intensity !== null)}>
                      <XAxis dataKey="date" stroke="#64748b" fontSize={11} tickFormatter={(d) => d.slice(5)} />
                      <YAxis domain={[1, 5]} stroke="#64748b" fontSize={11} />
                      <Tooltip contentStyle={tooltipStyle} />
                      <Line type="monotone" dataKey="avg_checkin_intensity" name="avg check-in intensity" stroke="#6f66e0" dot />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </GlassCard>
          )}

          {data.emotion_lines.days.length > 0 && (
            <GlassCard title="Emotion trends by day" right={<SourceBadge kind="computed" />} className="lg:col-span-2">
              <div className="h-72" data-testid="emotion-trends">
                <ResponsiveContainer>
                  <LineChart data={data.emotion_lines.days}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="date" stroke="#64748b" fontSize={11} tickFormatter={(d) => fmtDay(d)} />
                    <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={tooltipStyle} labelFormatter={(d) => fmtDay(String(d), true)} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    {data.emotion_lines.keys.map((k, i) => (
                      <Line key={k} type="monotone" dataKey={k} stroke={SERIES[i % SERIES.length]} strokeDasharray={DASHES[i % DASHES.length]} strokeWidth={2} dot={{ r: 3 }} connectNulls />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <p className="text-xs text-gray-500 mt-2">{data.emotion_lines.note} Days without records are left out.</p>
              {data.strain_by_day.length > 0 && (
                <div className="h-40 mt-4">
                  <div className="text-xs text-gray-400 mb-1">Average emotional strain estimate per day (saved live sessions)</div>
                  <ResponsiveContainer>
                    <LineChart data={data.strain_by_day}>
                      <XAxis dataKey="date" stroke="#64748b" fontSize={11} tickFormatter={(d) => fmtDay(d)} />
                      <YAxis domain={[0, 100]} stroke="#64748b" fontSize={11} />
                      <Tooltip contentStyle={tooltipStyle} labelFormatter={(d) => fmtDay(String(d), true)} />
                      <Line type="monotone" dataKey="avg_strain" name="strain estimate" stroke="#6f66e0" strokeWidth={2} dot />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </GlassCard>
          )}

          {data.events.length > 0 && (
            <GlassCard title="Emotion timeline" right={<SourceBadge kind="computed" />} className="lg:col-span-2">
              <div className="max-h-80 overflow-y-auto pr-1">
                <table className="w-full text-sm">
                  <thead className="text-xs text-gray-400 sticky top-0 bg-slate-900">
                    <tr>
                      <th className="text-left py-1 font-normal">When</th>
                      <th className="text-left py-1 font-normal">Emotion</th>
                      <th className="text-left py-1 font-normal">From</th>
                      <th className="text-left py-1 font-normal hidden sm:table-cell">Detail</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.events.map((e, i) => (
                      <tr key={`${e.at}-${i}`} className="border-t border-slate-800">
                        <td className="py-1.5 text-gray-300 whitespace-nowrap pr-3">{e.local_time}</td>
                        <td className="py-1.5">
                          {e.emotions.map((em) => (
                            <span key={em} className="mr-2 capitalize" style={{ color: emotionColor(em) }}>{em}</span>
                          ))}
                        </td>
                        <td className="py-1.5 text-gray-400">{SOURCE_LABEL[e.source] || e.source}</td>
                        <td className="py-1.5 text-gray-500 hidden sm:table-cell">{e.detail || ''}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-xs text-gray-500 mt-2">Times are in your time zone ({data.range.timezone}).</p>
            </GlassCard>
          )}

          <GlassCard title="Check-in feelings" right={<SourceBadge kind="computed" />}>
            {data.checkins.count ? (
              <>
                <FrequencyChart data={data.checkins.emotion_frequency} />
                <p className="text-sm text-gray-400 mt-2">
                  {data.checkins.count} check-in{data.checkins.count === 1 ? '' : 's'} · average intensity {data.checkins.avg_intensity ?? 'not recorded'}
                  {data.checkins.avg_intensity !== null && ' / 5'}
                </p>
              </>
            ) : (
              <p className="text-sm text-gray-400">No check-ins in this period.</p>
            )}
          </GlassCard>

          <GlassCard title="Journal emotions" right={<SourceBadge kind="ai" />}>
            {data.journal.analyzed ? (
              <>
                <FrequencyChart data={data.journal.emotion_frequency} />
                <p className="text-xs text-gray-500 mt-2">{data.journal.note}</p>
                <div className="flex flex-wrap gap-2 mt-2">
                  <Pill>{data.journal.confirmed} confirmed</Pill>
                  <Pill>{data.journal.corrected} corrected by you</Pill>
                  <Pill>{data.journal.marked_inaccurate} marked inaccurate</Pill>
                </div>
              </>
            ) : (
              <p className="text-sm text-gray-400">{data.journal.entries_saved} saved entries, none analysed in this period.</p>
            )}
          </GlassCard>

          <GlassCard title="Assessments" icon={<Brain size={20} />} right={<SourceBadge kind="rules" />}>
            {data.assessments.completed ? (
              <div className="space-y-2">
                {data.assessments.items.slice().reverse().map((a) => (
                  <div key={a.id} className="flex items-center justify-between text-sm border-b border-slate-800 pb-2">
                    <span className="text-gray-400">{fmtDate(a.date)}</span>
                    <span className="capitalize text-white">{a.dominant || 'insufficient data'}</span>
                    <Pill tone={a.reliability === 'medium' || a.reliability === 'high' ? 'info' : 'warn'}>{a.reliability}</Pill>
                  </div>
                ))}
                <p className="text-xs text-gray-500">{data.assessments.note}</p>
              </div>
            ) : (
              <p className="text-sm text-gray-400">No completed assessments in this period.</p>
            )}
          </GlassCard>

          <GlassCard title="Stress" icon={<HeartPulse size={20} />}>
            {data.stress.available || data.stress.count ? (
              <div className="space-y-2 text-sm">
                <SourceBadge kind="ml" />
                {data.stress.items.map((s) => (
                  <div key={s.date} className="flex justify-between border-b border-slate-800 pb-1">
                    <span className="text-gray-400">{fmtDate(s.date)}</span>
                    <span className="text-white">{JSON.stringify(s.output)}</span>
                  </div>
                ))}
              </div>
            ) : (
              <Unavailable title={data.stress.message} message="Stress Evaluator V2 (a validated stress model) is not connected. The emotional strain estimate from live sessions above is a separate, labelled estimate." />
            )}
          </GlassCard>

          <GlassCard title="Wellness activities" icon={<Leaf size={20} />} right={<SourceBadge kind="computed" />}>
            <div className="flex flex-wrap gap-2 mb-3">
              <Pill tone="ok">{data.interventions.completed} completed</Pill>
              <Pill>{data.interventions.started} started</Pill>
              <Pill>{data.interventions.snoozed} snoozed</Pill>
              <Pill>{data.interventions.dismissed} dismissed</Pill>
            </div>
            {data.association ? (
              <Notice>
                {data.association.description}: <b>{data.association.with_activity}</b> ({data.association.days_with} days) vs <b>{data.association.without_activity}</b> ({data.association.days_without} days).{' '}
                <span className="text-gray-400">{data.association.caveat}</span>
              </Notice>
            ) : (
              <p className="text-xs text-gray-500">Comparisons appear once there are at least 3 days with and 3 days without completed activities.</p>
            )}
          </GlassCard>

          <GlassCard title="Summary in words" icon={<Sparkles size={20} />} right={<SourceBadge kind="ai" />}>
            {summary ? (
              <>
                <p className="text-gray-200 leading-relaxed whitespace-pre-wrap">{summary.text}</p>
                <p className="text-xs text-gray-500 mt-3">Written by {summary.model} from the computed numbers above only (no journal text was shared).</p>
              </>
            ) : (
              <>
                <p className="text-sm text-gray-400 mb-3">Ask EMORA to describe these numbers in plain language. Only aggregated statistics are sent to the AI.</p>
                <SmallButton tone="accent" onClick={getSummary} disabled={summaryState.loading || data.sufficiency.days_with_data === 0}>
                  <Sparkles size={14} /> {summaryState.loading ? 'Writing…' : 'Summarise'}
                </SmallButton>
              </>
            )}
            {summaryState.error && (
              <div className="mt-3">
                <Notice tone="bad">{summaryState.error}</Notice>
              </div>
            )}
          </GlassCard>
        </div>
      )}
    </PageShell>
  );
};
