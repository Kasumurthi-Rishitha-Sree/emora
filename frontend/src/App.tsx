import { lazy, Suspense } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { ThemeProvider } from './context/ThemeContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { LocationProvider } from './context/LocationContext';
import { LanguageProvider } from './context/LanguageContext';
import { LiveProvider } from './context/LiveContext';
import { Navbar } from './components/Navbar';
import { NudgePopup } from './components/NudgePopup';
import { LoadingSpinner } from './components/LoadingSpinner';
import { PageSkeleton } from './components/Skeleton';
import { Landing } from './pages/Landing';
import { Login } from './pages/Login';

const Dashboard = lazy(() => import('./pages/Dashboard').then((m) => ({ default: m.Dashboard })));
const Journal = lazy(() => import('./pages/Journal').then((m) => ({ default: m.Journal })));
const IntegratedSession = lazy(() => import('./pages/IntegratedSession').then((m) => ({ default: m.IntegratedSession })));
const Insights = lazy(() => import('./pages/Insights').then((m) => ({ default: m.Insights })));
const Wellness = lazy(() => import('./pages/Wellness').then((m) => ({ default: m.Wellness })));
const Consultation = lazy(() => import('./pages/Consultation').then((m) => ({ default: m.Consultation })));
const Contacts = lazy(() => import('./pages/Contacts').then((m) => ({ default: m.Contacts })));
const Sos = lazy(() => import('./pages/Sos').then((m) => ({ default: m.Sos })));
const Settings = lazy(() => import('./pages/Settings').then((m) => ({ default: m.Settings })));
const Habits = lazy(() => import('./pages/Habits').then((m) => ({ default: m.Habits })));
const Community = lazy(() => import('./pages/Community').then((m) => ({ default: m.Community })));
const Messages = lazy(() => import('./pages/Messages').then((m) => ({ default: m.Messages })));
const ReachOut = lazy(() => import('./pages/ReachOut').then((m) => ({ default: m.ReachOut })));
const Circles = lazy(() => import('./pages/Circles').then((m) => ({ default: m.Circles })));
const Listeners = lazy(() => import('./pages/Listeners').then((m) => ({ default: m.Listeners })));
const Meetups = lazy(() => import('./pages/Meetups').then((m) => ({ default: m.Meetups })));
const Checkups = lazy(() => import('./pages/Checkups').then((m) => ({ default: m.Checkups })));
const UserProfile = lazy(() => import('./pages/UserProfile').then((m) => ({ default: m.UserProfile })));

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
        {isAuthenticated && <NudgePopup />}
        <Suspense fallback={<div className="max-w-7xl mx-auto px-4 py-10"><PageSkeleton /></div>}>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<Login />} />
          <Route path="/dashboard" element={P(<Dashboard />)} />
          <Route path="/journal" element={P(<Journal />)} />
          <Route path="/journal/:entryId" element={P(<Journal />)} />
          <Route path="/session" element={P(<IntegratedSession />)} />
          <Route path="/insights" element={P(<Insights />)} />
          <Route path="/analytics" element={<Navigate to="/insights" replace />} />
          <Route path="/wellness" element={P(<Wellness />)} />
          <Route path="/consultation" element={P(<Consultation />)} />
          <Route path="/reach-out" element={P(<ReachOut />)} />
          <Route path="/circles" element={P(<Circles />)} />
          <Route path="/listeners" element={P(<Listeners />)} />
          <Route path="/meetups" element={P(<Meetups />)} />
          <Route path="/checkups" element={P(<Checkups />)} />
          <Route path="/contacts" element={P(<Contacts />)} />
          <Route path="/sos" element={P(<Sos />)} />
          <Route path="/settings" element={P(<Settings />)} />
          <Route path="/habits" element={P(<Habits />)} />
          <Route path="/community" element={P(<Community />)} />
          <Route path="/u/:username" element={P(<UserProfile />)} />
          <Route path="/messages" element={P(<Messages />)} />
          <Route path="/messages/:username" element={P(<Messages />)} />
          <Route path="*" element={<Navigate to="/" replace />} />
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
          <LiveProvider>
            <LocationProvider>
              <AppRoutes />
            </LocationProvider>
          </LiveProvider>
        </LanguageProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
