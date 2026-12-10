import { Link, useLocation } from 'react-router-dom';
import { Home, Brain, BarChart3, User, LogIn } from 'lucide-react';
import { motion } from 'framer-motion';
import { useTheme } from '../context/ThemeContext';
import { useAuth } from '../context/AuthContext';

const navItems = [
  { path: '/', label: 'Home', icon: Home },
  { path: '/session', label: 'Session', icon: Brain },
  { path: '/analytics', label: 'Analytics', icon: BarChart3 },
  { path: '/consultation', label: 'Consultation', icon: User },
];

export const Navbar = () => {
  const location = useLocation();
  const { colors } = useTheme();
  const { isAuthenticated, user, logout } = useAuth();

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
    <nav 
      className="bg-slate-900/95 backdrop-blur-md border-b sticky top-0 z-[100] transition-all duration-300"
      style={{
        borderColor: getBorderColor(),
        boxShadow: `0 0 20px ${colors.primaryGlow.replace('0.5', '0.1')}`,
        position: 'sticky',
        top: 0,
        zIndex: 100,
        isolation: 'isolate',
        willChange: 'transform',
      }}
    >
      <div className="container mx-auto px-4 relative z-10">
        <div className="flex items-center justify-between h-16 relative z-10">
          <Link to="/" className="flex items-center gap-3 font-bold" style={{ color: getTextColor(), fontSize: '26px' }}>
            <motion.div
              animate={{ rotate: 360 }}
              transition={{ duration: 4, repeat: Infinity, ease: "linear" }}
            >
              <Brain size={28} />
            </motion.div>
            <span>Mental Health</span>
          </Link>
          <div className="flex items-center gap-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path;
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  className={`px-4 py-2 rounded-lg transition-all flex items-center gap-2 ${
                    isActive
                      ? `bg-${colors.primary}/20 border`
                      : 'text-gray-400'
                  }`}
                  style={isActive ? {
                    color: colors.primaryText.includes('cyan') ? '#22d3ee' : colors.primaryText.includes('green') ? '#4ade80' : '#a78bfa',
                    borderColor: colors.primaryGlow.replace('0.5', '0.5'),
                    boxShadow: `0 0 10px ${colors.primaryGlow.replace('0.5', '0.3')}`,
                  } : {
                    color: '#9ca3af',
                  }}
                  onMouseEnter={(e) => {
                    if (!isActive) {
                      e.currentTarget.style.color = colors.primaryText.includes('cyan') ? '#22d3ee' : colors.primaryText.includes('green') ? '#4ade80' : '#a78bfa';
                      e.currentTarget.style.backgroundColor = colors.primaryGlow.replace('0.5', '0.1');
                    }
                  }}
                  onMouseLeave={(e) => {
                    if (!isActive) {
                      e.currentTarget.style.color = '#9ca3af';
                      e.currentTarget.style.backgroundColor = 'transparent';
                    }
                  }}
                >
                  <Icon size={18} />
                  <span className="hidden md:inline">{item.label}</span>
                </Link>
              );
            })}
            {isAuthenticated ? (
              <>
                <span className="text-sm text-gray-400 hidden md:inline">{user?.username}</span>
                <button
                  onClick={logout}
                  className="px-4 py-2 rounded-lg transition-all flex items-center gap-2 text-gray-400 hover:text-red-400"
                  style={{
                    color: '#9ca3af',
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.color = '#f87171';
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.color = '#9ca3af';
                  }}
                >
                  <LogIn size={18} />
                  <span className="hidden md:inline">Logout</span>
                </button>
              </>
            ) : (
              <Link
                to="/login"
                className="px-4 py-2 rounded-lg transition-all flex items-center gap-2"
                style={{
                  color: getTextColor(),
                  border: `1px solid ${getBorderColor()}`,
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.backgroundColor = colors.primaryGlow.replace('0.5', '0.1');
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.backgroundColor = 'transparent';
                }}
              >
                <LogIn size={18} />
                <span className="hidden md:inline">Login</span>
              </Link>
            )}
          </div>
        </div>
      </div>
    </nav>
  );
};
