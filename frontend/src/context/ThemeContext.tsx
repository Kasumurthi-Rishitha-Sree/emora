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
    primaryGlow: 'rgba(0,255,255,0.5)',
    primaryGlowHover: 'rgba(0,255,255,0.7)',
    primaryBorder: 'cyan-500/30',
    primaryText: 'cyan-400',
    gradientFrom: 'cyan-400',
    gradientTo: 'blue-500',
  },
  green: {
    primary: 'green-400',
    primaryHover: 'green-300',
    primaryGlow: 'rgba(0,255,150,0.5)',
    primaryGlowHover: 'rgba(0,255,150,0.7)',
    primaryBorder: 'green-500/30',
    primaryText: 'green-400',
    gradientFrom: 'green-400',
    gradientTo: 'emerald-500',
  },
  purple: {
    primary: 'purple-400',
    primaryHover: 'purple-300',
    primaryGlow: 'rgba(168,85,247,0.5)',
    primaryGlowHover: 'rgba(168,85,247,0.7)',
    primaryBorder: 'purple-500/30',
    primaryText: 'purple-400',
    gradientFrom: 'purple-400',
    gradientTo: 'pink-500',
  },
};

interface ThemeContextType {
  theme: ThemeColor;
  colors: ThemeColors;
  setTheme: (theme: ThemeColor) => void;
}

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

  const colors = themes[theme];

  useEffect(() => {
    document.documentElement.style.setProperty('--theme-primary', `var(--${colors.primary.replace('-', '-')})`);
    document.documentElement.style.setProperty('--theme-glow', colors.primaryGlow);
    document.documentElement.style.setProperty('--theme-glow-hover', colors.primaryGlowHover);
  }, [colors]);

  return (
    <ThemeContext.Provider value={{ theme, colors, setTheme }}>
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

