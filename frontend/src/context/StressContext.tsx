import { createContext, useContext, useState, ReactNode, useCallback, useRef } from 'react';

interface StressDataPoint {
  timestamp: string;
  stress: number;
  t: Date;
}

type EmergencySeverity = 'elevated' | 'critical' | null;

export interface EmergencyState {
  isActive: boolean;
  severity: EmergencySeverity;
  stressValue: number | null;
  triggeredAt: number | null;
}

export interface UserLocation {
  lat: number | null;
  lng: number | null;
  accuracy: number | null;
  permission: 'unknown' | 'granted' | 'denied';
  loading: boolean;
  error: string | null;
}

interface StressContextType {
  stressHistory: StressDataPoint[];
  addStressPoint: (stress: number, timestamp: string) => void;
  clearHistory: () => void;
  latestStress: number | null;
  emergencyState: EmergencyState;
  acknowledgeEmergency: () => void;
  requestLocation: () => void;
  userLocation: UserLocation;
}

const StressContext = createContext<StressContextType | undefined>(undefined);

export const StressProvider = ({ children }: { children: ReactNode }) => {
  const [stressHistory, setStressHistory] = useState<StressDataPoint[]>([]);
  const [latestStress, setLatestStress] = useState<number | null>(null);
  const [emergencyState, setEmergencyState] = useState<EmergencyState>({
    isActive: false,
    severity: null,
    stressValue: null,
    triggeredAt: null,
  });
  const [userLocation, setUserLocation] = useState<UserLocation>({
    lat: null,
    lng: null,
    accuracy: null,
    permission: 'unknown',
    loading: false,
    error: null,
  });
  const lastTriggerRef = useRef<number>(0);
  const cooldownMs = 60_000; // avoid spamming alerts while stress stays high

  const evaluateEmergencyTrigger = useCallback((stress: number) => {
    // Trigger the popup when stress crosses 60%.
    const severity: EmergencySeverity = stress >= 60 ? 'critical' : null;

    if (!severity) {
      return;
    }

    const now = Date.now();
    const cooldownPassed = now - lastTriggerRef.current > cooldownMs;

    setEmergencyState((prev) => {
      if (prev.isActive) {
        return prev;
      }

      if (!cooldownPassed) return prev;

      lastTriggerRef.current = now;
      return {
        isActive: true,
        severity,
        stressValue: stress,
        triggeredAt: now,
      };
    });
  }, []);

  const addStressPoint = (stress: number, timestamp: string) => {
    setStressHistory(prev => {
      const newPoint: StressDataPoint = {
        timestamp,
        stress,
        t: new Date(timestamp),
      };
      const updated = [...prev, newPoint];
      return updated.slice(-100);
    });
    setLatestStress(stress);
    evaluateEmergencyTrigger(stress);
  };

  const clearHistory = () => {
    setStressHistory([]);
  };

  const acknowledgeEmergency = () => {
    setEmergencyState((prev) => ({ ...prev, isActive: false }));
    lastTriggerRef.current = Date.now();
  };

  const requestLocation = useCallback(() => {
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      setUserLocation((prev) => ({
        ...prev,
        loading: false,
        error: 'Geolocation is not available in this browser.',
      }));
      return;
    }

    setUserLocation((prev) => {
      if (prev.permission === 'denied') {
        return { ...prev, loading: false };
      }
      return { ...prev, loading: true, error: null };
    });

    navigator.geolocation.getCurrentPosition(
      (position) => {
        setUserLocation({
          lat: position.coords.latitude,
          lng: position.coords.longitude,
          accuracy: position.coords.accuracy,
          permission: 'granted',
          loading: false,
          error: null,
        });
      },
      (error) => {
        setUserLocation((prev) => ({
          ...prev,
          permission: error.code === error.PERMISSION_DENIED ? 'denied' : prev.permission,
          loading: false,
          error: error.message,
        }));
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }, []);

  return (
    <StressContext.Provider
      value={{
        stressHistory,
        addStressPoint,
        clearHistory,
        latestStress,
        emergencyState,
        acknowledgeEmergency,
        requestLocation,
        userLocation,
      }}
    >
      {children}
    </StressContext.Provider>
  );
};

export const useStressContext = () => {
  const context = useContext(StressContext);
  if (!context) {
    throw new Error('useStressContext must be used within StressProvider');
  }
  return context;
};

