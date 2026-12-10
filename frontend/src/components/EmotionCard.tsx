import { motion } from 'framer-motion';
import { LucideIcon } from 'lucide-react';

interface EmotionCardProps {
  label: string;
  value: number;
  icon: LucideIcon;
  color: string;
}

export const EmotionCard = ({ label, value, icon: Icon, color }: EmotionCardProps) => {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.9 }}
      animate={{ opacity: 1, scale: 1 }}
      whileHover={{ scale: 1.05 }}
      className="bg-slate-900/60 backdrop-blur-md border border-cyan-500/30 rounded-xl p-4 shadow-[0_0_20px_rgba(0,255,255,0.2)]"
    >
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <Icon size={20} color={color} />
          <span className="font-semibold text-sm">{label}</span>
        </div>
        <span className="text-xl font-bold" style={{ color }}>
          {value.toFixed(1)}%
        </span>
      </div>
      <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
        <motion.div
          className="h-full rounded-full"
          style={{ backgroundColor: color }}
          initial={{ width: 0 }}
          animate={{ width: `${value}%` }}
          transition={{ duration: 1 }}
        />
      </div>
    </motion.div>
  );
};
