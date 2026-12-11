import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Eye, EyeOff } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { errorMessage } from '../api/client';

export const Login = () => {
  const [displayName, setDisplayName] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isSignup, setIsSignup] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();
  const { login, signup, isAuthenticated } = useAuth();
  const { colors } = useTheme();

  useEffect(() => {
    if (isAuthenticated) navigate('/dashboard');
  }, [isAuthenticated, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (isSignup && !displayName.trim()) return setError('Please tell us what to call you');
    if (isSignup && !/^[a-z0-9_.]{3,20}$/.test(username)) return setError('Username: 3-20 letters, numbers, _ or .');
    if (!email.trim()) return setError('Email is required');
    if (!password) return setError('Password is required');
    if (isSignup && password.length < 8) return setError('Password must be at least 8 characters');
    setSubmitting(true);
    try {
      if (isSignup) await signup(displayName.trim(), email.trim(), password, username);
      else await login(email.trim(), password);
      navigate('/dashboard');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  useEffect(() => {
    setError(null);
    setPassword('');
  }, [isSignup]);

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

  const field = (
    label: string,
    value: string,
    set: (v: string) => void,
    type: string,
    placeholder: string,
    autoComplete: string,
  ) => (
    <div>
      <label className="block text-sm text-gray-400 mb-2">{label}</label>
      <input
        type={type}
        value={value}
        autoComplete={autoComplete}
        onChange={(e) => {
          set(e.target.value);
          setError(null);
        }}
        className="w-full bg-slate-800/50 border border-slate-700 rounded-lg px-4 py-3 text-white focus:outline-none transition-all"
        style={{ borderColor: 'rgba(148, 163, 184, 0.3)' }}
        onFocus={(e) => (e.currentTarget.style.borderColor = getTextColor())}
        onBlur={(e) => (e.currentTarget.style.borderColor = 'rgba(148, 163, 184, 0.3)')}
        placeholder={placeholder}
        required
      />
    </div>
  );

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-black flex items-center justify-center p-4">
      <motion.div
        initial={{ opacity: 0, scale: 0.9 }}
        animate={{ opacity: 1, scale: 1 }}
        className="bg-slate-900/60 backdrop-blur-md border rounded-2xl p-8 w-full max-w-md"
        style={{ borderColor: getBorderColor(), boxShadow: `0 0 20px ${colors.primaryGlow.replace('0.5', '0.2')}` }}
      >
        <h1 className="text-3xl font-bold mb-2 text-center" style={{ color: getTextColor() }}>
          {isSignup ? 'Sign Up' : 'Login'}
        </h1>
        <p className="text-gray-400 text-center mb-6">{isSignup ? 'Create your account' : 'Welcome back'}</p>

        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          {error && (
            <div role="alert" className="bg-red-500/10 border border-red-500/50 rounded-lg p-3 text-sm text-red-400">
              {error}
            </div>
          )}
          {isSignup && field('Your name', displayName, setDisplayName, 'text', 'What should EMORA call you?', 'name')}
          {isSignup &&
            field('Username', username, (v) => setUsername(v.toLowerCase().replace(/[^a-z0-9_.]/g, '')), 'text', 'e.g. shivam_u (others find you by this)', 'username')}
          {field('Email', email, setEmail, 'email', 'you@example.com', 'email')}

          <div>
            <label className="block text-sm text-gray-400 mb-2">Password</label>
            <div className="relative">
              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                autoComplete={isSignup ? 'new-password' : 'current-password'}
                onChange={(e) => {
                  setPassword(e.target.value);
                  setError(null);
                }}
                className="w-full bg-slate-800/50 border border-slate-700 rounded-lg px-4 py-3 pr-12 text-white focus:outline-none transition-all"
                style={{ borderColor: 'rgba(148, 163, 184, 0.3)' }}
                onFocus={(e) => (e.currentTarget.style.borderColor = getTextColor())}
                onBlur={(e) => (e.currentTarget.style.borderColor = 'rgba(148, 163, 184, 0.3)')}
                placeholder={isSignup ? 'Create a password (min 8 characters)' : 'Enter your password'}
                required
              />
              <button
                type="button"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-300 transition-colors"
              >
                {showPassword ? <EyeOff size={20} /> : <Eye size={20} />}
              </button>
            </div>
            {isSignup && <p className="text-xs text-gray-500 mt-1">At least 8 characters.</p>}
          </div>

          <motion.button
            type="submit"
            disabled={submitting}
            className="w-full py-3 rounded-lg font-semibold text-white transition-all duration-300 disabled:opacity-60"
            style={{
              background: colors.primaryText.includes('cyan')
                ? 'linear-gradient(to right, #22d3ee, #3b82f6)'
                : colors.primaryText.includes('green')
                  ? 'linear-gradient(to right, #4ade80, #10b981)'
                  : 'linear-gradient(to right, #a78bfa, #ec4899)',
              boxShadow: `0 0 20px ${colors.primaryGlow}`,
            }}
            whileHover={{ scale: 1.02, boxShadow: `0 0 30px ${colors.primaryGlowHover}` }}
            whileTap={{ scale: 0.98 }}
          >
            {submitting ? 'Please wait…' : isSignup ? 'Sign Up' : 'Login'}
          </motion.button>
        </form>

        <div className="mt-6 text-center">
          <button
            onClick={() => setIsSignup(!isSignup)}
            className="text-sm text-gray-400 hover:text-gray-300 transition-colors"
          >
            {isSignup ? 'Already have an account? Login' : "Don't have an account? Sign Up"}
          </button>
        </div>
      </motion.div>
    </div>
  );
};
