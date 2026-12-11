import { motion } from 'framer-motion';
import { ReactNode } from 'react';

interface NeonButtonProps {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  active?: boolean;
  className?: string;
  type?: 'button' | 'submit' | 'reset';
}

/** Primary soft button (kept under its old name so existing pages need no changes). */
export const NeonButton = ({ children, onClick, disabled, active, className = '', type = 'button' }: NeonButtonProps) => (
  <motion.button
    type={type}
    onClick={onClick}
    disabled={disabled}
    className={`px-6 py-3 rounded-xl font-semibold transition-colors duration-200 shadow-soft disabled:opacity-50 disabled:cursor-not-allowed ${
      active ? 'bg-cyan-600 text-onaccent ring-4 ring-cyan-400/20' : 'bg-cyan-500 text-onaccent hover:bg-cyan-600'
    } ${className}`}
    whileHover={!disabled ? { y: -2 } : {}}
    whileTap={!disabled ? { scale: 0.97 } : {}}
  >
    {children}
  </motion.button>
);
