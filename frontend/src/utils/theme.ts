import type { useTheme } from '../context/ThemeContext';

type Colors = ReturnType<typeof useTheme>['colors'];

/** Helpers that reproduce the existing inline theme styling used across the original pages. */
/* eslint-disable @typescript-eslint/no-unused-vars */
// The soft theme uses one accent that adapts to light and dark mode (CSS variables from theme-palette.css).
export const accentHex = (_c?: Colors) => 'rgb(var(--c-a-400))';

export const borderRgba = (_c?: Colors, _alpha = 0.3) => 'var(--glass-border)';

export const glow = (_c?: Colors, _alpha?: string) => 'transparent';

export const gradient = (_c?: Colors) => 'linear-gradient(to right, rgb(var(--c-a-500)), rgb(var(--c-pink-400)))';

/* eslint-enable @typescript-eslint/no-unused-vars */

export const EMOTION_COLORS: Record<string, string> = {
  happy: '#34c38f',
  joyful: '#34c38f',
  content: '#3fb68b',
  calm: '#6c8cf5',
  relieved: '#4fb8b0',
  grateful: '#8cbf4a',
  hopeful: '#5fbf7f',
  proud: '#e0a83a',
  excited: '#ef9a3c',
  loved: '#e57aa8',
  sad: '#5b8def',
  lonely: '#6f9be8',
  disappointed: '#8189e6',
  grieving: '#7067d6',
  hurt: '#9b83e0',
  anxious: '#e8a23a',
  worried: '#ee9455',
  afraid: '#e9824a',
  fear: '#e9824a',
  overwhelmed: '#e0605a',
  stressed: '#e46a7d',
  nervous: '#e9a066',
  angry: '#e0567f',
  frustrated: '#d65c6c',
  irritated: '#e57f8c',
  resentful: '#b84a62',
  ashamed: '#a67fd9',
  guilty: '#b496dd',
  embarrassed: '#cf8fd6',
  confused: '#8e95a8',
  numb: '#7a8195',
  tired: '#998f8a',
  bored: '#8f94a0',
  neutral: '#8a8a99',
  disgust: '#88a83f',
  surprise: '#c77ad6',
};

export const emotionColor = (e: string) => EMOTION_COLORS[e] || '#94a3b8';

export const VALENCE_COLORS = { pleasant: '#34c38f', unpleasant: '#e0567f', other: '#8a8a99' };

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
