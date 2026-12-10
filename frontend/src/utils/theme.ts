import type { useTheme } from '../context/ThemeContext';

type Colors = ReturnType<typeof useTheme>['colors'];

/** Helpers that reproduce the existing inline theme styling used across the original pages. */
export const accentHex = (c: Colors) =>
  c.primaryText.includes('cyan') ? '#22d3ee' : c.primaryText.includes('green') ? '#4ade80' : '#a78bfa';

export const borderRgba = (c: Colors, alpha = 0.3) =>
  c.primaryBorder.includes('cyan')
    ? `rgba(6, 182, 212, ${alpha})`
    : c.primaryBorder.includes('green')
      ? `rgba(34, 197, 94, ${alpha})`
      : `rgba(168, 85, 247, ${alpha})`;

export const glow = (c: Colors, alpha: string) => c.primaryGlow.replace('0.5', alpha);

export const gradient = (c: Colors) =>
  c.primaryText.includes('cyan')
    ? 'linear-gradient(to right, #22d3ee, #3b82f6)'
    : c.primaryText.includes('green')
      ? 'linear-gradient(to right, #4ade80, #10b981)'
      : 'linear-gradient(to right, #a78bfa, #ec4899)';

export const EMOTION_COLORS: Record<string, string> = {
  happy: '#00ff88',
  joyful: '#00ff88',
  content: '#34d399',
  calm: '#22d3ee',
  relieved: '#5eead4',
  grateful: '#a3e635',
  hopeful: '#86efac',
  proud: '#facc15',
  excited: '#fbbf24',
  loved: '#f472b6',
  sad: '#0088ff',
  lonely: '#60a5fa',
  disappointed: '#818cf8',
  grieving: '#6366f1',
  hurt: '#a78bfa',
  anxious: '#f59e0b',
  worried: '#fb923c',
  afraid: '#f97316',
  fear: '#f97316',
  overwhelmed: '#ef4444',
  stressed: '#f43f5e',
  nervous: '#fdba74',
  angry: '#ff0088',
  frustrated: '#e11d48',
  irritated: '#fb7185',
  resentful: '#be123c',
  ashamed: '#c084fc',
  guilty: '#d8b4fe',
  embarrassed: '#f0abfc',
  confused: '#94a3b8',
  numb: '#64748b',
  tired: '#a8a29e',
  bored: '#9ca3af',
  neutral: '#888888',
  disgust: '#84cc16',
  surprise: '#e879f9',
};

export const emotionColor = (e: string) => EMOTION_COLORS[e] || '#94a3b8';

export const VALENCE_COLORS = { pleasant: '#00ff88', unpleasant: '#ff0088', other: '#888888' };

export const fmtDate = (iso: string | null | undefined, opts: Intl.DateTimeFormatOptions = { dateStyle: 'medium', timeStyle: 'short' }) => {
  if (!iso) return '-';
  try {
    return new Intl.DateTimeFormat(undefined, opts).format(new Date(iso));
  } catch {
    return iso;
  }
};

export const newIdempotencyKey = () =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
