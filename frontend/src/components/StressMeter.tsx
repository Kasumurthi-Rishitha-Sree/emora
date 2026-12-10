import { motion } from 'framer-motion';

interface StressMeterProps {
  stress: number;
}

export const StressMeter = ({ stress }: StressMeterProps) => {
  const getStressColor = (value: number) => {
    if (value < 30) return '#00ff88';
    if (value < 60) return '#ffaa00';
    return '#ff0088';
  };

  const getStressLabel = (value: number) => {
    if (value < 30) return 'Low';
    if (value < 60) return 'Moderate';
    return 'High';
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-slate-800/50 rounded-xl p-4 border border-cyan-500/30"
    >
      <div className="text-lg font-semibold mb-4 text-cyan-400">Stress Level</div>
      <div className="relative h-10 bg-slate-900 rounded-full overflow-hidden border border-slate-700">
        <motion.div
          className="h-full rounded-full"
          style={{ backgroundColor: getStressColor(stress) }}
          initial={{ width: 0 }}
          animate={{ width: `${stress}%` }}
          transition={{ duration: 1, ease: 'easeOut' }}
        />
        <div className="absolute inset-0 flex items-center justify-center text-sm font-bold text-white">
          {stress.toFixed(1)}% - {getStressLabel(stress)}
        </div>
      </div>
      <div className="mt-4 flex justify-between text-xs text-gray-400">
        <span>Low</span>
        <span>Moderate</span>
        <span>High</span>
      </div>
    </motion.div>
  );
};
