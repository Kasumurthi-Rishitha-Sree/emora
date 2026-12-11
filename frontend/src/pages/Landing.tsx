import { motion } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, BookOpen, Brain, Droplet, HeartHandshake, ShieldCheck, Sparkles } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const FEATURES = [
  { icon: Sparkles, title: 'Daily check-ins', text: 'Name how you feel in a few taps and watch your patterns over time.', tint: 'bg-cyan-500/15 text-cyan-300' },
  { icon: BookOpen, title: 'Private journal', text: 'Write freely. EMORA reflects back gently and keeps your words private.', tint: 'bg-pink-500/15 text-pink-300' },
  { icon: Brain, title: 'Live sessions', text: 'Talk hands-free with a companion that listens to your voice and expression.', tint: 'bg-purple-500/15 text-purple-300' },
  { icon: Droplet, title: 'Healthy habits', text: 'Water, sleep, movement and caffeine, with XP for getting closer to healthy goals.', tint: 'bg-emerald-500/15 text-emerald-300' },
  { icon: HeartHandshake, title: 'Close friends', text: 'Cheer each other on, share a little of your day and message the people you trust.', tint: 'bg-amber-500/15 text-amber-300' },
  { icon: ShieldCheck, title: 'Help when it matters', text: 'One tap SOS alerts your trusted contacts, with helplines always in reach.', tint: 'bg-red-500/15 text-red-300' },
];

export const Landing = () => {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const go = () => navigate(isAuthenticated ? '/dashboard' : '/login');

  return (
    <div className="min-h-screen">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 py-16 sm:py-24">
        <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }} className="text-center max-w-3xl mx-auto">
          <span className="inline-flex items-center gap-2 glass rounded-full px-4 py-1.5 text-sm text-gray-300 shadow-soft">
            <span className="h-2 w-2 rounded-full bg-emerald-400" /> Your emotional wellness companion
          </span>
          <h1 className="mt-6 text-4xl sm:text-6xl font-bold tracking-tight text-gray-50 leading-[1.1]">
            Understand how you feel,{' '}
            <span className="bg-gradient-to-r from-cyan-500 via-purple-500 to-pink-500 bg-clip-text text-transparent">one gentle step at a time.</span>
          </h1>
          <p className="mt-5 text-lg text-gray-400">
            EMORA helps you check in with yourself, build healthy habits and stay close to the people who care about you.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <motion.button
              onClick={go}
              whileHover={{ y: -2 }}
              whileTap={{ scale: 0.98 }}
              className="inline-flex items-center gap-2 px-7 py-3.5 rounded-2xl text-base font-semibold text-onaccent bg-gradient-to-r from-cyan-500 to-pink-500 shadow-lift"
            >
              {isAuthenticated ? 'Open your dashboard' : 'Get started'} <ArrowRight size={18} />
            </motion.button>
          </div>
        </motion.div>

        <div className="mt-20 grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {FEATURES.map(({ icon: Icon, title, text, tint }, i) => (
            <motion.div
              key={title}
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.1 + i * 0.06, duration: 0.4 }}
              whileHover={{ y: -4 }}
              className="glass rounded-3xl p-6 shadow-soft hover:shadow-lift transition-shadow"
            >
              <span className={`h-11 w-11 rounded-2xl flex items-center justify-center ${tint}`}><Icon size={21} /></span>
              <h2 className="mt-4 text-lg font-semibold text-gray-100">{title}</h2>
              <p className="mt-1.5 text-sm text-gray-400 leading-relaxed">{text}</p>
            </motion.div>
          ))}
        </div>

        <p className="mt-14 text-center text-xs text-gray-500 max-w-xl mx-auto">
          EMORA supports your wellbeing but is not a medical service. In an emergency, call 112. In India, Tele-MANAS (14416) offers free mental health support.
        </p>
      </div>
    </div>
  );
};
