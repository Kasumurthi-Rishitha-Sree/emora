import { motion } from 'framer-motion';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts';

interface EmotionRingProps {
  emotions: {
    happy: number;
    sad: number;
    angry: number;
    neutral: number;
  };
}

const COLORS = {
  happy: '#00ff88',
  sad: '#0088ff',
  angry: '#ff0088',
  neutral: '#888888',
};

export const EmotionRing = ({ emotions }: EmotionRingProps) => {
  const data = [
    { name: 'Happy', value: emotions.happy, color: COLORS.happy },
    { name: 'Sad', value: emotions.sad, color: COLORS.sad },
    { name: 'Angry', value: emotions.angry, color: COLORS.angry },
    { name: 'Neutral', value: emotions.neutral, color: COLORS.neutral },
  ].filter(item => item.value > 0);

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.8 }}
      animate={{ opacity: 1, scale: 1 }}
      className="relative w-full h-64"
    >
      <ResponsiveContainer>
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            innerRadius={60}
            outerRadius={100}
            paddingAngle={5}
            dataKey="value"
          >
            {data.map((entry, index) => (
              <Cell key={`cell-${index}`} fill={entry.color} />
            ))}
          </Pie>
          <Tooltip
            contentStyle={{
              backgroundColor: '#1e293b',
              border: '1px solid #00ffff',
              borderRadius: '8px',
              color: '#fff',
            }}
          />
        </PieChart>
      </ResponsiveContainer>
      <div className="absolute inset-0 flex items-center justify-center">
        <div className="text-center">
          <div className="text-xl font-bold text-cyan-400">Emotions</div>
        </div>
      </div>
    </motion.div>
  );
};
