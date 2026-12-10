import { PieChart, Pie, Cell, ResponsiveContainer, Legend, Tooltip } from 'recharts';
import { motion } from 'framer-motion';
import { useTheme } from '../context/ThemeContext';

interface EmotionData {
  name: string;
  value: number;
}

interface EmotionPieChartProps {
  data: EmotionData[];
  title: string;
  size?: number;
}

const EMOTION_COLORS = {
  happy: '#00ff88',
  sad: '#0088ff',
  angry: '#ff0088',
  neutral: '#888888',
};

export const EmotionPieChart = ({ data, title, size = 300 }: EmotionPieChartProps) => {
  const { colors } = useTheme();

  const getBorderColor = () => {
    if (colors.primaryBorder.includes('cyan')) return 'rgba(6, 182, 212, 0.3)';
    if (colors.primaryBorder.includes('green')) return 'rgba(34, 197, 94, 0.3)';
    return 'rgba(168, 85, 247, 0.3)';
  };

  const getTextColor = () => {
    if (colors.primaryText.includes('cyan')) return '#22d3ee';
    if (colors.primaryText.includes('green')) return '#4ade80';
    return '#a78bfa';
  };

  if (!data || data.length === 0) {
    return (
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-8 text-center flex items-center justify-center"
        style={{ borderColor: getBorderColor(), minHeight: `${size}px` }}
      >
        <p className="text-gray-400">No data available</p>
      </motion.div>
    );
  }

  const renderCustomLabel = ({ cx, cy, midAngle, innerRadius, outerRadius, percent }: any) => {
    const RADIAN = Math.PI / 180;
    const radius = innerRadius + (outerRadius - innerRadius) * 0.5;
    const x = cx + radius * Math.cos(-midAngle * RADIAN);
    const y = cy + radius * Math.sin(-midAngle * RADIAN);

    return (
      <text
        x={x}
        y={y}
        fill="white"
        textAnchor={x > cx ? 'start' : 'end'}
        dominantBaseline="central"
        className="text-sm font-semibold"
      >
        {`${(percent * 100).toFixed(0)}%`}
      </text>
    );
  };

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.9 }}
      animate={{ opacity: 1, scale: 1 }}
      className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6"
      style={{
        borderColor: getBorderColor(),
        boxShadow: `0 0 20px ${colors.primaryGlow.replace('0.5', '0.2')}`,
      }}
    >
      <h3 className="text-xl font-bold mb-4 text-center" style={{ color: getTextColor() }}>
        {title}
      </h3>
      <div style={{ width: '100%', height: `${size}px`, minHeight: '300px' }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              cx="50%"
              cy="50%"
              labelLine={false}
              label={renderCustomLabel}
              outerRadius={Math.min(size / 3, 120)}
              innerRadius={Math.min(size / 6, 60)}
              fill="#8884d8"
              dataKey="value"
              animationDuration={500}
              paddingAngle={2}
            >
              {data.map((entry, index) => (
                <Cell
                  key={`cell-${index}`}
                  fill={EMOTION_COLORS[entry.name.toLowerCase() as keyof typeof EMOTION_COLORS] || '#888888'}
                  style={{
                    filter: `drop-shadow(0 0 8px ${EMOTION_COLORS[entry.name.toLowerCase() as keyof typeof EMOTION_COLORS] || '#888888'})`,
                  }}
                />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                backgroundColor: '#1e293b',
                border: `1px solid ${getTextColor()}`,
                borderRadius: '8px',
                color: '#fff',
              }}
              formatter={(value: number) => [`${value.toFixed(1)}%`, 'Value']}
            />
            <Legend
              wrapperStyle={{ color: '#fff', fontSize: '14px', paddingTop: '20px' }}
              formatter={(value) => value.charAt(0).toUpperCase() + value.slice(1)}
              verticalAlign="bottom"
              height={36}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
    </motion.div>
  );
};

