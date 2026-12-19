import { Brand } from '../components/Brand';
import { LogoLoader } from '../components/LogoLoader';
import { LanguageSwitcher } from '../components/AccessibilityBar';
import { useI18n } from '../i18n/I18nContext';
import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate, useSearchParams, Link } from 'react-router-dom';
import { BASE, type Role } from '../api';
import { useAuth } from '../auth-context';

type LoginRole = Role;

interface DemoAccount {
  label: string;
  username: string;
  role: LoginRole;
}

const DEMO_ACCOUNTS: DemoAccount[] = [
  { label: 'Demo administrator', username: 'demo.admin', role: 'admin' },
  // Health Workers
  { label: 'Kishan Patel — Rajkot (Rajkot Rural PHC)', username: 'kishan.hw', role: 'health_worker' },
  { label: 'Nisha Dave — Ahmedabad (Sanand PHC)', username: 'nisha.hw', role: 'health_worker' },
  { label: 'Priya Sharma — Hyderabad (Anandpur PHC)', username: 'priya.hw', role: 'health_worker' },
  { label: 'Ravi Kumar — Warangal (Bhavani PHC)', username: 'ravi.hw', role: 'health_worker' },
  { label: 'Meena Devi — Suryapet (Suryapet Primary Centre)', username: 'meena.hw', role: 'health_worker' },

  // Doctors - Gujarat
  { label: 'Dr. Bhavik Mehta — Rajkot (District Eye Hospital)', username: 'bhavik.doc', role: 'doctor' },
  { label: 'Dr. Rajesh Shah — Ahmedabad (Civil Hospital Eye Inst.)', username: 'rajesh.doc', role: 'doctor' },
  { label: 'Dr. Meera Desai — Surat (New Civil Eye Hospital)', username: 'meera.doc', role: 'doctor' },
  { label: 'Dr. Anita Joshi — Jamnagar (GG Govt Eye Hospital)', username: 'anita.doc', role: 'doctor' },
  { label: 'Dr. Hiren Parikh — Vadodara (SSG Eye Hospital)', username: 'hiren.doc', role: 'doctor' },

  // Doctors - Out of Gujarat
  { label: 'Dr. Vikram Kulkarni — Mumbai (KEM Eye Institute)', username: 'vikram.doc', role: 'doctor' },
  { label: 'Dr. Pooja Sharma — Jaipur (SMS Medical College)', username: 'pooja.doc', role: 'doctor' },
  { label: 'Dr. Arjun Rao — Hyderabad (District Hospital)', username: 'arjun.doc', role: 'doctor' },
  { label: 'Dr. Sunita Patel — Warangal (Warangal Eye Care)', username: 'sunita.doc', role: 'doctor' },
  { label: 'Dr. Mohammed Irfan — Nalgonda (District Eye Hospital)', username: 'irfan.doc', role: 'doctor' },
  { label: 'Dr. Kavitha Reddy — Karimnagar (Retina Clinic)', username: 'kavitha.doc', role: 'doctor' },
];

// Only a loopback demo server can supply passwords. Never persist them in the app.
type DemoPasswords = { roles?: Partial<Record<Role, string>>; accounts?: Record<string, string> };
function passwordFor(account: DemoAccount, passwords: DemoPasswords) {
  return passwords.roles?.[account.role] || passwords.accounts?.[account.username] || '';
}
const demoEnabled = import.meta.env.VITE_ENABLE_DEMO_AUTOFILL === 'true' ||
  import.meta.env.VITE_COMPETITION_MODE === 'true' || import.meta.env.DEV;

export default function Login() {
  const { login } = useAuth();
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [role, setRole] = useState<LoginRole>(() => params.get('role') === 'admin' ? 'admin' : 'health_worker');
  const firstDemo = demoEnabled ? DEMO_ACCOUNTS.find(a => a.role === role) : undefined;
  const [username, setUsername] = useState(firstDemo?.username ?? '');
  const [passwords, setPasswords] = useState<DemoPasswords>({});
  const [manualPassword, setManualPassword] = useState<string>();
  const [demoAccount, setDemoAccount] = useState(firstDemo);
  const password = manualPassword ?? (demoAccount ? passwordFor(demoAccount, passwords) : '');
  useEffect(() => {
    const loopback = ['localhost', '127.0.0.1', '[::1]'];
    if (!demoEnabled || !loopback.includes(location.hostname) ||
        !loopback.includes(new URL(BASE, location.href).hostname)) return;
    const controller = new AbortController();
    fetch('/__netra/demo-accounts', {signal: controller.signal, cache: 'no-store', headers: {'X-Netra-Demo': '1'}})
      .then(response => response.ok && response.headers.get('content-type')?.includes('application/json')
        ? response.json() : {})
      .then(data => { if (!controller.signal.aborted && data) setPasswords(data); })
      .catch(() => { /* Manual sign-in stays available. */ });
    return () => controller.abort();
  }, []);
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const availableDemos = DEMO_ACCOUNTS.filter(a => a.role === role);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const authenticatedRole = await login(username.trim(), password, role);
      const home = { health_worker: '/health-worker', doctor: '/doctor', admin: '/admin' };
      navigate(home[authenticatedRole], { replace: true });
    } catch (err: unknown) {
      setError(lang === 'en' && err instanceof Error ? err.message : t.loginFailed);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-page light-login" lang={lang}>
      {busy && <LogoLoader fullscreen label={t.loginLoadingOverlay} />}
      <div className="login-card">
        <div className="r5-login-lang-wrap">
          <LanguageSwitcher compact />
        </div>

        {/* Brand */}
        <Link to="/" className="brand login-brand" aria-label="Netra-Screen">
          <Brand />
        </Link>

        <span className="login-eyebrow">{t.loginEyebrow}</span>
        <h1 className="login-heading">{t.loginHeading}</h1>
        <p className="login-sub">{t.loginSub}</p>

        <form className="login-form" onSubmit={handleSubmit}>
          <label className="login-field" htmlFor="login-role">
            <span>{t.loginRole}</span>
            <select
              id="login-role"
              aria-label={t.loginRole}
              value={role}
              onChange={e => {
                const newRole = e.target.value as Role;
                setRole(newRole);
                setShowPassword(false);
                setError('');
                const firstForRole = demoEnabled ? DEMO_ACCOUNTS.find(a => a.role === newRole) : undefined;
                setUsername(firstForRole?.username ?? '');
                setDemoAccount(firstForRole);
                setManualPassword(undefined);
              }}
              disabled={busy}
            >
              <option value="health_worker">{t.loginRoleHW}</option>
              <option value="doctor">{t.loginRoleDoc}</option>
              <option value="admin">{{en: 'Administrator', te: 'నిర్వాహకుడు', hi: 'व्यवस्थापक'}[lang]}</option>
            </select>
          </label>

          {demoEnabled && (
            <label className="login-field" htmlFor="demo-account-select">
              <span>{t.loginDemoAccount}</span>
              <select
                id="demo-account-select"
                aria-label={t.loginDemoAccount}
                disabled={busy}
                value={username}
                onChange={e => {
                  const acc = availableDemos.find(a => a.username === e.target.value);
                  setDemoAccount(acc);
                  setShowPassword(false);
                  setUsername(acc?.username ?? '');
                  setManualPassword(undefined);
                  setError('');
                }}
              >
                <option value="">{t.loginDemoPlaceholder}</option>
                {availableDemos.map(acc => (
                  <option key={acc.username} value={acc.username}>
                    {acc.label}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="login-field" htmlFor="username">
            <span>{t.loginUsername}</span>
            <input
              id="username"
              type="text"
              autoComplete="username"
              value={username}
              onChange={e => { setUsername(e.target.value); setDemoAccount(undefined); setShowPassword(false); }}
              required
              disabled={busy}
              placeholder="priya.hw"
            />
          </label>
          <div className="login-field">
            <label htmlFor="password">{t.loginPassword}</label>
            <div className="login-password-wrap">
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={e => setManualPassword(e.target.value)}
                required
                disabled={busy}
                placeholder="••••••••"
              />
              <button
                type="button"
                className="login-password-toggle"
                onClick={() => setShowPassword(v => !v)}
                aria-label={showPassword ? t.loginHidePassword : t.loginShowPassword}
                aria-pressed={showPassword}
                disabled={busy}
              >
                {showPassword ? t.loginHide : t.loginShow}
              </button>
            </div>
          </div>

          {error && <p className="login-error" role="alert">{error}</p>}

          <button
            id="login-submit"
            type="submit"
            className="button primary login-submit"
            disabled={busy}
          >
            {busy ? t.loginSubmitting : t.loginSubmit} <span aria-hidden="true">→</span>
          </button>
        </form>

        <p className="login-footer">
          {t.disclaimerLine1} {t.disclaimerLine2} {t.disclaimerLine3}
        </p>
        <p className="login-footer" style={{ marginTop: '6px' }}>
          <Link to="/">{t.loginBackHome}</Link>
        </p>
      </div>
    </div>
  );
}
