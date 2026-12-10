import { motion } from 'framer-motion';
import { ReactNode } from 'react';
import { useTheme } from '../context/ThemeContext';

interface NeonButtonProps {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  active?: boolean;
  className?: string;
  type?: 'button' | 'submit' | 'reset';
}

export const NeonButton = ({ children, onClick, disabled, active, className = '', type = 'button' }: NeonButtonProps) => {
  const { colors } = useTheme();
  
  const getColorClass = (color: string) => {
    const colorMap: Record<string, string> = {
      'cyan-400': 'text-cyan-400 border-cyan-400',
      'green-400': 'text-green-400 border-green-400',
      'purple-400': 'text-purple-400 border-purple-400',
    };
    return colorMap[color] || 'text-cyan-400 border-cyan-400';
  };

  return (
    <motion.button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`px-6 py-3 bg-transparent border-2 ${getColorClass(colors.primary)} rounded-lg font-semibold transition-all duration-300 hover:bg-opacity-10 hover:scale-105 active:scale-95 disabled:opacity-50 disabled:cursor-not-allowed ${className}`}
      style={{
        borderColor: active ? `var(--${colors.primary.replace('-', '-')})` : undefined,
        boxShadow: active ? `0 0 20px ${colors.primaryGlow}` : undefined,
      }}
      whileHover={!disabled ? { 
        scale: 1.05,
        boxShadow: `0 0 20px ${colors.primaryGlowHover}`,
      } : {}}
      whileTap={!disabled ? { scale: 0.95 } : {}}
      animate={active ? { 
        boxShadow: [
          `0 0 10px ${colors.primaryGlow}`,
          `0 0 20px ${colors.primaryGlow}`,
          `0 0 10px ${colors.primaryGlow}`,
        ] 
      } : {}}
      // only the glow pulses forever; hover/tap scaling settles (an endlessly repeating scale made the button jitter)
      transition={{ boxShadow: { duration: 2, repeat: Infinity }, scale: { duration: 0.2 } }}
    >
      {children}
    </motion.button>
  );
};
