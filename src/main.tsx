import React, { lazy, Suspense } from 'react';
import ReactDOM from 'react-dom/client';
import { createBrowserRouter, RouterProvider, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth-context';
import App from './App';
import Login from './pages/Login';
import './styles.css';
import './dash.css';

const HealthWorker = lazy(() => import('./pages/HealthWorker'));
const Doctor = lazy(() => import('./pages/Doctor'));

function RequireRole({ role, children }: { role: string; children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="dash-spinner">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== role) return <Navigate to={user.role === 'health_worker' ? '/health-worker' : '/doctor'} replace />;
  return <>{children}</>;
}

const router = createBrowserRouter([
  { path: '/', element: <App /> },
  { path: '/login', element: <Login /> },
  {
    path: '/health-worker',
    element: (
      <RequireRole role="health_worker">
        <Suspense fallback={<div className="dash-spinner">Loading…</div>}>
          <HealthWorker />
        </Suspense>
      </RequireRole>
    ),
  },
  {
    path: '/doctor',
    element: (
      <RequireRole role="doctor">
        <Suspense fallback={<div className="dash-spinner">Loading…</div>}>
          <Doctor />
        </Suspense>
      </RequireRole>
    ),
  },
  { path: '*', element: <Navigate to="/" replace /> },
]);

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  </React.StrictMode>
);
