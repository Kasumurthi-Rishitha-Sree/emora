import { Link, useLocation } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { Home, Brain, BarChart3, LogIn, LayoutDashboard, BookOpen, Leaf, LifeBuoy, Settings, ShieldAlert, Droplet, Users, MessageCircle } from 'lucide-react';
import { socialApi } from '../api/community';
import { motion } from 'framer-motion';
import { useTheme } from '../context/ThemeContext';
import { useAuth } from '../context/AuthContext';

const publicItems = [{ path: '/', label: 'Home', icon: Home }];
const privateItems = [
  { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { path: '/journal', label: 'Journal', icon: BookOpen },
  { path: '/session', label: 'Session', icon: Brain },
  { path: '/insights', label: 'Insights', icon: BarChart3 },
  { path: '/wellness', label: 'Wellness', icon: Leaf },
  { path: '/habits', label: 'Habits', icon: Droplet },
  { path: '/community', label: 'Community', icon: Users },
  { path: '/messages', label: 'Messages', icon: MessageCircle },
  { path: '/consultation', label: 'Support', icon: LifeBuoy },
];
const iconOnly = new Set(['/', '/settings']);

export const Navbar = () => {
  const location = useLocation();
  const { colors } = useTheme();
  const { isAuthenticated, user, logout } = useAuth();
  const [requests, setRequests] = useState(0);
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    if (!isAuthenticated) return;
    const refresh = () =>
      socialApi.me().then((m) => {
        setRequests(m.counts.requests + m.counts.close_requests);
        setUnread(m.counts.unread_messages);
      }).catch(() => undefined);
    refresh();
    const t = setInterval(refresh, 30000);
    window.addEventListener('emora:social-changed', refresh);
    return () => {
      clearInterval(t);
      window.removeEventListener('emora:social-changed', refresh);
    };
  }, [isAuthenticated, location.pathname]);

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
            <span>EMORA</span>
          </Link>
          <div className="flex items-center gap-1 overflow-x-auto">
            {(isAuthenticated ? [...publicItems, ...privateItems, { path: '/settings', label: 'Settings', icon: Settings }] : publicItems).map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path;
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  title={item.label}
                  className={`px-3 py-2 rounded-lg transition-all flex items-center gap-2 shrink-0 ${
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
                  <span className="relative">
                    <Icon size={18} />
                    {item.path === '/community' && requests > 0 && (
                      <span className="absolute -top-2 -right-2 min-w-[16px] h-4 px-1 rounded-full bg-pink-500 text-white text-[10px] leading-4 text-center" aria-label={`${requests} follow requests`}>
                        {requests}
                      </span>
                    )}
                    {item.path === '/messages' && unread > 0 && (
                      <span className="absolute -top-2 -right-2 min-w-[16px] h-4 px-1 rounded-full bg-red-500 text-white text-[10px] leading-4 text-center" aria-label={`${unread} unread messages`}>
                        {unread}
                      </span>
                    )}
                  </span>
                  <span className={isAuthenticated && iconOnly.has(item.path) ? 'sr-only' : 'hidden 2xl:inline'}>{item.label}</span>
                </Link>
              );
            })}
            {isAuthenticated && (
              <Link
                to="/sos"
                title="SOS: alert your trusted contacts"
                className="px-3 py-2 rounded-lg flex items-center gap-2 shrink-0 font-bold border border-red-500/60 text-red-300 bg-red-500/10 hover:bg-red-500/20 transition-colors"
              >
                <ShieldAlert size={18} />
                <span>SOS</span>
              </Link>
            )}
            {isAuthenticated ? (
              <>
                <span className="text-sm text-gray-400 hidden 2xl:inline">{user?.display_name}</span>
                <button
                  title="Logout"
                  onClick={() => void logout()}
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
                  <span className="sr-only">Logout</span>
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
