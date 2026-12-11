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

// One quiet palette: pleasant feelings in the accent violet, difficult ones in a soft grey-violet,
// neutral ones in a pale grey. Colour supports the label; it never replaces it.
const PLEASANT = new Set(["happy", "joyful", "content", "calm", "relieved", "grateful", "hopeful", "proud", "excited", "loved", "surprise"]);
const NEUTRAL = new Set(["neutral", "confused", "numb", "tired", "bored"]);
export const EMOTION_COLORS: Record<string, string> = {};

export const emotionColor = (e: string) => (PLEASANT.has(e) ? '#6f66e0' : NEUTRAL.has(e) ? '#b9b6c9' : '#8e8aa6');

export const VALENCE_COLORS = { pleasant: '#6f66e0', unpleasant: '#a9a5c4', other: '#d3d1df' };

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
