import axios, { AxiosError } from 'axios';

/** Central API client: every request to the EMORA backend goes through here. */

export const API_BASE_URL = (import.meta.env.VITE_BACKEND_URL as string | undefined) || 'http://localhost:8000';
const TOKEN_KEY = 'emora_token';

export const tokenStore = {
  get: () => {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set: (t: string) => {
    try {
      localStorage.setItem(TOKEN_KEY, t);
    } catch {
      /* storage unavailable: session lasts for this tab only */
    }
  },
  clear: () => {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* ignore */
    }
  },
};

/** Error shape returned by every backend endpoint: {error: {code, message, details}} */
export class ApiError extends Error {
  status: number;
  code: string;
  details?: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details?: Record<string, unknown>) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export const errorMessage = (err: unknown, fallback = 'Something went wrong.') =>
  err instanceof Error ? err.message : fallback;

const apiClient = axios.create({ baseURL: API_BASE_URL, timeout: 45000 });

apiClient.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

apiClient.interceptors.response.use(
  (r) => r,
  (error: AxiosError<{ error?: { code?: string; message?: string; details?: Record<string, unknown> } }>) => {
    if (error.code === 'ECONNABORTED') {
      return Promise.reject(new ApiError(0, 'timeout', 'The server took too long to respond. Please try again.'));
    }
    if (error.response) {
      const { status, data } = error.response;
      const e = data?.error;
      if (status === 401 && !error.config?.url?.includes('/api/auth/login')) {
        window.dispatchEvent(new CustomEvent('emora:unauthorized'));
      }
      return Promise.reject(
        new ApiError(status, e?.code || 'http_error', e?.message || `Server error (${status}).`, e?.details),
      );
    }
    return Promise.reject(
      new ApiError(0, 'network_error', 'Cannot reach the EMORA server. Check your connection and try again.'),
    );
  },
);

export default apiClient;
