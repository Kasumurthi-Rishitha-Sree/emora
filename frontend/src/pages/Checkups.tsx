import { useEffect, useState } from 'react';
import { ClipboardList } from 'lucide-react';
import { screeningApi, type ScreeningForm, type ScreeningOutcome } from '../api/together';
import { errorMessage } from '../api/client';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { GlassCard, Notice, PageShell } from '../components/ui';

type Kind = 'phq9' | 'gad7';

/** PHQ-9 (low mood) and GAD-7 (anxiety): standard screening questionnaires, not a diagnosis. */
export const Checkups = () => {
  const [kind, setKind] = useState<Kind | null>(null);
  const [form, setForm] = useState<ScreeningForm | null>(null);
  const [answers, setAnswers] = useState<number[]>([]);
  const [result, setResult] = useState<ScreeningOutcome | null>(null);
  const [history, setHistory] = useState<{ kind: string; score: number; severity: string; created_at: string }[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = () => screeningApi.history().then((r) => setHistory(r.items)).catch(() => undefined);
  useEffect(() => { void loadHistory(); }, []);
  useEffect(() => {
    if (!kind) return;
    setForm(null);
    setResult(null);
    screeningApi.form(kind).then((f) => { setForm(f); setAnswers(f.questions.map(() => -1)); }).catch((e) => setError(errorMessage(e)));
  }, [kind]);

  const submit = async () => {
    if (!kind) return;
    try {
      setResult(await screeningApi.submit(kind, answers));
      void loadHistory();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  return (
    <PageShell title="Check-ups" subtitle="Two short, widely used questionnaires. They help you notice changes over time; they are not a diagnosis.">
      {error && <ErrorDisplay message={error} onRetry={() => setError(null)} />}
      <div className="grid md:grid-cols-2 gap-4 mb-6">
        {([['phq9', 'PHQ-9: low mood', '9 questions, about 2 minutes'], ['gad7', 'GAD-7: anxiety', '7 questions, about 1 minute']] as const).map(([k, t, d]) => (
          <button key={k} onClick={() => setKind(k)} className={`text-left rounded-2xl border p-4 ${kind === k ? 'border-cyan-400 bg-cyan-500/10' : 'border-slate-700 hover:bg-slate-800/50'}`}>
            <ClipboardList size={18} className="text-cyan-300 mb-1" />
            <div className="font-semibold text-gray-100">{t}</div>
            <div className="text-xs text-gray-400">{d}</div>
          </button>
        ))}
      </div>
      {form && !result && (
        <GlassCard title={form.name}>
          <p className="text-sm text-gray-300 mb-4">{form.stem}</p>
          <ol className="space-y-4" data-testid="screening-form">
            {form.questions.map((q, i) => (
              <li key={i}>
                <p className="text-sm font-semibold text-gray-100 mb-1">{i + 1}. {q}</p>
                <div className="flex flex-wrap gap-2">
                  {form.options.map((o, j) => (
                    <button key={j} onClick={() => setAnswers(answers.map((a, k) => (k === i ? j : a)))} aria-pressed={answers[i] === j}
                      className={`text-xs px-3 py-1.5 rounded-full border ${answers[i] === j ? 'border-cyan-400 text-cyan-200 bg-cyan-500/10' : 'border-slate-600 text-gray-300'}`}>{o}</button>
                  ))}
                </div>
              </li>
            ))}
          </ol>
          <p className="text-xs text-gray-500 mt-4">{form.disclaimer}</p>
          <button disabled={answers.includes(-1)} onClick={() => void submit()} className="mt-3 rounded-xl px-4 py-2 text-sm font-semibold bg-cyan-500 text-onaccent disabled:opacity-50">See my result</button>
        </GlassCard>
      )}
      {result && (
        <GlassCard title={`${result.name}: ${result.score} of ${result.max}`}>
          <p className="text-lg font-semibold text-gray-100 capitalize" data-testid="screening-severity">{result.severity}</p>
          <p className="text-sm text-gray-300 mt-1">{result.advice}</p>
          {result.urgent && <div className="mt-3"><Notice tone="bad">You said you've had thoughts of being better off dead or of hurting yourself. You don't have to carry this alone: please call Tele-MANAS (14416, free, any time) or 112 now, and tell someone you trust.</Notice></div>}
          {result.resources && (
            <ul className="mt-3 text-sm text-gray-200">{result.resources.map((r) => <li key={r.phone}><a className="underline" href={`tel:${r.phone}`}>{r.name}: {r.phone}</a></li>)}</ul>
          )}
          <p className="text-xs text-gray-500 mt-3">{result.disclaimer}</p>
          <button onClick={() => setResult(null)} className="mt-3 text-sm px-3 py-1.5 rounded-xl border border-slate-600 text-gray-300">Take it again</button>
        </GlassCard>
      )}
      {history.length > 0 && (
        <GlassCard title="Your past check-ups" className="mt-6">
          <ul className="text-sm text-gray-300 space-y-1">
            {[...history].reverse().slice(0, 10).map((h, i) => (
              <li key={i}>{new Date(h.created_at).toLocaleDateString()} · {h.kind === 'phq9' ? 'PHQ-9' : 'GAD-7'}: {h.score} ({h.severity})</li>
            ))}
          </ul>
        </GlassCard>
      )}
    </PageShell>
  );
};
