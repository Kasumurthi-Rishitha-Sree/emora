import { createContext, useContext, useState, ReactNode, useEffect } from 'react';

export type ThemeColor = 'cyan' | 'green' | 'purple';

interface ThemeColors {
  primary: string;
  primaryHover: string;
  primaryGlow: string;
  primaryGlowHover: string;
  primaryBorder: string;
  primaryText: string;
  gradientFrom: string;
  gradientTo: string;
}

const themes: Record<ThemeColor, ThemeColors> = {
  cyan: {
    primary: 'cyan-400',
    primaryHover: 'cyan-300',
    primaryGlow: 'transparent',
    primaryGlowHover: 'transparent',
    primaryBorder: 'cyan-500/30',
    primaryText: 'cyan-400',
    gradientFrom: 'cyan-400',
    gradientTo: 'blue-500',
  },
  green: {
    primary: 'green-400',
    primaryHover: 'green-300',
    primaryGlow: 'transparent',
    primaryGlowHover: 'transparent',
    primaryBorder: 'green-500/30',
    primaryText: 'green-400',
    gradientFrom: 'green-400',
    gradientTo: 'emerald-500',
  },
  purple: {
    primary: 'purple-400',
    primaryHover: 'purple-300',
    primaryGlow: 'transparent',
    primaryGlowHover: 'transparent',
    primaryBorder: 'purple-500/30',
    primaryText: 'purple-400',
    gradientFrom: 'purple-400',
    gradientTo: 'pink-500',
  },
};

export type ThemeMode = 'light' | 'dark' | 'system';

interface ThemeContextType {
  theme: ThemeColor;
  colors: ThemeColors;
  setTheme: (theme: ThemeColor) => void;
  /** light / dark / follow the device */
  mode: ThemeMode;
  resolved: 'light' | 'dark';
  setMode: (m: ThemeMode) => void;
}

const systemDark = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches;

const ThemeContext = createContext<ThemeContextType | undefined>(undefined);

export const ThemeProvider = ({ children }: { children: ReactNode }) => {
  const [theme, setThemeState] = useState<ThemeColor>(() => {
    const saved = localStorage.getItem('theme');
    return (saved as ThemeColor) || 'cyan';
  });

  const setTheme = (newTheme: ThemeColor) => {
    setThemeState(newTheme);
    localStorage.setItem('theme', newTheme);
  };

  // the soft theme has one adaptive accent; older saved colour choices all map to it
  const colors = themes.cyan;

  const [mode, setModeState] = useState<ThemeMode>(() => {
    try {
      const m = localStorage.getItem('emora-mode');
      return m === 'light' || m === 'dark' ? m : 'system';
    } catch {
      return 'system';
    }
  });
  const [sysDark, setSysDark] = useState<boolean>(systemDark);
  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-color-scheme: dark)');
    if (!mq) return;
    const on = (e: MediaQueryListEvent) => setSysDark(e.matches);
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, []);
  const resolved: 'light' | 'dark' = mode === 'system' ? (sysDark ? 'dark' : 'light') : mode;
  useEffect(() => {
    document.documentElement.classList.toggle('dark', resolved === 'dark');
  }, [resolved]);
  const setMode = (m: ThemeMode) => {
    setModeState(m);
    try {
      localStorage.setItem('emora-mode', m);
    } catch {
      /* storage can be unavailable */
    }
  };

  useEffect(() => {
    document.documentElement.style.setProperty('--theme-primary', `var(--${colors.primary.replace('-', '-')})`);
    document.documentElement.style.setProperty('--theme-glow', colors.primaryGlow);
    document.documentElement.style.setProperty('--theme-glow-hover', colors.primaryGlowHover);
  }, [colors]);

  return (
    <ThemeContext.Provider value={{ theme, colors, setTheme, mode, resolved, setMode }}>
      {children}
    </ThemeContext.Provider>
  );
};

export const useTheme = () => {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error('useTheme must be used within ThemeProvider');
  }
  return context;
};

