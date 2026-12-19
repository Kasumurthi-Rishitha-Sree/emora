import { lazy, Suspense } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { ThemeProvider } from './context/ThemeContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { LocationProvider } from './context/LocationContext';
import { LanguageProvider } from './context/LanguageContext';
import { Navbar } from './components/Navbar';
import { LoadingSpinner } from './components/LoadingSpinner';
import { Login } from './pages/Login';

const Dashboard = lazy(() => import('./pages/Dashboard').then((m) => ({ default: m.Dashboard })));
const IntegratedSession = lazy(() => import('./pages/IntegratedSession').then((m) => ({ default: m.IntegratedSession })));
const ReachOut = lazy(() => import('./pages/ReachOut').then((m) => ({ default: m.ReachOut })));
const Contacts = lazy(() => import('./pages/Contacts').then((m) => ({ default: m.Contacts })));
const Sos = lazy(() => import('./pages/Sos').then((m) => ({ default: m.Sos })));

const ProtectedRoute = ({ children }: { children: React.ReactNode }) => {
  const { isAuthenticated, initializing } = useAuth();
  if (initializing) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <LoadingSpinner />
      </div>
    );
  }
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" replace />;
};

const P = (el: React.ReactNode) => <ProtectedRoute>{el}</ProtectedRoute>;

function AppRoutes() {
  const { isAuthenticated } = useAuth();
  return (
    <Router>
      <div className="min-h-screen">
        <Navbar />
        <div className={isAuthenticated ? 'lg:pl-64' : ''}>
        <Suspense fallback={<div className="py-24"><LoadingSpinner /></div>}>
        <Routes>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/login" element={<Login />} />
          <Route path="/dashboard" element={P(<Dashboard />)} />
          <Route path="/session" element={P(<IntegratedSession />)} />
          <Route path="/reach-out" element={P(<ReachOut />)} />
          <Route path="/contacts" element={P(<Contacts />)} />
          <Route path="/sos" element={P(<Sos />)} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
        </Suspense>
        </div>
      </div>
    </Router>
  );
}

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <LanguageProvider>
          <LocationProvider>
            <AppRoutes />
          </LocationProvider>
        </LanguageProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
