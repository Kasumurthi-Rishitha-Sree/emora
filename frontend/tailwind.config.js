import themeColors from './theme-colors.cjs';

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      // Every page's colour classes resolve to CSS variables, so one palette swap restyles the whole app
      // for light and dark mode (see src/theme-palette.css).
      colors: { ...themeColors, onaccent: '#ffffff' },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', '"Noto Sans Telugu"', '"Kohinoor Telugu"', '"Telugu Sangam MN"', '"Noto Sans Devanagari"', '"Kohinoor Devanagari"', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        neon: 'var(--shadow-soft)',
        'neon-sm': 'var(--shadow-soft)',
        glow: 'var(--shadow-soft)',
        soft: 'var(--shadow-soft)',
        lift: 'var(--shadow-lift)',
      },
      backdropBlur: { xs: '2px' },
      keyframes: {
        floaty: { '0%,100%': { transform: 'translate(0,0) scale(1)' }, '50%': { transform: 'translate(30px,-20px) scale(1.06)' } },
      },
      animation: { floaty: 'floaty 18s ease-in-out infinite' },
    },
  },
  plugins: [],
};
