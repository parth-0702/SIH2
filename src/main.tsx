import { LogoLoader } from './components/LogoLoader';
import './logo-loader.css';
import React, { lazy, Suspense } from 'react';
import ReactDOM from 'react-dom/client';
import { createBrowserRouter, RouterProvider, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth-context';
import App from './App';
import Login from './pages/Login';
import './styles.css';
import './dash.css';
import './clinical-workspace.css';
import './workspace-polish.css';
import './brand.css';
import './scan-report.css';
import './admin.css';

const HealthWorker = lazy(() => import('./pages/HealthWorker'));
const RetinaViewer = lazy(() => import('./pages/RetinaViewer'));
const Doctor = lazy(() => import('./pages/Doctor'));
const Admin = lazy(() => import('./pages/Admin'));
const ScanReport = lazy(() => import('./pages/ScanReport'));
const PatientStart = lazy(() => import('./pages/PatientStart'));

function RequireRole({ role, children }: { role: string; children: React.ReactNode }) {
  const { user, loading, error, retrySession } = useAuth();
  if (loading) return <LogoLoader fullscreen label="Loading your workspace…" />;
  if (error) return <div className="clinical-workspace session-error"><h1>Unable to load your workspace</h1><p role="alert">{error}</p><button className="button primary" onClick={retrySession}>Retry connection</button></div>;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== role) return <Navigate to={user.role === 'health_worker' ? '/health-worker' : user.role === 'admin' ? '/admin' : '/doctor'} replace />;
  return <>{children}</>;
}

const router = createBrowserRouter([
  { path: '/', element: <App /> },
  { path: '/login', element: <Login /> },
  { path: '/patient/start', element: <Suspense fallback={<LogoLoader fullscreen label="Opening your patient guide…" />}><PatientStart /></Suspense> },
  { path: '/report/:token', element: <Suspense fallback={<LogoLoader fullscreen label="Verifying your report…" />}><ScanReport /></Suspense> },
  { path: '/scan/:token', element: <Suspense fallback={<LogoLoader fullscreen label="Verifying your report…" />}><ScanReport /></Suspense> },
  {
    path: '/health-worker',
    element: (
      <RequireRole role="health_worker">
        <Suspense fallback={<LogoLoader fullscreen label="Loading your workspace…" />}>
          <HealthWorker />
        </Suspense>
      </RequireRole>
    ),
  },
  {
    path: '/doctor',
    element: (
      <RequireRole role="doctor">
        <Suspense fallback={<LogoLoader fullscreen label="Loading your workspace…" />}>
          <Doctor />
        </Suspense>
      </RequireRole>
    ),
  },
  { path: '/health-worker/profile', element: <RequireRole role="health_worker"><Suspense fallback={<LogoLoader fullscreen label="Loading your workspace…" />}><HealthWorker /></Suspense></RequireRole> },
  { path: '/health-worker/adherence', element: <RequireRole role="health_worker"><Suspense fallback={<LogoLoader fullscreen label="Loading patient adherence…" />}><HealthWorker /></Suspense></RequireRole> },
  { path: '/doctor/profile', element: <RequireRole role="doctor"><Suspense fallback={<LogoLoader fullscreen label="Loading your workspace…" />}><Doctor /></Suspense></RequireRole> },
  { path: '/doctor/adherence', element: <RequireRole role="doctor"><Suspense fallback={<LogoLoader fullscreen label="Loading patient adherence…" />}><Doctor /></Suspense></RequireRole> },
  { path: '/admin', element: <RequireRole role="admin"><Suspense fallback={<LogoLoader fullscreen label="Loading configuration…" />}><Admin /></Suspense></RequireRole> },
  { path: '/doctor/cases/:caseId/retina', element: <RequireRole role="doctor"><Suspense fallback={<LogoLoader fullscreen label="Loading your workspace…" />}><RetinaViewer /></Suspense></RequireRole> },
  { path: '*', element: <Navigate to="/" replace /> },
]);

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  </React.StrictMode>
);
