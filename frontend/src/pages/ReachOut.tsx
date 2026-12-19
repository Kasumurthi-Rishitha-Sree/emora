import { useCallback, useState } from 'react';
import { Check, Copy, Footprints, HeartHandshake, MessageCircle, PenLine, Sparkles } from 'lucide-react';
import { reachOutApi, type ReachOutSummary } from '../api';
import { errorMessage } from '../api/client';
import type { Safety } from '../api/types';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { PageSkeleton } from '../components/Skeleton';
import { GlassCard, Notice, PageShell } from '../components/ui';
import { useLang } from '../context/LanguageContext';
import { useCached } from '../hooks/useCached';

type Tone = 'gentle' | 'direct' | 'light';
const TONES: Tone[] = ['gentle', 'direct', 'light'];
const LANGUAGES = ['English', 'Telugu', 'Hindi'];
const LANG_NAME: Record<string, string> = { en: 'English', te: 'Telugu', hi: 'Hindi' };

const inputCls = 'w-full rounded-xl border border-slate-700 bg-slate-900/40 px-3 py-2 text-sm text-gray-100 placeholder:text-gray-500';

/** Small, self-reported steps towards real people. EMORA never sends a message itself. */
export const ReachOut = () => {
  const { t, lang } = useLang();
  const cached = useCached<ReachOutSummary>('reach-out', reachOutApi.summary);
  const sum = cached.data;
  const setSum = cached.setData;
  const error = cached.error;
  const [person, setPerson] = useState('');
  const [situation, setSituation] = useState('');
  const [tone, setTone] = useState<Tone>('gentle');
  const [language, setLanguage] = useState(LANG_NAME[lang] || 'English');
  const [drafts, setDrafts] = useState<string[] | null>(null);
  const [source, setSource] = useState<'ai_generated' | 'template' | null>(null);
  const [safety, setSafety] = useState<Safety | null>(null);
  const [busy, setBusy] = useState(false);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [copied, setCopied] = useState<number | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const reloadSummary = cached.reload;
  const load = useCallback(() => void reloadSummary(), [reloadSummary]);

  const flash = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 3500);
  };

  const makeDrafts = async () => {
    setBusy(true);
    setDraftError(null);
    try {
      const rel = sum?.contacts.find((c) => c.name === person)?.relationship || undefined;
      const r = await reachOutApi.draft({ person: person || undefined, relationship: rel, situation: situation || undefined, tone, language });
      setDrafts(r.drafts);
      setSource(r.source);
      setSafety(r.safety);
    } catch (e) {
      setDraftError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const act = async (body: Parameters<typeof reachOutApi.act>[0], msg: string) => {
    try {
      const r = await reachOutApi.act(body);
      setSum(r.summary);
      flash(r.xp > 0 ? `${msg} +${r.xp} XP` : msg);
    } catch (e) {
      flash(errorMessage(e));
    }
  };

  const copy = async (text: string, i: number) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(i);
      window.setTimeout(() => setCopied(null), 2000);
    } catch {
      setCopied(null);
    }
  };

  if (error) return <PageShell title={t('reach.title')}><ErrorDisplay message={error} onRetry={load} /></PageShell>;
  if (!sum) return <PageShell title={t('reach.title')}><PageSkeleton /></PageShell>;

  return (
    <PageShell title={t('reach.title')} subtitle={t('reach.subtitle')}>
      {toast && (
        <div role="status" className="fixed top-20 right-6 z-[120] rounded-xl glass-strong px-4 py-2 text-sm text-gray-100 shadow-soft">{toast}</div>
      )}
      <div className="grid lg:grid-cols-3 gap-6">
        <GlassCard title={t('reach.helpSay')} icon={<PenLine size={20} />} className="lg:col-span-2">
          <div className="grid sm:grid-cols-2 gap-3">
            <label className="text-xs text-gray-400">
              {t('reach.who')}
              <input list="reach-people" value={person} onChange={(e) => setPerson(e.target.value)} placeholder={t('reach.whoPh')} className={`${inputCls} mt-1`} />
              <datalist id="reach-people">{sum.contacts.map((c) => <option key={c.name} value={c.name} />)}</datalist>
            </label>
            <label className="text-xs text-gray-400">
              {t('reach.lang')}
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className={`${inputCls} mt-1`}>
                {LANGUAGES.map((l) => <option key={l}>{l}</option>)}
              </select>
            </label>
          </div>
          <label className="block text-xs text-gray-400 mt-3">
            {t('reach.what')}
            <textarea value={situation} onChange={(e) => setSituation(e.target.value)} rows={3} maxLength={1000}
              placeholder={t('reach.whatPh')} className={`${inputCls} mt-1`} />
          </label>
          <div className="flex flex-wrap items-center gap-2 mt-3">
            {TONES.map((id) => (
              <button key={id} onClick={() => setTone(id)} aria-pressed={tone === id}
                className={`text-xs px-3 py-1.5 rounded-full border ${tone === id ? 'border-cyan-400 text-cyan-200 bg-cyan-500/10' : 'border-slate-600 text-gray-300'}`}>
                {t(`tone.${id}`)}
              </button>
            ))}
            <button onClick={() => void makeDrafts()} disabled={busy}
              className="ml-auto inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold bg-cyan-500 text-onaccent hover:bg-cyan-600 disabled:opacity-60">
              <Sparkles size={15} /> {busy ? t('reach.writing') : t('reach.write')}
            </button>
          </div>
          {draftError && <div className="mt-3"><ErrorDisplay message={draftError} onRetry={() => void makeDrafts()} /></div>}
          {safety?.crisis && (
            <div className="mt-3"><Notice tone="bad">{safety.message} You can also press SOS to alert your trusted contacts.</Notice></div>
          )}
          {drafts && (
            <div className="mt-4 space-y-3" data-testid="reach-drafts">
              {source === 'template' && (
                <p className="text-xs text-gray-400">{t('reach.templateNote')}</p>
              )}
              {drafts.map((d, i) => (
                <div key={i} className="rounded-xl border border-slate-700 p-3">
                  <p className="text-sm text-gray-100 whitespace-pre-wrap">{d}</p>
                  <div className="flex flex-wrap gap-2 mt-2">
                    <button onClick={() => void copy(d, i)} className="inline-flex items-center gap-1 text-xs px-3 py-1 rounded-full border border-slate-600 text-gray-300">
                      {copied === i ? <Check size={13} /> : <Copy size={13} />} {copied === i ? t('reach.copied') : t('reach.copy')}
                    </button>
                    <a href={`https://wa.me/?text=${encodeURIComponent(d)}`} target="_blank" rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs px-3 py-1 rounded-full border border-slate-600 text-gray-300">
                      <MessageCircle size={13} /> {t('reach.whatsapp')}
                    </a>
                    <button onClick={() => void act({ kind: 'message', person: person || undefined }, `Nice. You reached out${person ? ` to ${person}` : ''}.`)}
                      className="inline-flex items-center gap-1 text-xs px-3 py-1 rounded-full border border-cyan-500 text-cyan-200">
                      <Check size={13} /> {t('reach.sent')}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </GlassCard>

        <div className="space-y-6">
          <GlassCard title={t('reach.thisWeek')} icon={<HeartHandshake size={20} />} delay={0.05}>
            <div className="text-4xl font-bold text-gray-100" data-testid="reach-week">{sum.week.count}</div>
            <div className="text-sm text-gray-400">
              {sum.week.count === 1 ? t('dash.reachedTime') : t('dash.reachedTimes')}
              {sum.week.people.length > 0 && <>: {sum.week.people.join(', ')}</>}
            </div>
            <p className="text-xs text-gray-500 mt-2">{t('reach.success')}</p>
          </GlassCard>

          {sum.nudges.length > 0 && (
            <GlassCard title={t('reach.reconnect')} icon={<MessageCircle size={20} />} delay={0.1}>
              <div className="space-y-3">
                {sum.nudges.map((n) => (
                  <div key={n.name} className="text-sm text-gray-300">
                    <p>{t('reach.nudge').replace('{name}', n.name)}</p>
                    <div className="flex gap-2 mt-1">
                      <button onClick={() => { setPerson(n.name); setSituation(''); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
                        className="text-xs px-3 py-1 rounded-full border border-slate-600 text-gray-300">{t('reach.helpSay')}</button>
                      <button onClick={() => void act({ kind: 'reconnect', person: n.name }, `You reached out to ${n.name}.`)}
                        className="text-xs px-3 py-1 rounded-full border border-cyan-500 text-cyan-200">{t('reach.done')}</button>
                    </div>
                  </div>
                ))}
              </div>
            </GlassCard>
          )}
        </div>

        <GlassCard title={t('reach.ladder')} icon={<Footprints size={20} />} className="lg:col-span-3" delay={0.1}>
          <p className="text-sm text-gray-400 mb-4">{t('reach.ladderIntro')}</p>
          <ol className="grid md:grid-cols-5 gap-3" data-testid="courage-ladder">
            {sum.ladder.map((s) => {
              const isNext = s.step === sum.next_step;
              return (
                <li key={s.step} className={`rounded-xl border p-3 ${s.done ? 'border-cyan-500/50 bg-cyan-500/10' : isNext ? 'border-cyan-400' : 'border-slate-700 opacity-70'}`}>
                  <div className="text-xs text-gray-400">{t('reach.step')} {s.step}</div>
                  <div className="text-sm font-semibold text-gray-100">{t(`ladder.${s.step}.title`, s.title)}</div>
                  <p className="text-xs text-gray-400 mt-1">{t(`ladder.${s.step}.detail`, s.detail)}</p>
                  {s.done ? (
                    <div className="mt-2 text-xs text-cyan-200 inline-flex items-center gap-1"><Check size={13} /> {t('reach.done')}</div>
                  ) : isNext ? (
                    <button onClick={() => void act({ kind: 'ladder', step: s.step }, `Step ${s.step} done. Well done.`)}
                      className="mt-2 text-xs px-3 py-1 rounded-full border border-cyan-500 text-cyan-200">{t('reach.didThis')}</button>
                  ) : null}
                </li>
              );
            })}
          </ol>
        </GlassCard>
      </div>
    </PageShell>
  );
};
