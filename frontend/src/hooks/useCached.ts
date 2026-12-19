import { useCallback, useEffect, useRef, useState } from 'react';
import { errorMessage } from '../api/client';

/**
 * Stale-while-revalidate: a page shows the last data it had at once (instant when you come back to it),
 * then refreshes in the background. Errors are shown only when there is nothing to show yet.
 */
const cache = new Map<string, unknown>();

export const invalidateCache = (prefix = '') => {
  for (const k of [...cache.keys()]) if (k.startsWith(prefix)) cache.delete(k);
};

export const useCached = <T,>(key: string, fetcher: () => Promise<T>) => {
  const [data, setDataState] = useState<T | null>(() => (cache.has(key) ? (cache.get(key) as T) : null));
  const [error, setError] = useState<string | null>(null);
  const fetchRef = useRef(fetcher);
  fetchRef.current = fetcher;

  const setData = useCallback((d: T) => {
    cache.set(key, d);
    setDataState(d);
  }, [key]);

  const reload = useCallback(() => {
    setError(null);
    return fetchRef.current().then(setData).catch((e) => {
      if (!cache.has(key)) setError(errorMessage(e));
    });
  }, [key, setData]);

  useEffect(() => {
    setDataState(cache.has(key) ? (cache.get(key) as T) : null);
    void reload();
  }, [key, reload]);

  return { data, error, reload, setData };
};
