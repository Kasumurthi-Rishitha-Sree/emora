import { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { faceApi, FaceStatus } from '../api/face';
import { storage, EmotionChunk, SessionSummary } from '../utils/storage';
import { buildMegaModelReport, downloadReport, StressTrendSummary, StressPoint } from '../utils/reportBuilder';
import { EmotionPieChart } from '../components/EmotionPieChart';
import { StressLineChart } from '../components/StressLineChart';
import { StressWarningModal } from '../components/StressWarningModal';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { LogOut } from 'lucide-react';

export const StressAnalytics = () => {
  const { user, logout } = useAuth();
  const { colors } = useTheme();
  const [liveChunks, setLiveChunks] = useState<EmotionChunk[]>([]);
  const [sessionSummary, setSessionSummary] = useState<SessionSummary | null>(null);
  const [weeklySummary, setWeeklySummary] = useState<any>(null);
  const [monthlySummary, setMonthlySummary] = useState<any>(null);
  const navigate = useNavigate();
  const [selectedMonth, setSelectedMonth] = useState<string>('');
  const [selectedYear, setSelectedYear] = useState<number>(new Date().getFullYear());
  const [isLive, setIsLive] = useState(false);
  const [loading, setLoading] = useState(false);
  const [showStressWarning, setShowStressWarning] = useState(false);
  const [sessionStressLevel, setSessionStressLevel] = useState<number>(0);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const lastTimestampRef = useRef<string | null>(null);
  const sessionStartTimeRef = useRef<string | null>(null);
  const lastWarningTimestampRef = useRef<string | null>(null);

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

  useEffect(() => {
    if (!user) return;

    const loadHistoricalData = () => {
      const summaries = storage.getSessionSummaries(user.id);
      if (summaries.length > 0) {
        const latest = summaries[summaries.length - 1];
        setSessionSummary(latest);
      }

      const weekly = storage.getWeeklySummary(user.id);
      if (weekly.length > 0) {
        const avg = weekly.reduce(
          (acc, day) => ({
            happy: acc.happy + day.avg_happy,
            sad: acc.sad + day.avg_sad,
            angry: acc.angry + day.avg_angry,
            neutral: acc.neutral + day.avg_neutral,
          }),
          { happy: 0, sad: 0, angry: 0, neutral: 0 }
        );
        const count = weekly.length;
        setWeeklySummary({
          happy: avg.happy / count,
          sad: avg.sad / count,
          angry: avg.angry / count,
          neutral: avg.neutral / count,
        });
      }

      const now = new Date();
      const currentMonth = (now.getMonth() + 1).toString().padStart(2, '0');
      setSelectedMonth(currentMonth);
      loadMonthlyData(currentMonth, now.getFullYear());
    };

    loadHistoricalData();
  }, [user]);

  const loadMonthlyData = (month: string, year: number) => {
    if (!user) return;
    const monthly = storage.getMonthlySummary(user.id, month, year);
    if (monthly.length > 0) {
      const avg = monthly.reduce(
        (acc, day) => ({
          happy: acc.happy + day.avg_happy,
          sad: acc.sad + day.avg_sad,
          angry: acc.angry + day.avg_angry,
          neutral: acc.neutral + day.avg_neutral,
        }),
        { happy: 0, sad: 0, angry: 0, neutral: 0 }
      );
      const count = monthly.length;
      setMonthlySummary({
        happy: avg.happy / count,
        sad: avg.sad / count,
        angry: avg.angry / count,
        neutral: avg.neutral / count,
      });
    } else {
      setMonthlySummary(null);
    }
  };

  const fetchLiveData = async () => {
    if (!user) return;
    try {
      const status: FaceStatus = await faceApi.getStatus();
      console.log('Face status:', status);
      
      // Also check last_emotions if window_average is not available yet
      const emotionData = status.window_average || status.last_emotions;
      
      if (status.status === 'running' && emotionData && status.last_update) {
        if (status.last_update !== lastTimestampRef.current) {
          lastTimestampRef.current = status.last_update;
          
          const chunk: EmotionChunk = {
            timestamp: status.last_update,
            happy: Number(emotionData.happy) || 0,
            sad: Number(emotionData.sad) || 0,
            angry: Number(emotionData.angry) || 0,
            neutral: Number(emotionData.neutral) || 0,
            stress: Number(status.stress) || 0,
          };

          console.log('New chunk:', chunk);

          if (!sessionStartTimeRef.current) {
            sessionStartTimeRef.current = new Date().toISOString();
          }

          setLiveChunks((prev) => {
            const updated = [...prev, chunk];
            storage.saveChunk(user.id, chunk);
            console.log('Live chunks updated:', updated.length);
            return updated;
          });
        }
      }
    } catch (err) {
      console.error('Failed to fetch live data:', err);
    }
  };

  const startLiveMonitoring = async () => {
    if (!user) return;
    setLoading(true);
    try {
      await faceApi.start();
      setIsLive(true);
      sessionStartTimeRef.current = new Date().toISOString();
      setLiveChunks([]);
      storage.clearCurrentSession(user.id);
      
      intervalRef.current = setInterval(fetchLiveData, 10000);
    } catch (err) {
      console.error('Failed to start monitoring:', err);
    } finally {
      setLoading(false);
    }
  };

  const stopLiveMonitoring = async () => {
    if (!user) return;
    setLoading(true);
    try {
      await faceApi.stop();
      setIsLive(false);
      
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }

      const chunks = storage.getCurrentSessionChunks(user.id);
      if (chunks.length > 0 && sessionStartTimeRef.current) {
        const avg_happy = chunks.reduce((sum, c) => sum + c.happy, 0) / chunks.length;
        const avg_sad = chunks.reduce((sum, c) => sum + c.sad, 0) / chunks.length;
        const avg_angry = chunks.reduce((sum, c) => sum + c.angry, 0) / chunks.length;
        const avg_neutral = chunks.reduce((sum, c) => sum + c.neutral, 0) / chunks.length;
        const avg_stress = chunks.reduce((sum, c) => sum + c.stress, 0) / chunks.length;
        
        if (isNaN(avg_happy) || isNaN(avg_sad) || isNaN(avg_angry) || isNaN(avg_neutral) || isNaN(avg_stress)) {
          return;
        }

        const summary: SessionSummary = {
          sessionId: `session_${Date.now()}`,
          date: new Date().toISOString().split('T')[0],
          startTime: sessionStartTimeRef.current,
          endTime: new Date().toISOString(),
          chunks,
          avg_happy: avg_happy || 0,
          avg_sad: avg_sad || 0,
          avg_angry: avg_angry || 0,
          avg_neutral: avg_neutral || 0,
          avg_stress: avg_stress || 0,
        };

        storage.saveSessionSummary(user.id, summary);
        setSessionSummary(summary);
        storage.clearCurrentSession(user.id);
        
        // Check if stress level is high and show warning
        if (avg_stress >= 60) {
          triggerStressWarning(avg_stress, summary.endTime);
        }
        
        const weekly = storage.getWeeklySummary(user.id);
        if (weekly.length > 0) {
          const avg = weekly.reduce(
            (acc, day) => ({
              happy: acc.happy + day.avg_happy,
              sad: acc.sad + day.avg_sad,
              angry: acc.angry + day.avg_angry,
              neutral: acc.neutral + day.avg_neutral,
            }),
            { happy: 0, sad: 0, angry: 0, neutral: 0 }
          );
          const count = weekly.length;
          setWeeklySummary({
            happy: avg.happy / count,
            sad: avg.sad / count,
            angry: avg.angry / count,
            neutral: avg.neutral / count,
          });
        }

        loadMonthlyData(selectedMonth, selectedYear);
      }
      
      sessionStartTimeRef.current = null;
      lastTimestampRef.current = null;
    } catch (err) {
      console.error('Failed to stop monitoring:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
      }
    };
  }, []);

  const convertToPieData = (data: { happy: number; sad: number; angry: number; neutral: number }) => {
    const happy = Number(data.happy) || 0;
    const sad = Number(data.sad) || 0;
    const angry = Number(data.angry) || 0;
    const neutral = Number(data.neutral) || 0;
    
    const total = happy + sad + angry + neutral;
    if (total === 0) {
      console.log('No data to convert:', data);
      return [];
    }
    
    const result = [
      { name: 'Happy', value: Math.max(0, happy) },
      { name: 'Sad', value: Math.max(0, sad) },
      { name: 'Angry', value: Math.max(0, angry) },
      { name: 'Neutral', value: Math.max(0, neutral) },
    ].filter((item) => item.value > 0);
    
    console.log('Converted pie data:', result);
    return result;
  };

  const getLatestChunk = () => {
    if (liveChunks.length === 0) return null;
    return liveChunks[liveChunks.length - 1];
  };

  const latestChunk = getLatestChunk();
  const livePieData = latestChunk ? convertToPieData(latestChunk) : null;

  // Combine live chunks and session chunks for stress line chart
  const stressLineData = (() => {
    const allChunks: EmotionChunk[] = [];
    
    // Add live chunks if available
    if (liveChunks.length > 0) {
      allChunks.push(...liveChunks);
    }
    
    // Add session chunks if available
    if (sessionSummary && sessionSummary.chunks.length > 0) {
      allChunks.push(...sessionSummary.chunks);
    }
    
    if (allChunks.length === 0) return [];
    
    // Sort by timestamp
    allChunks.sort((a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime());
    
    return allChunks.map((chunk, index) => {
      const date = new Date(chunk.timestamp);
      return {
        time: date.toLocaleTimeString('en-US', { 
          hour: '2-digit', 
          minute: '2-digit', 
          second: '2-digit',
          hour12: true 
        }),
        stress: Number(chunk.stress) || 0,
        timestamp: chunk.timestamp,
        index: index + 1,
      };
    });
  })();

  const stressTrendSummary: StressTrendSummary = (() => {
    const values = stressLineData.map((d) => Number(d.stress) || 0).filter((v) => !Number.isNaN(v));
    if (values.length === 0) {
      return { points: 0, min: null, max: null, avg: null, latest: null, change: null, direction: 'unknown' };
    }
    const min = Math.min(...values);
    const max = Math.max(...values);
    const avg = values.reduce((a, b) => a + b, 0) / values.length;
    const latest = values[values.length - 1];
    const first = values[0];
    const change = latest - first;
    const direction = Math.abs(change) < 1 ? 'flat' : change > 0 ? 'up' : 'down';
    return { points: values.length, min, max, avg, latest, change, direction };
  })();

  const suggestions: string[] = (() => {
    const list: string[] = [];
    const latestStress = stressTrendSummary.latest ?? 0;
    const maxStress = stressTrendSummary.max ?? 0;

    if (maxStress >= 70 || latestStress >= 70) {
      list.push('Stress reached a high spike. Take a break now, hydrate, and practice 4-7-8 breathing for 2 minutes.');
    } else if (maxStress >= 60 || latestStress >= 60) {
      list.push('Stress is elevated. Pause activity, do slow diaphragmatic breaths, and re-check in 5 minutes.');
    } else if (stressTrendSummary.avg && stressTrendSummary.avg >= 40) {
      list.push('Stress is moderate. Monitor for spikes and maintain steady breathing.');
    } else {
      list.push('Stress looks low. Keep healthy habits and continue checking in periodically.');
    }
    if (sessionSummary) {
      list.push('Review your session averages to spot recurring patterns in emotions.');
    }
    if (!weeklySummary || !monthlySummary) {
      list.push('Collect more weekly/monthly data to see longer-term trends.');
    }
    if (!livePieData) {
      list.push('Run live monitoring to capture current emotional distribution.');
    }
    return list;
  })();

  const stressSeries: StressPoint[] = stressLineData.map((d) => ({
    time: d.time,
    timestamp: d.timestamp || '',
    stress: Number(d.stress) || 0,
  }));

  const sessionPieData = sessionSummary
    ? convertToPieData({
        happy: sessionSummary.avg_happy,
        sad: sessionSummary.avg_sad,
        angry: sessionSummary.avg_angry,
        neutral: sessionSummary.avg_neutral,
      })
    : null;

  const weeklyPieData = weeklySummary ? convertToPieData(weeklySummary) : null;
  const monthlyPieData = monthlySummary ? convertToPieData(monthlySummary) : null;

  const handleDownloadReport = () => {
    const report = buildMegaModelReport({
      userName: user?.username,
      latestChunk,
      sessionSummary,
      weeklySummary,
      monthlySummary,
      stressTrend: stressTrendSummary,
      suggestions,
      stressSeries,
    });
    downloadReport(`mega-model-report-${new Date().toISOString().slice(0, 10)}.txt`, report);
  };

  // Combine live chunks and session chunks for stress line chart
  const triggerStressWarning = useCallback(
    (level: number, timestamp: string) => {
      if (lastWarningTimestampRef.current === timestamp) return;
      lastWarningTimestampRef.current = timestamp;
      setSessionStressLevel(level);
      setShowStressWarning(true);
    },
    []
  );

  // Trigger high-stress warning when latest stress value crosses threshold (>= 60)
  useEffect(() => {
    if (stressLineData.length === 0) return;
    const latest = stressLineData[stressLineData.length - 1];
    if (latest.stress >= 60) {
      triggerStressWarning(latest.stress, latest.timestamp || `${latest.time}-${latest.index}`);
    }
  }, [stressLineData, triggerStressWarning]);

  const months = Array.from({ length: 12 }, (_, i) => {
    const month = (i + 1).toString().padStart(2, '0');
    return { value: month, label: new Date(2000, i, 1).toLocaleString('default', { month: 'long' }) };
  });

  const years = Array.from({ length: 5 }, (_, i) => new Date().getFullYear() - i);

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-black p-4">
      <div className="container mx-auto max-w-7xl">
        <div className="flex items-center justify-between mb-8">
          <motion.div initial={{ opacity: 0, y: -20 }} animate={{ opacity: 1, y: 0 }}>
            <h1 className="text-4xl font-bold mb-2" style={{ color: getTextColor() }}>
              Analytics Dashboard
            </h1>
            <p className="text-gray-400">Welcome, {user?.username}</p>
          </motion.div>
          <motion.button
            onClick={logout}
            className="flex items-center gap-2 px-4 py-2 rounded-lg border transition-all"
            style={{
              borderColor: getBorderColor(),
              color: getTextColor(),
            }}
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
          >
            <LogOut size={18} />
            Logout
          </motion.button>
        </div>

        <div className="mb-6 flex gap-4">
          <motion.button
            onClick={isLive ? stopLiveMonitoring : startLiveMonitoring}
            disabled={loading}
            className="px-6 py-3 rounded-lg font-semibold text-white transition-all"
            style={{
              background: isLive
                ? 'linear-gradient(to right, #ef4444, #dc2626)'
                : colors.primaryText.includes('cyan')
                ? 'linear-gradient(to right, #22d3ee, #3b82f6)'
                : colors.primaryText.includes('green')
                ? 'linear-gradient(to right, #4ade80, #10b981)'
                : 'linear-gradient(to right, #a78bfa, #ec4899)',
              boxShadow: `0 0 20px ${colors.primaryGlow}`,
            }}
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
          >
            {loading ? <LoadingSpinner /> : isLive ? 'Stop Live Monitoring' : 'Start Live Monitoring'}
          </motion.button>
          <motion.button
            onClick={handleDownloadReport}
            className="px-6 py-3 rounded-lg font-semibold text-white transition-all border border-cyan-500/40 bg-slate-800/60"
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
          >
            Download Mega Model Report
          </motion.button>
          <motion.button
            onClick={() => {
              if (!user) return;
              
              // Create multiple test chunks with varying stress levels for a proper line chart
              const now = new Date();
              const testChunks: EmotionChunk[] = [];
              
              for (let i = 0; i < 10; i++) {
                const timestamp = new Date(now.getTime() - (9 - i) * 10000); // 10 second intervals
                testChunks.push({
                  timestamp: timestamp.toISOString(),
                  happy: 30 + Math.random() * 20,
                  sad: 10 + Math.random() * 15,
                  angry: 5 + Math.random() * 10,
                  neutral: 30 + Math.random() * 20,
                  stress: 20 + Math.random() * 40, // Varying stress from 20-60
                });
              }
              
              setLiveChunks(testChunks);
              testChunks.forEach(chunk => storage.saveChunk(user.id, chunk));
              
              const avg_happy = testChunks.reduce((sum, c) => sum + c.happy, 0) / testChunks.length;
              const avg_sad = testChunks.reduce((sum, c) => sum + c.sad, 0) / testChunks.length;
              const avg_angry = testChunks.reduce((sum, c) => sum + c.angry, 0) / testChunks.length;
              const avg_neutral = testChunks.reduce((sum, c) => sum + c.neutral, 0) / testChunks.length;
              const avg_stress = testChunks.reduce((sum, c) => sum + c.stress, 0) / testChunks.length;
              
              const testSummary: SessionSummary = {
                sessionId: `test_${Date.now()}`,
                date: new Date().toISOString().split('T')[0],
                startTime: testChunks[0].timestamp,
                endTime: testChunks[testChunks.length - 1].timestamp,
                chunks: testChunks,
                avg_happy,
                avg_sad,
                avg_angry,
                avg_neutral,
                avg_stress,
              };
              setSessionSummary(testSummary);
              storage.saveSessionSummary(user.id, testSummary);
              
              setWeeklySummary({ happy: avg_happy, sad: avg_sad, angry: avg_angry, neutral: avg_neutral });
              setMonthlySummary({ happy: avg_happy, sad: avg_sad, angry: avg_angry, neutral: avg_neutral });
            }}
            className="px-6 py-3 rounded-lg font-semibold text-white transition-all border"
            style={{
              borderColor: getBorderColor(),
              color: getTextColor(),
            }}
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
          >
            Load Test Data
          </motion.button>
        </div>

        <div className="grid lg:grid-cols-2 gap-6 mb-6">
          <div style={{ minHeight: '400px' }}>
            {livePieData && livePieData.length > 0 ? (
              <EmotionPieChart
                data={livePieData}
                title="LIVE EMOTION SNAPSHOT (10-SECOND WINDOW)"
                size={400}
              />
            ) : (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-8 text-center flex flex-col items-center justify-center"
                style={{ borderColor: getBorderColor(), minHeight: '400px' }}
              >
                <p className="text-gray-400 mb-2">Waiting for emotion stream...</p>
                <p className="text-xs text-gray-500">
                  {isLive ? 'Monitoring active. Data will appear after 10 seconds.' : 'Click "Start Live Monitoring" to begin.'}
                </p>
                {liveChunks.length > 0 && (
                  <p className="text-xs text-cyan-400 mt-2">Chunks collected: {liveChunks.length}</p>
                )}
              </motion.div>
            )}
          </div>

          <div style={{ minHeight: '400px' }}>
            {sessionPieData && sessionPieData.length > 0 ? (
              <EmotionPieChart data={sessionPieData} title="SESSION EMOTIONAL PROFILE" size={400} />
            ) : (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-8 text-center flex items-center justify-center"
                style={{ borderColor: getBorderColor(), minHeight: '400px' }}
              >
                <p className="text-gray-400">No session data yet.</p>
              </motion.div>
            )}
          </div>
        </div>

        <div className="mb-6">
          {stressLineData.length > 0 ? (
            <StressLineChart data={stressLineData} title="STRESS VS TIME" />
          ) : (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-8 text-center flex items-center justify-center"
              style={{ borderColor: getBorderColor(), minHeight: '450px' }}
            >
              <div>
                <p className="text-gray-400 mb-2">No stress data available</p>
                <p className="text-xs text-gray-500">
                  Start a session and collect data to see stress trends over time
                </p>
              </div>
            </motion.div>
          )}
        </div>

        <div className="grid lg:grid-cols-2 gap-6 mb-6">
          <div style={{ minHeight: '400px' }}>
            {weeklyPieData && weeklyPieData.length > 0 ? (
              <EmotionPieChart data={weeklyPieData} title="📆 This Week's Mental Snapshot" size={400} />
            ) : (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-8 text-center flex items-center justify-center"
                style={{ borderColor: getBorderColor(), minHeight: '400px' }}
              >
                <p className="text-gray-400">No weekly data available.</p>
              </motion.div>
            )}
          </div>

          <div>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 mb-4"
              style={{ borderColor: getBorderColor() }}
            >
              <h3 className="text-lg font-bold mb-4" style={{ color: getTextColor() }}>
                📅 Monthly Emotion Analysis
              </h3>
              <div className="grid grid-cols-2 gap-4 mb-4">
                <div>
                  <label className="block text-sm text-gray-400 mb-2">Month</label>
                  <select
                    value={selectedMonth}
                    onChange={(e) => {
                      setSelectedMonth(e.target.value);
                      loadMonthlyData(e.target.value, selectedYear);
                    }}
                    className="w-full bg-slate-800/50 border border-slate-700 rounded-lg px-4 py-2 text-white focus:outline-none"
                    style={{
                      borderColor: 'rgba(148, 163, 184, 0.3)',
                    }}
                  >
                    {months.map((m) => (
                      <option key={m.value} value={m.value}>
                        {m.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-gray-400 mb-2">Year</label>
                  <select
                    value={selectedYear}
                    onChange={(e) => {
                      const year = parseInt(e.target.value);
                      setSelectedYear(year);
                      loadMonthlyData(selectedMonth, year);
                    }}
                    className="w-full bg-slate-800/50 border border-slate-700 rounded-lg px-4 py-2 text-white focus:outline-none"
                    style={{
                      borderColor: 'rgba(148, 163, 184, 0.3)',
                    }}
                  >
                    {years.map((y) => (
                      <option key={y} value={y}>
                        {y}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </motion.div>

            <div style={{ minHeight: '400px' }}>
              {monthlyPieData && monthlyPieData.length > 0 ? (
                <EmotionPieChart data={monthlyPieData} title={`Monthly Summary (${months.find((m) => m.value === selectedMonth)?.label} ${selectedYear})`} size={400} />
              ) : (
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-8 text-center flex items-center justify-center"
                  style={{ borderColor: getBorderColor(), minHeight: '400px' }}
                >
                  <p className="text-gray-400">No monthly data available for selected period.</p>
                </motion.div>
              )}
            </div>
          </div>
        </div>
      </div>

      <StressWarningModal
        isOpen={showStressWarning}
        onClose={() => setShowStressWarning(false)}
        stressLevel={sessionStressLevel}
        onViewResources={() => {
          setShowStressWarning(false);
          navigate('/consultation');
        }}
      />
    </div>
  );
};
