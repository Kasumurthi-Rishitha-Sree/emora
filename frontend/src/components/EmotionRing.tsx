import { motion } from 'framer-motion';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts';
import { emotionColor } from '../utils/theme';

interface EmotionRingProps {
  /** label -> probability (0..1) */
  emotions: Record<string, number>;
  centerLabel?: string;
}

export const EmotionRing = ({ emotions, centerLabel = 'Expressions' }: EmotionRingProps) => {
  const data = Object.entries(emotions)
    .map(([name, v]) => ({ name, value: Math.round(v * 1000) / 10, color: emotionColor(name) }))
    .filter((d) => d.value > 0.5)
    .sort((a, b) => b.value - a.value);

  return (
    <motion.div initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} className="relative w-full h-64">
      <ResponsiveContainer>
        <PieChart>
          <Pie data={data} cx="50%" cy="50%" innerRadius={60} outerRadius={100} paddingAngle={5} dataKey="value" isAnimationActive={false}>
            {data.map((entry) => (
              <Cell key={entry.name} fill={entry.color} />
            ))}
          </Pie>
          <Tooltip
            formatter={(v: number, n: string) => [`${v}%`, n]}
            contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #00ffff', borderRadius: '8px', color: '#fff' }}
          />
        </PieChart>
      </ResponsiveContainer>
      <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
        <div className="text-center">
          <div className="text-xl font-bold text-cyan-400">{centerLabel}</div>
        </div>
      </div>
    </motion.div>
  );
};
