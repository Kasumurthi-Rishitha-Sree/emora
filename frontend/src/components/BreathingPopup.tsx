import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Wind, X } from 'lucide-react';

/** Small floating breathing guide in the top-right corner (4 s in, 4 s hold, 6 s out, 3 rounds). */
const PHASES = [
  { label: 'Breathe in', seconds: 4, scale: 1 },
  { label: 'Hold', seconds: 4, scale: 1 },
  { label: 'Breathe out', seconds: 6, scale: 0.55 },
] as const;
const ROUNDS = 3;

export const BreathingPopup = ({ open, reason, onClose }: { open: boolean; reason?: string; onClose: () => void }) => {
  const [step, setStep] = useState(0);
  const round = Math.floor(step / PHASES.length);
  const phase = PHASES[step % PHASES.length];
  const done = round >= ROUNDS;

  useEffect(() => {
    if (open) setStep(0);
  }, [open]);

  useEffect(() => {
    if (!open || done) return;
    const t = setTimeout(() => setStep((s) => s + 1), phase.seconds * 1000);
    return () => clearTimeout(t);
  }, [open, step, done, phase.seconds]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0, y: -16, scale: 0.95 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: -16, scale: 0.95 }}
          className="fixed top-20 right-4 z-50 w-64 rounded-2xl border border-cyan-400/40 bg-slate-900/95 backdrop-blur-md p-4 shadow-[0_0_30px_rgba(34,211,238,0.25)]"
          role="dialog"
          aria-label="Breathing exercise"
        >
          <div className="flex items-start justify-between mb-2">
            <div className="flex items-center gap-2 text-cyan-200 text-sm font-semibold">
              <Wind size={16} /> Take a breath with me
            </div>
            <button onClick={onClose} aria-label="Close breathing exercise" className="text-gray-400 hover:text-white">
              <X size={16} />
            </button>
          </div>
          {reason && <p className="text-[11px] text-gray-400 mb-2">{reason}</p>}
          <div className="flex flex-col items-center py-2">
            <div className="relative w-28 h-28 flex items-center justify-center">
              <motion.div
                className="absolute inset-0 rounded-full bg-cyan-400/20 border-2 border-cyan-300/70"
                initial={{ scale: 0.55 }}
                animate={{ scale: done ? 0.8 : phase.scale }}
                transition={{ duration: done ? 1 : phase.seconds, ease: 'easeInOut' }}
              />
              <span className="relative text-sm font-semibold text-white text-center px-2">{done ? 'Well done' : phase.label}</span>
            </div>
            <div className="text-[11px] text-gray-400 mt-2">{done ? 'How do you feel now?' : `Round ${round + 1} of ${ROUNDS}`}</div>
          </div>
          <div className="flex justify-between text-xs mt-1">
            <Link to="/wellness" className="text-cyan-300 underline">More exercises</Link>
            <button onClick={onClose} className="text-gray-400 hover:text-white">{done ? 'Close' : 'Not now'}</button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
