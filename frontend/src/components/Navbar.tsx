import { Link, NavLink, useLocation } from 'react-router-dom';
import { useEffect, useState } from 'react';
import {
  BarChart3, BookOpen, Brain, ClipboardList, Droplet, Ear, HeartHandshake, Home, MapPin, UsersRound, LayoutDashboard, Leaf, LifeBuoy, LogIn, LogOut, Menu, MessageCircle,
  Monitor, Moon, Settings, ShieldAlert, Sun, Users, X, type LucideIcon,
} from 'lucide-react';
import { socialApi } from '../api/community';
import { useTheme, type ThemeMode } from '../context/ThemeContext';
import { useAuth } from '../context/AuthContext';
import { LanguageSwitch, useLang } from '../context/LanguageContext';
import { prefetchRoute } from '../routes';

type Item = { path: string; label: string; icon: LucideIcon };

const GROUPS: { title: string; items: Item[] }[] = [
  {
    title: 'nav.groupMe',
    items: [
      { path: '/dashboard', label: 'nav.dashboard', icon: LayoutDashboard },
      { path: '/journal', label: 'nav.journal', icon: BookOpen },
      { path: '/session', label: 'nav.session', icon: Brain },
    ],
  },
  {
    title: 'nav.groupWellbeing',
    items: [
      { path: '/habits', label: 'nav.habits', icon: Droplet },
      { path: '/wellness', label: 'nav.wellness', icon: Leaf },
      { path: '/insights', label: 'nav.insights', icon: BarChart3 },
      { path: '/checkups', label: 'nav.checkups', icon: ClipboardList },
    ],
  },
  {
    title: 'nav.groupPeople',
    items: [
      { path: '/reach-out', label: 'nav.reachOut', icon: HeartHandshake },
      { path: '/circles', label: 'nav.circles', icon: UsersRound },
      { path: '/listeners', label: 'nav.listeners', icon: Ear },
      { path: '/meetups', label: 'nav.meetups', icon: MapPin },
      { path: '/community', label: 'nav.community', icon: Users },
      { path: '/messages', label: 'nav.messages', icon: MessageCircle },
      { path: '/consultation', label: 'nav.support', icon: LifeBuoy },
    ],
  },
];

const MODES: { mode: ThemeMode; label: string; icon: LucideIcon }[] = [
  { mode: 'light', label: 'Light', icon: Sun },
  { mode: 'system', label: 'Auto', icon: Monitor },
  { mode: 'dark', label: 'Dark', icon: Moon },
];

const Logo = () => (
  <span className="flex items-center gap-2.5">
    <span className="h-9 w-9 rounded-xl bg-cyan-500 text-onaccent flex items-center justify-center shadow-soft">
      <Brain size={19} />
    </span>
    <span className="text-lg font-bold tracking-tight text-gray-100">EMORA</span>
  </span>
);

export const ThemeSwitch = () => {
  const { mode, setMode } = useTheme();
  return (
    <div role="radiogroup" aria-label="Theme" className="grid grid-cols-3 gap-1 rounded-xl bg-slate-800/70 p-1">
      {MODES.map(({ mode: m, label, icon: Icon }) => (
        <button
          key={m}
          role="radio"
          aria-checked={mode === m}
          onClick={() => setMode(m)}
          title={m === 'system' ? 'Follow your device' : `${label} theme`}
          className={`flex items-center justify-center gap-1 rounded-lg py-1.5 text-xs font-medium transition-colors ${
            mode === m ? 'bg-slate-900 text-gray-100 shadow-soft' : 'text-gray-400 hover:text-gray-200'
          }`}
        >
          <Icon size={13} /> {label}
        </button>
      ))}
    </div>
  );
};

const Badge = ({ n, label, tone }: { n: number; label: string; tone: 'pink' | 'red' }) =>
  n > 0 ? (
    <span
      aria-label={label}
      className={`ml-auto min-w-[20px] h-5 px-1.5 rounded-full text-[11px] leading-5 text-center font-semibold text-onaccent ${tone === 'pink' ? 'bg-pink-500' : 'bg-red-500'}`}
    >
      {n}
    </span>
  ) : null;

export const Navbar = () => {
  const location = useLocation();
  const { isAuthenticated, user, logout } = useAuth();
  const { t } = useLang();
  const [requests, setRequests] = useState(0);
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);

  useEffect(() => setOpen(false), [location.pathname]);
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

  if (!isAuthenticated) {
    return (
      <header className="sticky top-0 z-[100] glass-strong border-x-0 border-t-0">
        <div className="mx-auto max-w-7xl px-4 h-16 flex items-center justify-between">
          <Link to="/" aria-label="EMORA home"><Logo /></Link>
          <div className="flex items-center gap-2">
            <Link to="/" className="hidden sm:flex items-center gap-2 px-3 py-2 rounded-xl text-sm text-gray-400 hover:text-gray-100" title="Home">
              <Home size={16} /> <span className="sr-only">Home</span>
            </Link>
            <div className="hidden sm:block w-48"><LanguageSwitch /></div>
            <div className="hidden sm:block w-48"><ThemeSwitch /></div>
            <Link to="/login" className="flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold bg-cyan-500 text-onaccent hover:bg-cyan-600 shadow-soft">
              <LogIn size={16} /> <span className="hidden md:inline">Login</span>
            </Link>
          </div>
        </div>
      </header>
    );
  }

  const linkCls = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-3 px-3 py-2 rounded-xl text-sm font-medium transition-colors ${
      isActive ? 'bg-cyan-500/15 text-cyan-300' : 'text-gray-400 hover:bg-slate-800/70 hover:text-gray-100'
    }`;

  const sidebar = (
    <nav aria-label="Main" className="h-full flex flex-col gap-1 p-4 overflow-y-auto">
      <div className="flex items-center justify-between mb-5 px-1">
        <Link to="/dashboard" aria-label="EMORA dashboard"><Logo /></Link>
        <button className="lg:hidden p-2 rounded-lg text-gray-400 hover:text-gray-100" onClick={() => setOpen(false)} aria-label="Close menu">
          <X size={18} />
        </button>
      </div>
      {GROUPS.map((g) => (
        <div key={g.title} className="mb-3">
          <div className="px-3 mb-1 text-[11px] font-semibold uppercase tracking-wider text-gray-500">{t(g.title)}</div>
          {g.items.map(({ path, label, icon: Icon }) => (
            <NavLink key={path} to={path} title={t(label)} className={linkCls} onMouseEnter={() => prefetchRoute(path)} onFocus={() => prefetchRoute(path)}>
              <Icon size={18} />
              <span>{t(label)}</span>
              {path === '/community' && <Badge n={requests} label={`${requests} follow requests`} tone="pink" />}
              {path === '/messages' && <Badge n={unread} label={`${unread} unread messages`} tone="red" />}
            </NavLink>
          ))}
        </div>
      ))}
      <div className="flex-1" />
      <NavLink to="/settings" title="Settings" className={linkCls}>
        <Settings size={18} /> <span>{t('nav.settings')}</span>
      </NavLink>
      <div className="mt-2"><LanguageSwitch /></div>
      <div className="my-2"><ThemeSwitch /></div>
      <div className="flex items-center gap-3 px-2 py-2">
        <span className="h-8 w-8 rounded-full bg-cyan-500 text-onaccent text-sm font-semibold flex items-center justify-center">
          {(user?.display_name?.trim()[0] || '?').toUpperCase()}
        </span>
        <span className="flex-1 min-w-0 truncate text-sm text-gray-200">{user?.display_name}</span>
        <button title="Logout" onClick={() => void logout()} className="p-2 rounded-lg text-gray-400 hover:text-red-400 hover:bg-red-500/10">
          <LogOut size={17} />
          <span className="sr-only">Logout</span>
        </button>
      </div>
      <Link
        to="/sos"
        title="SOS: alert your trusted contacts"
        className="mt-1 flex items-center justify-center gap-2 rounded-xl py-2.5 font-bold bg-red-500 text-onaccent hover:bg-red-600 shadow-soft"
      >
        <ShieldAlert size={18} /> SOS
      </Link>
    </nav>
  );

  return (
    <>
      <aside className="hidden lg:block fixed inset-y-0 left-0 w-64 z-[100] glass-strong border-y-0 border-l-0">{sidebar}</aside>
      <header className="lg:hidden sticky top-0 z-[100] glass-strong border-x-0 border-t-0 h-14 px-4 flex items-center justify-between">
        <button onClick={() => setOpen(true)} aria-label="Open menu" className="p-2 -ml-2 rounded-lg text-gray-300">
          <Menu size={20} />
        </button>
        <Link to="/dashboard" aria-label="EMORA dashboard"><Logo /></Link>
        <Link to="/sos" title="SOS: alert your trusted contacts" className="px-3 py-1.5 rounded-lg text-sm font-bold bg-red-500 text-onaccent">SOS</Link>
      </header>
      {open && (
        <div className="lg:hidden fixed inset-0 z-[110]">
          <button aria-label="Close menu" className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 glass-strong">{sidebar}</aside>
        </div>
      )}
    </>
  );
};
