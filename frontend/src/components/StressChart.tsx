import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Area, AreaChart } from 'recharts';

interface StressChartProps {
  data: Array<{ time: string; stress: number; index?: number }>;
}

export const StressChart = ({ data }: StressChartProps) => {
  const safeZone = 60;

  return (
    <div className="bg-slate-900/60 backdrop-blur-md border border-cyan-500/30 rounded-2xl p-6 shadow-[0_0_20px_rgba(0,255,255,0.2)]">
      <div className="text-xl font-semibold mb-4 text-cyan-400">Stress Trend</div>
      <ResponsiveContainer width="100%" height={300}>
        <AreaChart data={data}>
          <defs>
            <linearGradient id="stressGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#00ffff" stopOpacity={0.3} />
              <stop offset="100%" stopColor="#00ffff" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis
            dataKey="time"
            stroke="#888"
            tick={{ fill: '#888', fontSize: 12 }}
          />
          <YAxis
            stroke="#888"
            domain={[0, 100]}
            tick={{ fill: '#888', fontSize: 12 }}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#1e293b',
              border: '1px solid #00ffff',
              borderRadius: '8px',
              color: '#fff',
            }}
          />
          <Area
            type="monotone"
            dataKey="stress"
            stroke="#00ffff"
            strokeWidth={2}
            fill="url(#stressGradient)"
            dot={{ fill: '#00ffff', r: 4 }}
            activeDot={{ r: 6, fill: '#00ffff' }}
          />
          <Line
            y={safeZone}
            stroke="#ffaa00"
            strokeDasharray="5 5"
            strokeWidth={1}
            label={{ value: 'Threshold', position: 'right', fill: '#ffaa00' }}
          />
        </AreaChart>
      </ResponsiveContainer>
      <div className="mt-4 flex gap-4 text-sm">
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 bg-cyan-400 rounded"></div>
          <span className="text-gray-400">Stress Level</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 border border-orange-400 border-dashed"></div>
          <span className="text-gray-400">Safe Zone Threshold (60%)</span>
        </div>
      </div>
    </div>
  );
};
