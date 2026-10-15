import { Brand } from '../components/Brand';
import { LogoLoader } from '../components/LogoLoader';
import { useState, type FormEvent } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import type { Role } from '../api';
import { useAuth } from '../auth-context';

interface DemoAccount {
  label: string;
  username: string;
  password: string;
  role: Role;
}

const DEMO_ACCOUNTS: DemoAccount[] = [
  // Health Workers
  { label: 'Kishan Patel — Rajkot (Rajkot Rural PHC)', username: 'kishan.hw', password: 'Netra@HWGuj1', role: 'health_worker' },
  { label: 'Nisha Dave — Ahmedabad (Sanand PHC)', username: 'nisha.hw', password: 'Netra@HWGuj2', role: 'health_worker' },
  { label: 'Priya Sharma — Hyderabad (Anandpur PHC)', username: 'priya.hw', password: 'Netra@HW1', role: 'health_worker' },
  { label: 'Ravi Kumar — Warangal (Bhavani PHC)', username: 'ravi.hw', password: 'Netra@HW2', role: 'health_worker' },

  // Doctors - Gujarat
  { label: 'Dr. Bhavik Mehta — Rajkot (District Eye Hospital)', username: 'bhavik.doc', password: 'Netra@DocGuj3', role: 'doctor' },
  { label: 'Dr. Rajesh Shah — Ahmedabad (Civil Hospital Eye Inst.)', username: 'rajesh.doc', password: 'Netra@DocGuj1', role: 'doctor' },
  { label: 'Dr. Meera Desai — Surat (New Civil Eye Hospital)', username: 'meera.doc', password: 'Netra@DocGuj2', role: 'doctor' },
  { label: 'Dr. Anita Joshi — Jamnagar (GG Govt Eye Hospital)', username: 'anita.doc', password: 'Netra@DocGuj4', role: 'doctor' },
  { label: 'Dr. Hiren Parikh — Vadodara (SSG Eye Hospital)', username: 'hiren.doc', password: 'Netra@DocGuj5', role: 'doctor' },

  // Doctors - Out of Gujarat
  { label: 'Dr. Vikram Kulkarni — Mumbai (KEM Eye Institute)', username: 'vikram.doc', password: 'Netra@DocMum', role: 'doctor' },
  { label: 'Dr. Pooja Sharma — Jaipur (SMS Medical College)', username: 'pooja.doc', password: 'Netra@DocJai', role: 'doctor' },
  { label: 'Dr. Arjun Rao — Hyderabad (District Hospital)', username: 'arjun.doc', password: 'Netra@Doc1', role: 'doctor' },
  { label: 'Dr. Sunita Patel — Warangal (Warangal Eye Care)', username: 'sunita.doc', password: 'Netra@Doc2', role: 'doctor' },
  { label: 'Dr. Mohammed Irfan — Nalgonda (District Eye Hospital)', username: 'irfan.doc', password: 'Netra@Doc3', role: 'doctor' },
  { label: 'Dr. Kavitha Reddy — Karimnagar (Retina Clinic)', username: 'kavitha.doc', password: 'Netra@Doc4', role: 'doctor' },

  // Administrator
  { label: 'Netra Admin — Platform operations', username: 'admin', password: 'Netra@Admin1', role: 'admin' },
];

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [role, setRole] = useState<Role>('health_worker');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const availableDemos = DEMO_ACCOUNTS.filter(a => a.role === role);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const authenticatedRole = await login(username.trim(), password, role);
      navigate(authenticatedRole === 'health_worker' ? '/health-worker' : authenticatedRole === 'admin' ? '/admin' : '/doctor', { replace: true });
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
          <label className="login-field" htmlFor="login-role">
            <span>Role</span>
            <select
              id="login-role"
              aria-label="Role"
              value={role}
              onChange={e => {
                const newRole = e.target.value as Role;
                setRole(newRole);
                const first = DEMO_ACCOUNTS.find(a => a.role === newRole);
                if (first) {
                  setUsername(first.username);
                  setPassword(first.password);
                }
              }}
              disabled={busy}
            >
              <option value="health_worker">Health worker</option>
              <option value="doctor">Doctor</option>
              <option value="admin">Administrator</option>
            </select>
          </label>

          {(import.meta.env.VITE_ENABLE_DEMO_AUTOFILL === 'true' || import.meta.env.VITE_COMPETITION_MODE === 'true' || import.meta.env.DEV) && (
            <label className="login-field" htmlFor="demo-account-select">
              <span>Quick Demo Account</span>
              <select
                id="demo-account-select"
                aria-label="Quick Demo Account"
                disabled={busy}
                value={username}
                onChange={e => {
                  const acc = availableDemos.find(a => a.username === e.target.value);
                  if (acc) {
                    setUsername(acc.username);
                    setPassword(acc.password);
                    setError('');
                  }
                }}
              >
                <option value="">Select a demo account…</option>
                {availableDemos.map(acc => (
                  <option key={acc.username} value={acc.username}>
                    {acc.label}
                  </option>
                ))}
              </select>
            </label>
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
