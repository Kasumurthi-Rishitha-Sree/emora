import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { BookOpen, Check, CloudOff, Plus, RefreshCw, Save, Sparkles, Trash2 } from 'lucide-react';
import { journalApi } from '../api';
import { ApiError, errorMessage } from '../api/client';
import type { JournalAnalysis, JournalEntry, JournalEntrySummary, Safety } from '../api/types';
import { LoadingSpinner } from '../components/LoadingSpinner';
import {
  ConfirmDialog,
  CrisisResources,
  EmotionChip,
  EmptyState,
  GlassCard,
  Meter,
  Notice,
  PageShell,
  Pill,
  SmallButton,
  SourceBadge,
  inputCls,
} from '../components/ui';
import { fmtDate } from '../utils/theme';

type SaveState = 'idle' | 'dirty' | 'saving' | 'saved' | 'offline' | 'conflict' | 'error';
const AUTOSAVE_MS = 1500;
const backupKey = (id: string | null) => `emora_journal_backup_${id || 'new'}`;

interface Backup {
  title: string;
  content: string;
  ts: number;
}

const readBackup = (id: string | null): Backup | null => {
  try {
    const raw = localStorage.getItem(backupKey(id));
    return raw ? (JSON.parse(raw) as Backup) : null;
  } catch {
    return null;
  }
};
const writeBackup = (id: string | null, b: Backup) => {
  try {
    localStorage.setItem(backupKey(id), JSON.stringify(b));
  } catch {
    /* storage full or unavailable */
  }
};
const clearBackup = (id: string | null) => {
  try {
    localStorage.removeItem(backupKey(id));
  } catch {
    /* ignore */
  }
};

export const Journal = () => {
  const { entryId } = useParams();
  const navigate = useNavigate();

  const [entries, setEntries] = useState<JournalEntrySummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [entry, setEntry] = useState<JournalEntry | null>(null);
  const [loadingEntry, setLoadingEntry] = useState(false);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [saveState, setSaveState] = useState<SaveState>('idle');
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [restore, setRestore] = useState<Backup | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [safety, setSafety] = useState<Safety | null>(null);
  const [vocab, setVocab] = useState<string[]>([]);

  // refs mirror state for the debounced/serialised save loop
  const idRef = useRef<string | null>(entryId || null);
  const versionRef = useRef(1);
  const statusRef = useRef<'draft' | 'saved'>('draft');
  const textRef = useRef({ title: '', content: '' });
  const syncedRef = useRef({ title: '', content: '', status: 'draft' as 'draft' | 'saved' });
  const savingRef = useRef<Promise<void> | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const loadList = useCallback(() => {
    journalApi
      .list()
      .then((r) => {
        setEntries(r.items);
        setListError(null);
      })
      .catch((e) => setListError(errorMessage(e)));
  }, []);

  useEffect(() => {
    loadList();
    journalApi.emotions().then((r) => setVocab(r.emotions)).catch(() => undefined);
  }, [loadList]);

  const applyEntry = useCallback((e: JournalEntry) => {
    setEntry(e);
    idRef.current = e.id;
    versionRef.current = e.version;
    statusRef.current = e.status;
    syncedRef.current = { title: e.title, content: e.content, status: e.status };
  }, []);

  // load the selected entry (or reset for a new one); a pending autosave is flushed first
  useEffect(() => {
    const flush = timerRef.current ? doSave().catch(() => undefined) : Promise.resolve();
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = null;
    routeIdRef.current = entryId || null;
    let cancelled = false;
    setAnalysisError(null);
    setSafety(null);
    setSaveMsg(null);
    if (!entryId) {
      if (idRef.current) {
        idRef.current = null;
        setEntry(null);
        setTitle('');
        setContent('');
        textRef.current = { title: '', content: '' };
        syncedRef.current = { title: '', content: '', status: 'draft' };
        versionRef.current = 1;
        statusRef.current = 'draft';
        setSaveState('idle');
      }
      const b = readBackup(null);
      setRestore(b && b.content.trim() ? b : null);
      return;
    }
    if (idRef.current === entryId && entry?.id === entryId) return; // already loaded (e.g. right after creating it)
    setLoadingEntry(true);
    flush
      .then(() => journalApi.get(entryId))
      .then((e) => {
        if (cancelled) return;
        applyEntry(e);
        setTitle(e.title);
        setContent(e.content);
        textRef.current = { title: e.title, content: e.content };
        setSaveState('saved');
        const b = readBackup(e.id);
        setRestore(b && (b.content !== e.content || b.title !== e.title) && b.ts > Date.parse(e.updated_at) ? b : null);
      })
      .catch((err) => {
        setSaveMsg(errorMessage(err));
        setSaveState('error');
      })
      .finally(() => !cancelled && setLoadingEntry(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entryId]);

  const routeIdRef = useRef<string | null>(entryId || null);

  /** Saves the text as it is at call time. Saves are serialised so versions stay consistent. */
  const doSave = useCallback(
    async (status?: 'draft' | 'saved') => {
      const id = idRef.current;
      const { title: t, content: c } = textRef.current;
      const st = status || statusRef.current;
      if (savingRef.current) await savingRef.current.catch(() => undefined);
      if (idRef.current !== id && id !== null) return; // switched entries meanwhile; the local backup keeps the text
      const targetId = idRef.current;
      const s = syncedRef.current;
      if (targetId && s.title === t && s.content === c && s.status === st) {
        setSaveState('saved');
        return;
      }
      if (!targetId && !c.trim() && !t.trim()) return;
      setSaveState('saving');
      const run = (async () => {
        try {
          const saved = targetId
            ? await journalApi.update(targetId, { title: t, content: c, status: st, base_version: versionRef.current })
            : await journalApi.create({ title: t, content: c, status: st });
          clearBackup(targetId);
          if (!targetId) clearBackup(null);
          const stillHere = routeIdRef.current === targetId;
          if (stillHere) {
            applyEntry(saved);
            const stillCurrent = textRef.current.title === t && textRef.current.content === c;
            setSaveState(stillCurrent ? 'saved' : 'dirty');
            setSaveMsg(null);
            if (!targetId) {
              routeIdRef.current = saved.id;
              navigate(`/journal/${saved.id}`, { replace: true });
            }
          }
          loadList();
        } catch (err) {
          writeBackup(targetId, { title: t, content: c, ts: Date.now() });
          if (routeIdRef.current !== targetId) throw err;
          if (err instanceof ApiError && err.code === 'version_conflict') {
            setSaveState('conflict');
            setSaveMsg(err.message);
          } else if (err instanceof ApiError && (err.status === 0 || err.status >= 500)) {
            setSaveState('offline');
            setSaveMsg(`${err.message} Your text is kept on this device and will be saved when the connection returns.`);
          } else {
            setSaveState('error');
            setSaveMsg(errorMessage(err));
          }
          throw err;
        }
      })();
      savingRef.current = run;
      try {
        await run;
      } finally {
        savingRef.current = null;
      }
    },
    [applyEntry, loadList, navigate],
  );

  const scheduleAutosave = () => {
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      doSave().catch(() => undefined);
    }, AUTOSAVE_MS);
  };

  const onEdit = (t: string, c: string) => {
    setTitle(t);
    setContent(c);
    textRef.current = { title: t, content: c };
    setSaveState('dirty');
    writeBackup(idRef.current, { title: t, content: c, ts: Date.now() });
    scheduleAutosave();
  };

  // retry offline saves periodically
  useEffect(() => {
    if (saveState !== 'offline') return;
    const t = setInterval(() => doSave().catch(() => undefined), 10000);
    return () => clearInterval(t);
  }, [saveState, doSave]);

  // warn before leaving with unsaved text
  useEffect(() => {
    const h = (e: BeforeUnloadEvent) => {
      if (['dirty', 'saving', 'offline', 'error', 'conflict'].includes(saveState)) {
        e.preventDefault();
        e.returnValue = '';
      }
    };
    window.addEventListener('beforeunload', h);
    return () => window.removeEventListener('beforeunload', h);
  }, [saveState]);

  useEffect(() => () => {
    if (timerRef.current) clearTimeout(timerRef.current);
  }, []);

  const explicitSave = async () => {
    if (!content.trim()) {
      setSaveState('error');
      setSaveMsg('Write something before saving the entry.');
      return;
    }
    if (timerRef.current) clearTimeout(timerRef.current);
    statusRef.current = 'saved';
    try {
      await doSave('saved');
      setSaveMsg('Entry saved.');
    } catch {
      /* state already shows the error */
    }
  };

  const reloadLatest = async () => {
    if (!idRef.current) return;
    const e = await journalApi.get(idRef.current);
    applyEntry(e);
    setTitle(e.title);
    setContent(e.content);
    textRef.current = { title: e.title, content: e.content };
    setSaveState('saved');
    setSaveMsg('Loaded the latest version. Your unsaved text is still available to restore below.');
    setRestore(readBackup(e.id));
  };

  const analyze = async () => {
    if (!idRef.current) return;
    setAnalysisError(null);
    setAnalyzing(true);
    try {
      if (saveState !== 'saved') await doSave();
      const r = await journalApi.analyze(idRef.current);
      setSafety(r.safety);
      const fresh = await journalApi.get(idRef.current);
      applyEntry(fresh);
      loadList();
    } catch (err) {
      setAnalysisError(errorMessage(err));
      if (err instanceof ApiError && err.details?.safety) setSafety(err.details.safety as Safety);
      if (idRef.current) journalApi.get(idRef.current).then(applyEntry).catch(() => undefined);
    } finally {
      setAnalyzing(false);
    }
  };

  const remove = async () => {
    if (!idRef.current) return;
    setDeleting(true);
    try {
      await journalApi.remove(idRef.current);
      clearBackup(idRef.current);
      setConfirmDelete(false);
      idRef.current = null;
      setEntry(null);
      navigate('/journal');
      loadList();
    } catch (err) {
      setSaveMsg(errorMessage(err));
    } finally {
      setDeleting(false);
    }
  };

  const latest: JournalAnalysis | null = entry?.analyses.length ? entry.analyses[entry.analyses.length - 1] : null;
  const latestDone = useMemo(() => [...(entry?.analyses || [])].reverse().find((a) => a.status === 'completed') || null, [entry]);

  const saveLabel: Record<SaveState, string> = {
    idle: 'Not saved yet',
    dirty: 'Unsaved changes…',
    saving: 'Saving…',
    saved: entry?.status === 'saved' ? 'Saved' : 'Draft saved',
    offline: 'Offline: kept on this device',
    conflict: 'Changed elsewhere',
    error: 'Not saved',
  };

  return (
    <PageShell title="Journal" subtitle="Write freely. Your entries autosave as drafts; ask EMORA for a reflection only when you want one.">
      <div className="grid lg:grid-cols-[300px_1fr] gap-6">
        <GlassCard
          title="Entries"
          icon={<BookOpen size={18} />}
          right={
            <SmallButton tone="accent" onClick={() => navigate('/journal')}>
              <Plus size={14} /> New
            </SmallButton>
          }
        >
          {listError && <Notice tone="bad">{listError}</Notice>}
          {!entries && !listError && <LoadingSpinner />}
          {entries && entries.length === 0 && <p className="text-sm text-gray-400">No entries yet.</p>}
          <div className="space-y-2 max-h-[65vh] overflow-y-auto pr-1">
            {entries?.map((e) => (
              <button
                key={e.id}
                onClick={() => navigate(`/journal/${e.id}`)}
                className={`w-full text-left p-3 rounded-lg border transition-colors ${e.id === entryId ? 'border-cyan-400/70 bg-cyan-400/10' : 'border-slate-700 bg-slate-800/40 hover:border-slate-500'}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sm text-white truncate">{e.title || 'Untitled'}</span>
                  {e.status === 'draft' && <Pill tone="warn">draft</Pill>}
                </div>
                <div className="text-xs text-gray-500">{fmtDate(e.updated_at)}</div>
                {e.emotions && (
                  <div className="flex flex-wrap gap-1 mt-1">
                    <EmotionChip emotion={e.emotions.primary} small />
                  </div>
                )}
              </button>
            ))}
          </div>
        </GlassCard>

        <div className="space-y-6">
          <GlassCard>
            {loadingEntry ? (
              <LoadingSpinner />
            ) : (
              <>
                {restore && (
                  <div className="mb-3">
                    <Notice tone="warn">
                      Unsaved text from {fmtDate(new Date(restore.ts).toISOString())} was found on this device.{' '}
                      <button
                        className="underline"
                        onClick={() => {
                          onEdit(restore.title, restore.content);
                          setRestore(null);
                        }}
                      >
                        Restore it
                      </button>{' '}
                      or{' '}
                      <button
                        className="underline"
                        onClick={() => {
                          clearBackup(idRef.current);
                          setRestore(null);
                        }}
                      >
                        discard
                      </button>
                      .
                    </Notice>
                  </div>
                )}
                <input
                  className={`${inputCls} text-lg font-semibold mb-3`}
                  value={title}
                  maxLength={200}
                  placeholder="Title (optional)"
                  aria-label="Entry title"
                  onChange={(e) => onEdit(e.target.value, content)}
                />
                <textarea
                  className={`${inputCls} min-h-[320px] leading-relaxed resize-y`}
                  value={content}
                  maxLength={20000}
                  placeholder="What's on your mind? There's no right way to do this."
                  aria-label="Journal entry"
                  onChange={(e) => onEdit(title, e.target.value)}
                />
                <div className="flex flex-wrap items-center justify-between gap-3 mt-3">
                  <div className="flex items-center gap-2 text-sm">
                    {saveState === 'offline' ? <CloudOff size={16} className="text-amber-300" /> : saveState === 'saved' ? <Check size={16} className="text-emerald-300" /> : null}
                    <span className={saveState === 'saved' ? 'text-emerald-300' : ['offline', 'conflict'].includes(saveState) ? 'text-amber-300' : saveState === 'error' ? 'text-red-300' : 'text-gray-400'}>
                      {saveLabel[saveState]}
                    </span>
                    <span className="text-gray-600">·</span>
                    <span className="text-gray-500">{content.trim() ? content.trim().split(/\s+/).length : 0} words</span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {entry && (
                      <SmallButton tone="danger" onClick={() => setConfirmDelete(true)}>
                        <Trash2 size={14} /> Delete
                      </SmallButton>
                    )}
                    <SmallButton onClick={explicitSave} disabled={saveState === 'saving' || !content.trim()}>
                      <Save size={14} /> {entry?.status === 'saved' ? 'Save' : 'Save entry'}
                    </SmallButton>
                    <SmallButton tone="accent" onClick={analyze} disabled={analyzing || !idRef.current || content.trim().length < 3}>
                      <Sparkles size={14} /> {analyzing ? 'Reflecting…' : latestDone ? 'Reflect again' : 'Reflect with EMORA'}
                    </SmallButton>
                  </div>
                </div>
                {saveMsg && (
                  <div className="mt-3">
                    <Notice tone={saveState === 'saved' ? 'ok' : saveState === 'offline' || saveState === 'conflict' ? 'warn' : 'bad'}>
                      {saveMsg}
                      {saveState === 'conflict' && (
                        <button className="ml-2 underline" onClick={() => void reloadLatest()}>
                          Load latest version
                        </button>
                      )}
                    </Notice>
                  </div>
                )}
              </>
            )}
          </GlassCard>

          {safety && <CrisisResources resources={safety.resources} message={safety.message} />}

          {(latest || analysisError || analyzing) && (
            <AnalysisPanel
              entryId={entry?.id || ''}
              analysis={latestDone}
              failed={latest?.status === 'failed' ? latest : null}
              outdated={entry?.analysis_status === 'outdated'}
              error={analysisError}
              analyzing={analyzing}
              vocab={vocab}
              onRetry={analyze}
              onUpdated={(a) => {
                if (!entry) return;
                setEntry({ ...entry, analyses: entry.analyses.map((x) => (x.id === a.id ? a : x)) });
                loadList();
              }}
            />
          )}
          {!entry && !content && <EmptyState icon={<BookOpen size={40} />} text="Start typing to create an entry. It autosaves as a draft." />}
        </div>
      </div>

      <ConfirmDialog
        open={confirmDelete}
        danger
        title="Delete this entry?"
        body="The entry and its reflections will be permanently deleted. This cannot be undone."
        confirmLabel="Delete entry"
        busy={deleting}
        onCancel={() => setConfirmDelete(false)}
        onConfirm={remove}
      />
    </PageShell>
  );
};

const AnalysisPanel = ({
  entryId,
  analysis,
  failed,
  outdated,
  error,
  analyzing,
  vocab,
  onRetry,
  onUpdated,
}: {
  entryId: string;
  analysis: JournalAnalysis | null;
  failed: JournalAnalysis | null;
  outdated: boolean;
  error: string | null;
  analyzing: boolean;
  vocab: string[];
  onRetry: () => void;
  onUpdated: (a: JournalAnalysis) => void;
}) => {
  const [mode, setMode] = useState<'idle' | 'correct' | 'skipped'>('idle');
  const [primary, setPrimary] = useState('');
  const [secondary, setSecondary] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [fbError, setFbError] = useState<string | null>(null);

  useEffect(() => {
    setMode('idle');
    setFbError(null);
  }, [analysis?.id]);

  const send = async (verdict: 'confirmed' | 'corrected' | 'inaccurate') => {
    if (!analysis) return;
    if (verdict === 'corrected' && !primary) return setFbError('Choose the emotion that fits better.');
    setBusy(true);
    setFbError(null);
    try {
      const r = await journalApi.feedback(entryId, analysis.id, {
        verdict,
        primary_emotion: verdict === 'corrected' ? primary : undefined,
        secondary_emotions: verdict === 'corrected' ? secondary : undefined,
      });
      onUpdated(r.analysis);
      setMode('idle');
    } catch (e) {
      setFbError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const r = analysis?.result;
  const corr = analysis?.latest_correction;

  return (
    <GlassCard title="Reflection" icon={<Sparkles size={18} />} right={<SourceBadge kind="ai" />}>
      {analyzing && <LoadingSpinner />}
      {error && (
        <div className="mb-4">
          <Notice tone="bad">
            {error} Your entry is saved; only the reflection is unavailable.{' '}
            <button className="underline" onClick={onRetry}>
              Try again
            </button>
          </Notice>
        </div>
      )}
      {!error && failed && !analysis && <Notice tone="warn">The last reflection attempt failed ({failed.error_code}). You can try again.</Notice>}
      {outdated && analysis && (
        <div className="mb-4">
          <Notice tone="info">
            You've edited the entry since this reflection.{' '}
            <button className="underline inline-flex items-center gap-1" onClick={onRetry}>
              <RefreshCw size={12} /> Reflect on the new version
            </button>
          </Notice>
        </div>
      )}
      {r && (
        <div className="space-y-5">
          <p className="text-gray-100 leading-relaxed">{r.response}</p>

          <div>
            <div className="text-xs uppercase tracking-wide text-gray-500 mb-2">Emotions noticed</div>
            <div className="flex flex-wrap items-center gap-2">
              <EmotionChip emotion={r.primary_emotion} selected />
              {r.secondary_emotions.map((e) => (
                <EmotionChip key={e} emotion={e} />
              ))}
              {r.is_ambiguous && <Pill tone="warn">mixed / unclear</Pill>}
            </div>
            <div className="grid sm:grid-cols-2 gap-3 mt-3 text-xs text-gray-400">
              <div>
                <span className="text-gray-300">You expressed:</span> {r.expressed_emotions.length ? r.expressed_emotions.join(', ') : 'none named directly'}
              </div>
              <div>
                <span className="text-gray-300">EMORA inferred:</span> {r.inferred_emotions.length ? r.inferred_emotions.join(', ') : 'nothing beyond what you said'}
              </div>
            </div>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <Meter label="Intensity in the writing" value={r.intensity} />
            <Meter label="Confidence in this reading" value={r.confidence} color="#a78bfa" />
          </div>

          {r.evidence.length > 0 && (
            <div>
              <div className="text-xs uppercase tracking-wide text-gray-500 mb-2">From your words</div>
              <ul className="space-y-1">
                {r.evidence.map((q) => (
                  <li key={q} className="text-sm text-gray-300 border-l-2 border-cyan-500/50 pl-3 italic">
                    “{q}”
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div>
            <div className="text-xs uppercase tracking-wide text-gray-500 mb-2">Interpretation</div>
            <p className="text-sm text-gray-300">{r.interpretation}</p>
            {r.possible_concerns.length > 0 && (
              <ul className="mt-2 text-sm text-gray-400 list-disc list-inside">
                {r.possible_concerns.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            )}
            {r.uncertainty && <p className="text-xs text-amber-200/80 mt-2">Uncertainty: {r.uncertainty}</p>}
          </div>

          <div className="rounded-xl border border-purple-500/40 bg-purple-500/10 p-4">
            <div className="text-xs uppercase tracking-wide text-purple-300 mb-1">A question to sit with</div>
            <p className="text-gray-100">{r.reflection_question}</p>
          </div>

          <p className="text-xs text-gray-500">An AI interpretation of your writing, not a diagnosis. Model: {analysis?.model}.</p>

          <div className="border-t border-slate-700 pt-4">
            {corr ? (
              <div className="text-sm text-gray-300 flex flex-wrap items-center gap-2">
                <SourceBadge kind="user" />
                {corr.verdict === 'confirmed' && 'You confirmed this reading.'}
                {corr.verdict === 'inaccurate' && 'You marked this reading as inaccurate. It is excluded from your insights.'}
                {corr.verdict === 'corrected' && (
                  <>
                    You corrected it to <EmotionChip emotion={corr.primary_emotion || ''} small />
                    {corr.secondary_emotions.map((e) => (
                      <EmotionChip key={e} emotion={e} small />
                    ))}
                  </>
                )}
                <button className="underline text-xs text-gray-400" onClick={() => setMode('correct')}>
                  change
                </button>
              </div>
            ) : mode === 'skipped' ? (
              <p className="text-xs text-gray-500">Feedback skipped.</p>
            ) : (
              mode !== 'correct' && (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm text-gray-400 mr-1">Does this fit?</span>
                  <SmallButton onClick={() => send('confirmed')} disabled={busy}>
                    <Check size={14} /> Yes, it fits
                  </SmallButton>
                  <SmallButton onClick={() => setMode('correct')} disabled={busy}>
                    Correct it
                  </SmallButton>
                  <SmallButton onClick={() => send('inaccurate')} disabled={busy}>
                    Not accurate
                  </SmallButton>
                  <button className="text-xs text-gray-500 underline" onClick={() => setMode('skipped')}>
                    Skip
                  </button>
                </div>
              )
            )}
            {mode === 'correct' && (
              <div className="space-y-3 mt-3">
                <label className="block text-sm text-gray-400">
                  What did you mainly feel?
                  <select className={`${inputCls} mt-1`} value={primary} onChange={(e) => setPrimary(e.target.value)}>
                    <option value="">Choose…</option>
                    {vocab.map((v) => (
                      <option key={v} value={v}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
                <div>
                  <div className="text-sm text-gray-400 mb-1">Anything else? (optional)</div>
                  <div className="flex flex-wrap gap-1.5 max-h-40 overflow-y-auto">
                    {vocab
                      .filter((v) => v !== primary)
                      .map((v) => (
                        <EmotionChip
                          key={v}
                          emotion={v}
                          small
                          selected={secondary.includes(v) ? true : false}
                          onClick={() => setSecondary((s) => (s.includes(v) ? s.filter((x) => x !== v) : s.length >= 5 ? s : [...s, v]))}
                        />
                      ))}
                  </div>
                </div>
                <div className="flex gap-2">
                  <SmallButton tone="accent" onClick={() => send('corrected')} disabled={busy}>
                    Save correction
                  </SmallButton>
                  <SmallButton onClick={() => setMode('idle')}>Cancel</SmallButton>
                </div>
              </div>
            )}
            {fbError && (
              <div className="mt-2">
                <Notice tone="bad">{fbError}</Notice>
              </div>
            )}
          </div>
        </div>
      )}
    </GlassCard>
  );
};
