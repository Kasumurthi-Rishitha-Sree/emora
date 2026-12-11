import { useState } from 'react';
import { Download } from 'lucide-react';
import { insightsApi } from '../api';
import { errorMessage } from '../api/client';
import { Notice } from './ui';

const OPTIONS = [
  { id: 'all', label: 'Today, week, month and year' },
  { id: 'day', label: 'Today' },
  { id: 'week', label: 'This week' },
  { id: 'month', label: 'This month' },
  { id: 'year', label: 'This year' },
] as const;
type Period = (typeof OPTIONS)[number]['id'];

/** Downloads a readable PDF with charts for the chosen period(s). */
export const ReportDownload = () => {
  const [period, setPeriod] = useState<Period>('all');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const download = async () => {
    setLoading(true);
    setError(null);
    try {
      const blob = await insightsApi.periodPdf(period);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `EMORA-report-${period}-${new Date().toISOString().slice(0, 10)}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e) {
      setError(errorMessage(e, 'The report could not be created.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-3">
      <p className="text-sm text-gray-400">A PDF with your feelings, trends and charts, written in plain language.</p>
      <select
        value={period}
        onChange={(e) => setPeriod(e.target.value as Period)}
        aria-label="Report period"
        className="w-full bg-slate-800/60 border border-slate-700 rounded-lg px-3 py-2 text-sm text-gray-200"
      >
        {OPTIONS.map((o) => (
          <option key={o.id} value={o.id}>
            {o.label}
          </option>
        ))}
      </select>
      <button
        onClick={download}
        disabled={loading}
        className="w-full inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg border border-cyan-400/60 text-cyan-100 hover:bg-cyan-500/10 disabled:opacity-60"
      >
        <Download size={16} /> {loading ? 'Preparing your report…' : 'Download report (PDF)'}
      </button>
      {error && <Notice tone="warn">{error}</Notice>}
    </div>
  );
};
