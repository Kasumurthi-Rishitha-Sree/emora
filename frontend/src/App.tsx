import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { useEffect } from 'react';
import { StressProvider, useStressContext } from './context/StressContext';
import { ThemeProvider } from './context/ThemeContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { Navbar } from './components/Navbar';
import { Landing } from './pages/Landing';
import { Login } from './pages/Login';
import { IntegratedSession } from './pages/IntegratedSession';
import { StressAnalytics } from './pages/StressAnalytics';
import { Consultation } from './pages/Consultation';
import { EmergencyPopup } from './components/EmergencyPopup';

const ProtectedRoute = ({ children }: { children: React.ReactNode }) => {
  const { isAuthenticated } = useAuth();
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" replace />;
};

const EmergencyLayer = () => {
  const { emergencyState, acknowledgeEmergency, userLocation, requestLocation, latestStress } = useStressContext();

  useEffect(() => {
    if (emergencyState.isActive) {
      requestLocation();
    }
  }, [emergencyState.isActive, requestLocation]);

  return (
    <EmergencyPopup
      isOpen={emergencyState.isActive}
      severity={emergencyState.severity}
      stressLevel={emergencyState.stressValue ?? latestStress ?? 0}
      onClose={acknowledgeEmergency}
      onRequestLocation={requestLocation}
      userLocation={userLocation}
    />
  );
};

function AppRoutes() {
  return (
    <Router>
      <div className="min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-black">
        <Navbar />
        <EmergencyLayer />
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/" element={<Landing />} />
          <Route
            path="/session"
            element={
              <ProtectedRoute>
                <IntegratedSession />
              </ProtectedRoute>
            }
          />
          <Route
            path="/analytics"
            element={
              <ProtectedRoute>
                <StressAnalytics />
              </ProtectedRoute>
            }
          />
          <Route
            path="/consultation"
            element={
              <ProtectedRoute>
                <Consultation />
              </ProtectedRoute>
            }
          />
        </Routes>
      </div>
    </Router>
  );
}

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <StressProvider>
          <AppRoutes />
        </StressProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
