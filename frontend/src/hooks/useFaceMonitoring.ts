import { useState, useEffect, useCallback, useRef } from 'react';
import { faceApi, FaceStatus } from '../api/face';
import { useStressContext } from '../context/StressContext';

export const useFaceMonitoring = () => {
  const [status, setStatus] = useState<FaceStatus | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [polling, setPolling] = useState(false);
  const lastUpdateRef = useRef<string | null>(null);
  const { addStressPoint } = useStressContext();

  const fetchStatus = useCallback(async () => {
    try {
      const data = await faceApi.getStatus();
      setStatus(data);
      setIsRunning(data.status === 'running');
      setError(null);

      if (data.stress !== null && data.last_update && data.last_update !== lastUpdateRef.current) {
        lastUpdateRef.current = data.last_update;
        addStressPoint(data.stress, data.last_update);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch status');
      setIsRunning(false);
    }
  }, [addStressPoint]);

  const start = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      await faceApi.start();
      setIsRunning(true);
      setPolling(true);
      lastUpdateRef.current = null;
      await fetchStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start monitoring');
      setIsRunning(false);
    } finally {
      setLoading(false);
    }
  }, [fetchStatus]);

  const stop = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      await faceApi.stop();
      setIsRunning(false);
      setPolling(false);
      setStatus(null);
      lastUpdateRef.current = null;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to stop monitoring');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (polling) {
      const interval = setInterval(fetchStatus, 1000);
      return () => clearInterval(interval);
    }
  }, [polling, fetchStatus]);

  const lastEmotions = status?.last_emotions || status?.window_average || null;
  const windowAverage = status?.window_average || null;
  const stress = status?.stress ?? null;
  const lastUpdate = status?.last_update || null;

  return {
    status,
    isRunning,
    loading,
    error,
    start,
    stop,
    refresh: fetchStatus,
    lastEmotions,
    windowAverage,
    stress,
    lastUpdate,
  };
};
