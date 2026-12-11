import { useState } from 'react';
import { Check } from 'lucide-react';
import { checkinsApi } from '../api';
import { errorMessage } from '../api/client';
import type { CheckIn } from '../api/types';
import { EmotionChip, Notice, SmallButton, inputCls } from './ui';

export const CHECKIN_EMOTIONS = [
  'happy', 'calm', 'content', 'grateful', 'hopeful', 'excited',
  'neutral', 'tired', 'bored', 'confused',
  'anxious', 'stressed', 'overwhelmed', 'sad', 'lonely', 'angry', 'frustrated',
];

export const CheckInWidget = ({ onSaved }: { onSaved?: (c: CheckIn) => void }) => {
  const [selected, setSelected] = useState<string[]>([]);
  const [intensity, setIntensity] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [xp, setXp] = useState(0);

  const toggle = (e: string) => {
    setSaved(false);
    setSelected((s) => (s.includes(e) ? s.filter((x) => x !== e) : s.length >= 5 ? s : [...s, e]));
  };

  const submit = async () => {
    if (!selected.length) return setError('Pick at least one feeling.');
    setSaving(true);
    setError(null);
    try {
      const c = await checkinsApi.create({ emotions: selected, intensity, note: note.trim() || undefined });
      setSaved(true);
      setXp((c as CheckIn & { xp_gained?: number }).xp_gained || 0);
      setSelected([]);
      setIntensity(null);
      setNote('');
      onSaved?.(c);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-3">
      <p className="text-sm text-gray-400">How are you feeling right now? Pick up to 5.</p>
      <div className="flex flex-wrap gap-2">
        {CHECKIN_EMOTIONS.map((e) => (
          <EmotionChip key={e} emotion={e} selected={selected.includes(e) ? true : selected.length ? false : undefined} onClick={() => toggle(e)} />
        ))}
      </div>
      <div>
        <div className="text-xs text-gray-400 mb-1">How strong? (optional)</div>
        <div className="flex gap-2" role="radiogroup" aria-label="Intensity">
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={intensity === n}
              onClick={() => setIntensity(intensity === n ? null : n)}
              className={`w-9 h-9 rounded-lg border text-sm transition-all ${intensity === n ? 'border-cyan-400 text-cyan-200 bg-cyan-400/20' : 'border-slate-700 text-gray-400 hover:border-slate-500'}`}
            >
              {n}
            </button>
          ))}
        </div>
      </div>
      <input className={inputCls} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} placeholder="Add a note (optional)" />
      {error && <Notice tone="bad">{error}</Notice>}
      <div className="flex items-center gap-3">
        <SmallButton tone="accent" onClick={submit} disabled={saving || !selected.length}>
          <Check size={16} /> {saving ? 'Saving…' : 'Save check-in'}
        </SmallButton>
        {saved && <span className="text-sm text-emerald-300">Check-in saved.{xp > 0 ? ` +${xp} XP` : ''}</span>}
      </div>
    </div>
  );
};
