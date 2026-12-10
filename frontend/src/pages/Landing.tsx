import { motion } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import { Info } from 'lucide-react';
import { useTheme, ThemeColor } from '../context/ThemeContext';
import { useAuth } from '../context/AuthContext';

export const Landing = () => {
  const navigate = useNavigate();
  const { theme, colors, setTheme } = useTheme();
  const { isAuthenticated } = useAuth();

  const colorTemplates: { name: string; theme: ThemeColor; color: string; glow: string }[] = [
    { name: 'Cyan', theme: 'cyan', color: 'bg-cyan-400', glow: 'rgba(0,255,255,0.8)' },
    { name: 'Green', theme: 'green', color: 'bg-green-400', glow: 'rgba(0,255,150,0.8)' },
    { name: 'Purple', theme: 'purple', color: 'bg-purple-400', glow: 'rgba(168,85,247,0.8)' },
  ];

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-black relative overflow-hidden">
      <div className="absolute inset-0 bg-[url('data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNjAiIGhlaWdodD0iNjAiIHZpZXdCb3g9IjAgMCA2MCA2MCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48ZyBmaWxsPSJub25lIiBmaWxsLXJ1bGU9ImV2ZW5vZGQiPjxwYXRoIGQ9Ik0zNiAzNGMwIDIuMjA5LTEuNzkxIDQtNCA0cy00LTEuNzkxLTQtNCAxLjc5MS00IDQtNCA0IDEuNzkxIDQgNHoiIGZpbGw9IiMwMGFhZmYiIG9wYWNpdHk9IjAuMSIvPjwvZz48L3N2Zz4=')] opacity-20"></div>
      
      <div className="container mx-auto px-4 py-16 relative z-10">
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-center mb-20"
        >
          <h1 className="text-7xl font-bold mb-8 text-white tracking-tight">
            EMOTIONAL INTELLIGENCE SYSTEM
          </h1>
          
          <motion.button
            onClick={() => navigate(isAuthenticated ? '/dashboard' : '/login')}
            className="px-12 py-6 text-white text-xl font-bold rounded-full transition-all duration-300 hover:scale-105"
            style={{
              background: theme === 'cyan' 
                ? 'linear-gradient(to right, #22d3ee, #3b82f6)'
                : theme === 'green'
                ? 'linear-gradient(to right, #4ade80, #10b981)'
                : 'linear-gradient(to right, #a78bfa, #ec4899)',
              boxShadow: `0 0 30px ${colors.primaryGlow}`,
            }}
            whileHover={{
              boxShadow: `0 0 40px ${colors.primaryGlowHover}`,
            }}
            animate={{
              boxShadow: [
                `0 0 30px ${colors.primaryGlow}`,
                `0 0 40px ${colors.primaryGlowHover}`,
                `0 0 30px ${colors.primaryGlow}`,
              ],
            }}
            transition={{ duration: 2, repeat: Infinity }}
          >
            START ANALYSIS
          </motion.button>
        </motion.div>

        <div className="grid md:grid-cols-2 gap-8 max-w-4xl mx-auto mb-16">
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 transition-all duration-300"
            style={{
              borderColor: colors.primaryBorder.includes('cyan') ? 'rgba(6, 182, 212, 0.3)' : colors.primaryBorder.includes('green') ? 'rgba(34, 197, 94, 0.3)' : 'rgba(168, 85, 247, 0.3)',
              boxShadow: `0 0 20px ${colors.primaryGlow.replace('0.5', '0.2')}`,
            }}
            whileHover={{
              boxShadow: `0 0 30px ${colors.primaryGlow.replace('0.5', '0.3')}`,
            }}
          >
            <div className="flex items-center gap-2 mb-6">
              <Info size={24} style={{ 
                color: colors.primaryText.includes('cyan') ? '#22d3ee' : colors.primaryText.includes('green') ? '#4ade80' : '#a78bfa',
                filter: `drop-shadow(0 0 8px ${colors.primaryGlow})`,
              }} />
              <h3 className="text-2xl font-bold tracking-wide" style={{ 
                color: colors.primaryText.includes('cyan') ? '#22d3ee' : colors.primaryText.includes('green') ? '#4ade80' : '#a78bfa',
                textShadow: `0 0 10px ${colors.primaryGlow}`,
              }}>ABOUT US</h3>
            </div>
            <div className="space-y-4">
              <p className="text-gray-200 text-base leading-relaxed font-light" style={{
                textShadow: '0 0 5px rgba(255, 255, 255, 0.1)',
                letterSpacing: '0.3px',
              }}>
                <span className="font-semibold text-white" style={{
                  textShadow: `0 0 8px ${colors.primaryGlow.replace('0.5', '0.3')}`,
                }}>Video & Audio Input</span>
                {' '}— Share your thoughts through video recordings and audio inputs. Our advanced AI processes and analyzes your facial expressions and speech patterns to provide real-time emotional insights and personalized mental health support.
              </p>
              <p className="text-gray-200 text-base leading-relaxed font-light" style={{
                textShadow: '0 0 5px rgba(255, 255, 255, 0.1)',
                letterSpacing: '0.3px',
              }}>
                Experience a <span className="font-semibold" style={{
                  color: colors.primaryText.includes('cyan') ? '#22d3ee' : colors.primaryText.includes('green') ? '#4ade80' : '#a78bfa',
                  textShadow: `0 0 8px ${colors.primaryGlow.replace('0.5', '0.4')}`,
                }}>revolutionary approach</span> to understanding your emotional well-being through cutting-edge technology.
              </p>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-6 transition-all duration-300"
            style={{
              borderColor: colors.primaryBorder.includes('cyan') ? 'rgba(6, 182, 212, 0.3)' : colors.primaryBorder.includes('green') ? 'rgba(34, 197, 94, 0.3)' : 'rgba(168, 85, 247, 0.3)',
              boxShadow: `0 0 20px ${colors.primaryGlow.replace('0.5', '0.2')}`,
            }}
            whileHover={{
              boxShadow: `0 0 30px ${colors.primaryGlow.replace('0.5', '0.3')}`,
            }}
          >
            <div className="flex items-center gap-2 mb-6">
              <Info size={24} style={{ 
                color: colors.primaryText.includes('cyan') ? '#22d3ee' : colors.primaryText.includes('green') ? '#4ade80' : '#a78bfa',
                filter: `drop-shadow(0 0 8px ${colors.primaryGlow})`,
              }} />
              <h3 className="text-2xl font-bold tracking-wide" style={{ 
                color: colors.primaryText.includes('cyan') ? '#22d3ee' : colors.primaryText.includes('green') ? '#4ade80' : '#a78bfa',
                textShadow: `0 0 10px ${colors.primaryGlow}`,
              }}>HOW IT WORKS</h3>
            </div>
            <div className="space-y-4">
              <p className="text-gray-200 text-base leading-relaxed font-light" style={{
                textShadow: '0 0 5px rgba(255, 255, 255, 0.1)',
                letterSpacing: '0.3px',
              }}>
                <span className="font-semibold text-white" style={{
                  textShadow: `0 0 8px ${colors.primaryGlow.replace('0.5', '0.3')}`,
                }}>Video & Audio Input</span>
                {' '}— Our advanced AI processes your video and audio inputs, intelligently analyzing facial expressions and speech patterns to deliver real-time emotional insights.
              </p>
              <p className="text-gray-200 text-base leading-relaxed font-light" style={{
                textShadow: '0 0 5px rgba(255, 255, 255, 0.1)',
                letterSpacing: '0.3px',
              }}>
                Powered by <span className="font-semibold" style={{
                  color: colors.primaryText.includes('cyan') ? '#22d3ee' : colors.primaryText.includes('green') ? '#4ade80' : '#a78bfa',
                  textShadow: `0 0 8px ${colors.primaryGlow.replace('0.5', '0.4')}`,
                }}>Gemini AI</span>, our intelligent chatbot provides personalized mental health support, offering compassionate guidance tailored to your emotional needs.
              </p>
            </div>
          </motion.div>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-center"
        >
          <p className="text-gray-400 mb-4 text-sm">Choose your color template</p>
          <div className="flex justify-center gap-6">
            {colorTemplates.map((template) => (
              <motion.button
                key={template.theme}
                onClick={() => setTheme(template.theme)}
                whileHover={{ scale: 1.2 }}
                whileTap={{ scale: 0.95 }}
                className={`w-14 h-14 rounded-full ${template.color} cursor-pointer border-2 transition-all relative ${
                  theme === template.theme 
                    ? 'border-white shadow-[0_0_20px_' + template.glow + ']' 
                    : 'border-white/20 hover:border-white/40'
                }`}
                style={{
                  boxShadow: theme === template.theme 
                    ? `0 0 20px ${template.glow}, 0 0 40px ${template.glow}` 
                    : undefined,
                }}
                title={template.name}
              >
                {theme === template.theme && (
                  <motion.div
                    className="absolute inset-0 rounded-full"
                    animate={{
                      boxShadow: [
                        `0 0 10px ${template.glow}`,
                        `0 0 30px ${template.glow}`,
                        `0 0 10px ${template.glow}`,
                      ],
                    }}
                    transition={{ duration: 2, repeat: Infinity }}
                  />
                )}
              </motion.button>
            ))}
          </div>
        </motion.div>
      </div>
    </div>
  );
};
