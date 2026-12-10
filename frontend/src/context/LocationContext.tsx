import { createContext, useCallback, useContext, useState, ReactNode } from 'react';

export type LocationPermission = 'unknown' | 'granted' | 'denied' | 'unavailable' | 'unsupported' | 'timeout';

export interface UserLocation {
  lat: number | null;
  lng: number | null;
  accuracy: number | null;
  status: LocationPermission;
  loading: boolean;
  error: string | null;
}

interface LocationContextType {
  location: UserLocation;
  /** Asks the browser once (no continuous tracking). Resolves with the result, never rejects. */
  requestLocation: (timeoutMs?: number, fresh?: boolean) => Promise<UserLocation>;
}

const initial: UserLocation = { lat: null, lng: null, accuracy: null, status: 'unknown', loading: false, error: null };
const LocationContext = createContext<LocationContextType | undefined>(undefined);

export const LocationProvider = ({ children }: { children: ReactNode }) => {
  const [location, setLocation] = useState<UserLocation>(initial);

  const requestLocation = useCallback((timeoutMs = 8000, fresh = false) => {
    return new Promise<UserLocation>((resolve) => {
      if (typeof navigator === 'undefined' || !navigator.geolocation) {
        const r = { ...initial, status: 'unsupported' as const, error: 'This browser does not support location.' };
        setLocation(r);
        resolve(r);
        return;
      }
      setLocation((p) => ({ ...p, loading: true, error: null }));
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const { latitude, longitude, accuracy } = pos.coords;
          const valid = Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180;
          const r: UserLocation = valid
            ? { lat: latitude, lng: longitude, accuracy, status: 'granted', loading: false, error: null }
            : { ...initial, status: 'unavailable', error: 'The browser returned an invalid location.' };
          setLocation(r);
          resolve(r);
        },
        (err) => {
          const status: LocationPermission =
            err.code === err.PERMISSION_DENIED ? 'denied' : err.code === err.TIMEOUT ? 'timeout' : 'unavailable';
          const msg =
            status === 'denied'
              ? 'Location permission was denied.'
              : status === 'timeout'
                ? 'Finding your location took too long.'
                : 'Your location could not be determined.';
          const r = { ...initial, status, error: msg };
          setLocation(r);
          resolve(r);
        },
        { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: fresh ? 0 : 60000 },
      );
    });
  }, []);

  return <LocationContext.Provider value={{ location, requestLocation }}>{children}</LocationContext.Provider>;
};

export const useUserLocation = () => {
  const ctx = useContext(LocationContext);
  if (!ctx) throw new Error('useUserLocation must be used within LocationProvider');
  return ctx;
};
