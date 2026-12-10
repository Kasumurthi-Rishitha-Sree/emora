import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts';
import { motion } from 'framer-motion';
import { useTheme } from '../context/ThemeContext';

interface StressDataPoint {
  time: string;
  stress: number;
  timestamp?: string;
}

interface StressLineChartProps {
  data: StressDataPoint[];
  title: string;
}

export const StressLineChart = ({ data, title }: StressLineChartProps) => {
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

  const stressColor = '#ff6b35';

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6"
      style={{
        borderColor: getBorderColor(),
        boxShadow: `0 0 20px ${colors.primaryGlow.replace('0.5', '0.2')}`,
      }}
    >
      <h3 className="text-xl font-bold mb-4" style={{ color: getTextColor() }}>
        {title}
      </h3>
      <div style={{ width: '100%', height: '450px', minHeight: '450px' }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart 
            data={data} 
            margin={{ top: 10, right: 30, left: 20, bottom: 60 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" opacity={0.3} />
            <XAxis
              dataKey="time"
              stroke="#888"
              style={{ fontSize: '11px' }}
              angle={-45}
              textAnchor="end"
              height={80}
              interval="preserveStartEnd"
              tick={{ fill: '#888' }}
            />
            <YAxis
              stroke="#888"
              domain={[0, 100]}
              style={{ fontSize: '12px' }}
              tick={{ fill: '#888' }}
              label={{ 
                value: 'Stress %', 
                angle: -90, 
                position: 'insideLeft', 
                style: { fill: '#888', fontSize: '14px' } 
              }}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: '#1e293b',
                border: `1px solid ${getTextColor()}`,
                borderRadius: '8px',
                color: '#fff',
                padding: '10px',
              }}
              formatter={(value: number) => [`${value.toFixed(1)}%`, 'Stress']}
              labelFormatter={(label) => `Time: ${label}`}
            />
            <Legend 
              wrapperStyle={{ paddingTop: '10px' }}
              iconType="line"
            />
            <Line
              type="monotone"
              dataKey="stress"
              name="Stress Level"
              stroke={stressColor}
              strokeWidth={3}
              dot={{ fill: stressColor, r: 5, strokeWidth: 2, stroke: '#fff' }}
              activeDot={{ r: 8, stroke: stressColor, strokeWidth: 2 }}
              style={{
                filter: `drop-shadow(0 0 6px ${stressColor})`,
              }}
              animationDuration={800}
              isAnimationActive={true}
              connectNulls={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </motion.div>
  );
};

