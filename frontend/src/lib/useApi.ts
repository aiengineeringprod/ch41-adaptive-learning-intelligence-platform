import { useCallback, useEffect, useState } from 'react';
import { apiCall } from './api';
import { useAuth } from './auth';

/** Loads an authenticated resource; `reload` re-runs it after a mutation. */
export function useApi<T>(path: string | null, deps: unknown[] = []) {
  const { session } = useAuth();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const run = useCallback(async () => {
    if (!path || !session) return;
    setLoading(true);
    try {
      setData(await apiCall<T>(path, { token: session.token }));
      setError(null);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, session?.token, ...deps]);
  useEffect(() => {
    void run();
  }, [run]);
  return { data, error, loading, reload: run, setError, token: session?.token ?? '' };
}
