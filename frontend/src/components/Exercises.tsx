import { useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import type { Activity } from '../api/types';
import { SmallButton } from './ui';

const PHASES = [
  { label: 'Breathe in', secs: 4, scale: 1.35 },
  { label: 'Hold', secs: 4, scale: 1.35 },
  { label: 'Breathe out', secs: 4, scale: 0.8 },
  { label: 'Hold', secs: 4, scale: 0.8 },
];

export const BreathingExercise = ({ cycles = 6, onDone }: { cycles?: number; onDone: () => void }) => {
  const cycleLen = PHASES.reduce((a, p) => a + p.secs, 0);
  const total = cycleLen * cycles;
  const [elapsed, setElapsed] = useState(0);
  const [running, setRunning] = useState(true);
  const doneRef = useRef(false);
  const finished = elapsed >= total;

  useEffect(() => {
    if (!running || finished) return;
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [running, finished]);

  useEffect(() => {
    if (finished && !doneRef.current) {
      doneRef.current = true;
      onDone();
    }
  }, [finished, onDone]);

  // derive the current phase from elapsed seconds (no side effects in state updaters)
  const inCycle = elapsed % cycleLen;
  let acc = 0;
  let phase = 0;
  for (let i = 0; i < PHASES.length; i++) {
    if (inCycle < acc + PHASES[i].secs) {
      phase = i;
      break;
    }
    acc += PHASES[i].secs;
  }
  const left = acc + PHASES[phase].secs - inCycle;
  const cycle = Math.floor(elapsed / cycleLen) + 1;

  return (
    <div className="flex flex-col items-center py-6">
      <motion.div
        animate={{ scale: finished ? 1 : PHASES[phase].scale }}
        transition={{ duration: PHASES[phase].secs, ease: 'easeInOut' }}
        className="w-40 h-40 rounded-full border-4 border-cyan-400/70 bg-cyan-400/10 flex items-center justify-center shadow-[0_0_40px_rgba(0,255,255,0.3)]"
      >
        <div className="text-center" aria-live="polite">
          <div className="text-lg text-white">{finished ? 'Well done' : PHASES[phase].label}</div>
          {!finished && <div className="text-3xl font-bold text-cyan-300">{left}</div>}
        </div>
      </motion.div>
      <div className="text-sm text-gray-400 mt-6">{finished ? `${cycles} rounds completed` : `Round ${Math.min(cycle, cycles)} of ${cycles}`}</div>
      {!finished && (
        <div className="mt-3">
          <SmallButton onClick={() => setRunning((r) => !r)}>{running ? 'Pause' : 'Resume'}</SmallButton>
        </div>
      )}
    </div>
  );
};

const GROUNDING = [
  { n: 5, sense: 'see', hint: 'Look around and name five things you can see.' },
  { n: 4, sense: 'touch', hint: 'Notice four things you can feel: your feet on the floor, fabric, air on your skin.' },
  { n: 3, sense: 'hear', hint: 'Listen for three sounds, near or far.' },
  { n: 2, sense: 'smell', hint: 'Find two things you can smell, or recall two smells you like.' },
  { n: 1, sense: 'taste', hint: 'Notice one thing you can taste, or take a sip of water.' },
];

export const GroundingExercise = ({ onDone }: { onDone: () => void }) => {
  const [step, setStep] = useState(0);
  const done = step >= GROUNDING.length;
  return (
    <div className="py-4">
      {done ? (
        <p className="text-center text-gray-200 py-6">You've walked through all five senses. Take one more slow breath.</p>
      ) : (
        <>
          <div className="text-center">
            <div className="text-6xl font-bold text-cyan-300">{GROUNDING[step].n}</div>
            <div className="text-xl text-white mt-2">things you can {GROUNDING[step].sense}</div>
            <p className="text-sm text-gray-400 mt-3 max-w-sm mx-auto">{GROUNDING[step].hint}</p>
          </div>
          <div className="flex justify-center gap-2 mt-6">
            {GROUNDING.map((_, i) => (
              <span key={i} className={`w-2.5 h-2.5 rounded-full ${i <= step ? 'bg-cyan-400' : 'bg-slate-700'}`} />
            ))}
          </div>
          <div className="flex justify-center mt-6">
            <SmallButton
              tone="accent"
              onClick={() => {
                if (step === GROUNDING.length - 1) onDone();
                setStep(step + 1);
              }}
            >
              {step === GROUNDING.length - 1 ? 'Finish' : 'Next'}
            </SmallButton>
          </div>
        </>
      )}
    </div>
  );
};

const STEPS: Record<string, string[]> = {
  mindful_minute: ['Sit comfortably and let your shoulders drop.', 'Notice the breath moving in and out, without changing it.', 'When your mind wanders, gently come back to the breath.'],
  stretch_break: ['Roll your neck slowly, three times each way.', 'Lift your shoulders to your ears, hold, and let them fall.', 'Stand, reach up, then fold forward slowly and hang loose for a few breaths.'],
  short_break: ['Step away from your screen.', 'Walk, stretch or look out of a window.', 'Come back when the timer ends.'],
  drink_water: ['Pour a glass of water.', 'Drink it slowly.', 'Take two unhurried breaths before you return.'],
  positive_reflection: ['Think of three things that went okay today, however small.', 'For each, notice why it mattered to you.', 'If you like, write them in your journal.'],
  contact_trusted_person: ['Think of one person you feel safe with.', 'Send a short message: even "thinking of you, free to talk later?" is enough.', 'You do not have to explain everything.'],
};

export const TimedExercise = ({ activity, onDone }: { activity: Activity; onDone: () => void }) => {
  const total = Math.max(1, activity.minutes) * 60;
  const [left, setLeft] = useState(total);
  const [running, setRunning] = useState(false);
  const doneRef = useRef(false);

  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setLeft((l) => Math.max(0, l - 1)), 1000);
    return () => clearInterval(t);
  }, [running]);

  useEffect(() => {
    if (left === 0 && !doneRef.current) {
      doneRef.current = true;
      setRunning(false);
      onDone();
    }
  }, [left, onDone]);

  const steps = STEPS[activity.activity_id] || [activity.description];
  return (
    <div className="py-4">
      <ol className="list-decimal list-inside space-y-2 text-gray-200 mb-6">
        {steps.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ol>
      {activity.minutes > 0 && (
        <div className="text-center">
          <div className="text-4xl font-bold text-cyan-300 tabular-nums">
            {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}
          </div>
          <div className="flex justify-center gap-2 mt-3">
            {left > 0 ? (
              <SmallButton tone="accent" onClick={() => setRunning((r) => !r)}>
                {running ? 'Pause' : left === total ? 'Start timer' : 'Resume'}
              </SmallButton>
            ) : (
              <span className="text-emerald-300">Done</span>
            )}
            {left > 0 && (
              <SmallButton
                onClick={() => {
                  setLeft(0);
                }}
              >
                I'm done
              </SmallButton>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
