import { LogoLoader } from './components/LogoLoader';
import './logo-loader.css';
import React, { lazy, Suspense } from 'react';
import ReactDOM from 'react-dom/client';
import { createBrowserRouter, RouterProvider, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth-context';
import { I18nProvider, useI18n } from './i18n/I18nContext';
import App from './App';
import Login from './pages/Login';
import './styles.css';
import './dash.css';
import './clinical-workspace.css';
import './workspace-polish.css';
import './brand.css';
import './scan-report.css';
import './care-plan-config.css';
import './r5-accessibility.css';

const HealthWorker = lazy(() => import('./pages/HealthWorker'));
const RetinaViewer = lazy(() => import('./pages/RetinaViewer'));
const Doctor = lazy(() => import('./pages/Doctor'));
const AdminAudit = lazy(() => import('./pages/AdminAudit'));
const ScanReport = lazy(() => import('./pages/ScanReport'));
const PatientStart = lazy(() => import('./pages/PatientStart'));

function homeForRole(role: string): string {
  if (role === 'health_worker') return '/health-worker';
  if (role === 'doctor') return '/doctor';
  if (role === 'admin') return '/admin';
  return '/login';
}

function RequireRole({ role, children }: { role: string; children: React.ReactNode }) {
  const { t, lang } = useI18n();
  const { user, loading, error, retrySession } = useAuth();
  if (loading) return <LogoLoader fullscreen label={t.workspaceLoading} />;
  if (error) return <div className="clinical-workspace session-error"><h1>{t.workspaceError}</h1>{lang === 'en' && <p role="alert">{error}</p>}<button className="button primary" onClick={retrySession}>{t.retry}</button></div>;
  if (!user) return <Navigate to={role === 'admin' ? '/login?role=admin' : '/login'} replace />;
  if (user.role !== role) return <Navigate to={homeForRole(user.role)} replace />;
  return <>{children}</>;
}

function WorkspaceLoader() {
  const { t } = useI18n();
  return <LogoLoader fullscreen label={t.workspaceLoading} />;
}

const router = createBrowserRouter([
  { path: '/', element: <App /> },
  { path: '/login', element: <Login /> },
  { path: '/admin', element: <RequireRole role="admin"><Suspense fallback={<LogoLoader fullscreen label="Loading audit events…" />}><AdminAudit /></Suspense></RequireRole> },
  { path: '/patient/start', element: <Suspense fallback={<LogoLoader fullscreen label="Opening your patient guide…" />}><PatientStart /></Suspense> },
  { path: '/report/:token', element: <Suspense fallback={<LogoLoader fullscreen label="Verifying your report…" />}><ScanReport /></Suspense> },
  { path: '/scan/:token', element: <Suspense fallback={<LogoLoader fullscreen label="Verifying your report…" />}><ScanReport /></Suspense> },
  {
    path: '/health-worker',
    element: (
      <RequireRole role="health_worker">
        <Suspense fallback={<WorkspaceLoader />}>
          <HealthWorker />
        </Suspense>
      </RequireRole>
    ),
  },
  {
    path: '/doctor',
    element: (
      <RequireRole role="doctor">
        <Suspense fallback={<WorkspaceLoader />}>
          <Doctor />
        </Suspense>
      </RequireRole>
    ),
  },
  { path: '/health-worker/profile', element: <RequireRole role="health_worker"><Suspense fallback={<WorkspaceLoader />}><HealthWorker /></Suspense></RequireRole> },
  { path: '/doctor/profile', element: <RequireRole role="doctor"><Suspense fallback={<WorkspaceLoader />}><Doctor /></Suspense></RequireRole> },
  { path: '/doctor/adherence', element: <RequireRole role="doctor"><Suspense fallback={<LogoLoader fullscreen label="Loading patient adherence…" />}><Doctor /></Suspense></RequireRole> },
  { path: '/doctor/cases/:caseId/retina', element: <RequireRole role="doctor"><Suspense fallback={<WorkspaceLoader />}><RetinaViewer /></Suspense></RequireRole> },
  { path: '*', element: <Navigate to="/" replace /> },
]);

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <I18nProvider>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </I18nProvider>
  </React.StrictMode>
);
