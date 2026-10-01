import { Brand } from '../components/Brand';
import { LogoLoader } from '../components/LogoLoader';
import { useState, type FormEvent } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import type { Role } from '../api';
import { useAuth } from '../auth-context';

// Temporary convenience for the existing seeded demonstration accounts.
const demoCredentials: Record<Role, { username: string; password: string }> = {
  health_worker: { username: 'priya.hw', password: 'Netra@HW1' },
  doctor: { username: 'arjun.doc', password: 'Netra@Doc1' },
};

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [role, setRole] = useState<Role>('health_worker');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const authenticatedRole = await login(username.trim(), password, role);
      navigate(authenticatedRole === 'health_worker' ? '/health-worker' : '/doctor', { replace: true });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-page light-login">
      {busy && <LogoLoader fullscreen label="Signing you in…" />}
      <div className="login-card">
        {/* Brand */}
        <Link to="/" className="brand login-brand" aria-label="Back to home">
          <Brand />
        </Link>

        <span className="login-eyebrow">YOUR CARE WORKSPACE</span>
        <h1 className="login-heading">Welcome back.</h1>
        <p className="login-sub">Choose your role to continue to Netra-Screen.</p>

        <form className="login-form" onSubmit={handleSubmit}>
          <label className="login-field" htmlFor="login-role"><span>Role</span><select id="login-role" aria-label="Role" value={role} onChange={e => setRole(e.target.value as Role)} disabled={busy}><option value="health_worker">Health worker</option><option value="doctor">Doctor</option></select></label>
          {(import.meta.env.VITE_ENABLE_DEMO_AUTOFILL === 'true' || import.meta.env.VITE_COMPETITION_MODE === 'true' || import.meta.env.DEV) && (
            <button
              type="button"
              className="button login-submit"
              disabled={busy}
              onClick={() => {
                setUsername(demoCredentials[role].username);
                setPassword(demoCredentials[role].password);
                setError('');
              }}
            >
              Autofill {role === 'health_worker' ? 'health worker' : 'doctor'} demo
            </button>
          )}
          <label className="login-field">
            <span>Username</span>
            <input
              id="username"
              type="text"
              autoComplete="username"
              value={username}
              onChange={e => setUsername(e.target.value)}
              required
              disabled={busy}
              placeholder="your.username"
            />
          </label>
          <label className="login-field">
            <span>Password</span>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              required
              disabled={busy}
              placeholder="••••••••"
            />
          </label>

          {error && <p className="login-error" role="alert">{error}</p>}

          <button
            id="login-submit"
            type="submit"
            className="button primary login-submit"
            disabled={busy}
          >
            {busy ? 'Signing in…' : 'Sign in'} <span>→</span>
          </button>
        </form>

        <p className="login-footer">
          Screening support tool. Not a diagnosis. The doctor makes the final decision.
        </p>
        <p className="login-footer" style={{ marginTop: '6px' }}>
          <Link to="/">← Back to information page</Link>
        </p>
      </div>
    </div>
  );
}
