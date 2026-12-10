import { motion, AnimatePresence } from 'framer-motion';
import { X, AlertTriangle } from 'lucide-react';
import { useTheme } from '../context/ThemeContext';

interface StressWarningModalProps {
  isOpen: boolean;
  onClose: () => void;
  stressLevel: number;
  onViewResources: () => void;
}

export const StressWarningModal = ({ isOpen, onClose, stressLevel, onViewResources }: StressWarningModalProps) => {
  const { colors } = useTheme();

  const getBorderColor = () => {
    if (colors.primaryBorder.includes('cyan')) return 'rgba(6, 182, 212, 0.3)';
    if (colors.primaryBorder.includes('green')) return 'rgba(34, 197, 94, 0.3)';
    return 'rgba(168, 85, 247, 0.3)';
  };

  const getTextColor = () => {
    if (colors.primaryText.includes('cyan')) return '#22d3ee';
    if (colors.primaryText.includes('green')) return '#4ade80';
    return '#a78bfa';
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/60 backdrop-blur-sm z-[200]"
            onClick={onClose}
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.9, y: 20 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.9, y: 20 }}
            className="fixed inset-0 z-[200] flex items-center justify-center p-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div
              className="bg-slate-900/95 backdrop-blur-md border rounded-2xl p-8 w-full max-w-md relative"
              style={{
                borderColor: 'rgba(239, 68, 68, 0.5)',
                boxShadow: '0 0 30px rgba(239, 68, 68, 0.5)',
              }}
            >
              <button
                onClick={onClose}
                className="absolute top-4 right-4 text-gray-400 hover:text-white transition-colors"
              >
                <X size={24} />
              </button>

              <div className="flex items-center gap-4 mb-6">
                <div className="p-3 rounded-full bg-red-500/20">
                  <AlertTriangle size={32} className="text-red-400" />
                </div>
                <div>
                  <h2 className="text-2xl font-bold text-red-400">High Stress Detected</h2>
                  <p className="text-gray-400 text-sm">Your stress level: {stressLevel.toFixed(1)}%</p>
                </div>
              </div>

              <div className="space-y-4 mb-6">
                <p className="text-gray-300 leading-relaxed">
                  Your average stress level during this session was <span className="font-bold text-red-400">{stressLevel.toFixed(1)}%</span>, which is significantly elevated.
                </p>
                <p className="text-gray-300 leading-relaxed">
                  We strongly recommend that you consider speaking with a <span className="font-semibold text-cyan-400">psychologist</span> or <span className="font-semibold text-cyan-400">psychiatrist</span> for professional support and guidance.
                </p>
                <div className="bg-cyan-500/10 border border-cyan-500/30 rounded-lg p-4">
                  <p className="text-sm text-cyan-300 font-semibold mb-2">Professional Help Can:</p>
                  <ul className="text-sm text-gray-300 space-y-1 list-disc list-inside">
                    <li>Provide personalized coping strategies</li>
                    <li>Help identify underlying causes</li>
                    <li>Offer evidence-based treatments</li>
                    <li>Support your mental wellness journey</li>
                  </ul>
                </div>
              </div>

              <div className="flex gap-3">
                <motion.button
                  onClick={onClose}
                  className="flex-1 py-3 rounded-lg font-semibold text-white transition-all"
                  style={{
                    background: 'linear-gradient(to right, #ef4444, #dc2626)',
                    boxShadow: '0 0 20px rgba(239, 68, 68, 0.5)',
                  }}
                  whileHover={{ scale: 1.02 }}
                  whileTap={{ scale: 0.98 }}
                >
                  I Understand
                </motion.button>
                <motion.button
                  onClick={onViewResources}
                  className="flex-1 py-3 rounded-lg font-semibold text-white transition-all border"
                  style={{
                    borderColor: getBorderColor(),
                    color: getTextColor(),
                  }}
                  whileHover={{ scale: 1.02 }}
                  whileTap={{ scale: 0.98 }}
                >
                  View Resources
                </motion.button>
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
};

