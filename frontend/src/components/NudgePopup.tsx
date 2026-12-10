import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Leaf, X } from 'lucide-react';
import { wellnessApi } from '../api';
import type { Activity } from '../api/types';
import { useTheme } from '../context/ThemeContext';
import { accentHex, borderRgba, glow } from '../utils/theme';

const FIRST_CHECK_MS = 20_000;
const INTERVAL_MS = 10 * 60_000;

/** Floating, non-intrusive wellness suggestion. The backend decides eligibility
 * (signal strength, cooldown, daily limit, quiet hours, preferences). */
export const NudgePopup = () => {
  const [nudge, setNudge] = useState<Activity | null>(null);
  const navigate = useNavigate();
  const { colors } = useTheme();

  useEffect(() => {
    let alive = true;
    const check = () => {
      if (document.visibilityState !== 'visible') return;
      wellnessApi
        .nudge()
        .then((r) => alive && r.nudge && setNudge(r.nudge))
        .catch(() => undefined); // a failed nudge check must never disturb the user
    };
    const first = setTimeout(check, FIRST_CHECK_MS);
    const every = setInterval(check, INTERVAL_MS);
    return () => {
      alive = false;
      clearTimeout(first);
      clearInterval(every);
    };
  }, []);

  const act = (action: 'started' | 'dismissed' | 'snoozed') => {
    if (!nudge) return;
    const a = nudge;
    setNudge(null);
    wellnessApi
      .record({ activity_id: a.activity_id, action, source: 'nudge', reason: a.reason, snooze_minutes: action === 'snoozed' ? 60 : undefined })
      .catch(() => undefined);
    if (action === 'started') navigate(a.link || `/wellness?activity=${a.activity_id}`);
  };

  return (
    <AnimatePresence>
      {nudge && (
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: 30 }}
          role="status"
          aria-live="polite"
          className="fixed bottom-4 right-4 z-[200] w-[min(360px,calc(100vw-2rem))] bg-slate-900/95 backdrop-blur-md border rounded-2xl p-4"
          style={{ borderColor: borderRgba(colors, 0.5), boxShadow: `0 0 25px ${glow(colors, '0.3')}` }}
        >
          <button aria-label="Dismiss suggestion" onClick={() => act('dismissed')} className="absolute top-3 right-3 text-gray-500 hover:text-white">
            <X size={16} />
          </button>
          <div className="flex items-center gap-2 mb-1" style={{ color: accentHex(colors) }}>
            <Leaf size={18} />
            <span className="font-semibold">{nudge.title}</span>
          </div>
          <p className="text-xs text-gray-400 mb-2">{nudge.reason}</p>
          <p className="text-sm text-gray-200 mb-3">{nudge.description}</p>
          <div className="flex gap-2 text-sm">
            <button onClick={() => act('started')} className="px-3 py-1.5 rounded-lg border font-semibold" style={{ borderColor: accentHex(colors), color: accentHex(colors) }}>
              Start
            </button>
            <button onClick={() => act('snoozed')} className="px-3 py-1.5 rounded-lg border border-slate-600 text-gray-300 hover:bg-slate-800">
              Remind me later
            </button>
            <button onClick={() => act('dismissed')} className="px-3 py-1.5 rounded-lg text-gray-400 hover:text-gray-200">
              Not now
            </button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
