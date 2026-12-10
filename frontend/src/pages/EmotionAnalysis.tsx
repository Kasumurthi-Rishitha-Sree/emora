import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { Camera, CameraOff, RefreshCw } from 'lucide-react';
import { useFaceMonitoring } from '../hooks/useFaceMonitoring';
import { NeonButton } from '../components/NeonButton';
import { EmotionRing } from '../components/EmotionRing';
import { StressMeter } from '../components/StressMeter';
import { EmotionCard } from '../components/EmotionCard';
import { LoadingSpinner } from '../components/LoadingSpinner';
import { ErrorDisplay } from '../components/ErrorDisplay';
import { Smile, Frown, Angry, Meh } from 'lucide-react';

export const EmotionAnalysis = () => {
  const { status, isRunning, loading, error, start, stop, refresh } = useFaceMonitoring();
  const [stressHistory, setStressHistory] = useState<Array<{ time: string; stress: number }>>([]);

  useEffect(() => {
    if (status?.stress !== undefined && status?.last_update) {
      setStressHistory(prev => {
        const newHistory = [...prev, { time: status.last_update!.split(' ')[1], stress: status.stress! }];
        return newHistory.slice(-20);
      });
    }
  }, [status?.stress, status?.last_update]);

  const emotions = status?.last_emotions || status?.window_average || {
    happy: 0,
    sad: 0,
    angry: 0,
    neutral: 0,
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-dark-bg via-dark-card to-dark-bg p-4">
      <div className="container mx-auto max-w-7xl">
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="mb-8"
        >
          <h1 className="text-4xl font-bold mb-4 text-neon-cyan">Emotion Analysis</h1>
          <div className="flex gap-4 items-center">
            <NeonButton
              onClick={isRunning ? stop : start}
              disabled={loading}
              active={isRunning}
            >
              {isRunning ? (
                <>
                  <CameraOff className="inline mr-2" size={20} />
                  Stop Monitoring
                </>
              ) : (
                <>
                  <Camera className="inline mr-2" size={20} />
                  Start Monitoring
                </>
              )}
            </NeonButton>
            <button
              onClick={refresh}
              className="neon-button"
              disabled={loading}
            >
              <RefreshCw className="inline mr-2" size={20} />
              Refresh
            </button>
          </div>
        </motion.div>

        {error && <ErrorDisplay message={error} onRetry={refresh} />}

        {loading && !status && <LoadingSpinner />}

        {status && (
          <div className="grid md:grid-cols-2 gap-6 mb-6">
            <motion.div
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              className="card-glow p-6"
            >
              <h2 className="text-2xl font-semibold mb-4 text-neon-cyan">Live Emotions</h2>
              <EmotionRing emotions={emotions} />
            </motion.div>

            <motion.div
              initial={{ opacity: 0, x: 20 }}
              animate={{ opacity: 1, x: 0 }}
            >
              {status.stress !== undefined && <StressMeter stress={status.stress} />}
            </motion.div>
          </div>
        )}

        {status && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="grid md:grid-cols-4 gap-4 mb-6"
          >
            <EmotionCard
              label="Happy"
              value={emotions.happy}
              icon={Smile}
              color="#00ff88"
            />
            <EmotionCard
              label="Sad"
              value={emotions.sad}
              icon={Frown}
              color="#0088ff"
            />
            <EmotionCard
              label="Angry"
              value={emotions.angry}
              icon={Angry}
              color="#ff0088"
            />
            <EmotionCard
              label="Neutral"
              value={emotions.neutral}
              icon={Meh}
              color="#888888"
            />
          </motion.div>
        )}

        {!isRunning && !status && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="card-glow p-8 text-center"
          >
            <Camera size={64} className="mx-auto mb-4 text-gray-500" />
            <p className="text-gray-400">Start monitoring to see real-time emotion analysis</p>
          </motion.div>
        )}
      </div>
    </div>
  );
};

