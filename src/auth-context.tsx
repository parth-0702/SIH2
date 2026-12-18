/** auth-context.tsx — React auth context: stores JWT + user in localStorage. */
import { createContext, useContext, useState, useEffect, type ReactNode } from 'react';
import type { User, Role } from './api';
import { api, ApiError } from './api';
import { forgetOfflineStaff, offlineStaff, rememberOfflineStaff } from './offline-capture';

interface AuthState {
  user: User | null;
  token: string | null;
  loading: boolean;
  error: string;
}

interface AuthCtx extends AuthState {
  login: (username: string, password: string, role: Role) => Promise<Role>;
  logout: () => Promise<void>;
  updateUser: (user: User) => void;
  retrySession: () => void;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({
    user: null,
    token: localStorage.getItem('netra_jwt'),
    loading: true,
    error: '',
  });

  const retrySession = () => {
    const token = localStorage.getItem('netra_jwt');
    if (!token) { setState(s => ({ ...s, loading: false })); return; }
    setState(s => ({ ...s, loading: true, error: '' }));
    if (!navigator.onLine && window.location.pathname === '/health-worker') {
      void offlineStaff(token).then(user => {
        if (token === localStorage.getItem('netra_jwt')) {
          setState({ user, token, loading: false, error: user ? '' : 'Connect to the internet to open your workspace.' });
        }
      });
      return;
    }
    api.me()
      .then(user => {
        if (token !== localStorage.getItem('netra_jwt')) return;
        void rememberOfflineStaff(user, token).catch(() => {});
        setState({ user, token, loading: false, error: '' });
      })
      .catch(async err => {
        if (token !== localStorage.getItem('netra_jwt')) return;
        if (err instanceof ApiError && err.status === 401) {
          forgetOfflineStaff();
          localStorage.removeItem('netra_jwt');
          setState({ user: null, token: null, loading: false, error: '' });
        } else {
          const user = window.location.pathname === '/health-worker' && err instanceof ApiError &&
            (err.status === 0 || err.status >= 500) ? await offlineStaff(token) : null;
          if (token !== localStorage.getItem('netra_jwt')) return;
          setState({ user, token, loading: false, error: user ? '' : 'Could not connect to your account. Check the server connection and retry.' });
        }
      });
  };
  useEffect(() => {
    const expireSession = () => {
      forgetOfflineStaff();
      localStorage.removeItem('netra_jwt');
      setState({ user: null, token: null, loading: false, error: '' });
    };
    // Another tab may log in as a different role and overwrite netra_jwt.
    const onStorage = (event: StorageEvent) => {
      if (event.key !== 'netra_jwt') return;
      if (!event.newValue) {
        setState({ user: null, token: null, loading: false, error: '' });
        return;
      }
      setState(s => ({ ...s, token: event.newValue, loading: true, error: '' }));
      api.me()
        .then(user => setState({ user, token: event.newValue, loading: false, error: '' }))
        .catch(() => {
          localStorage.removeItem('netra_jwt');
          setState({ user: null, token: null, loading: false, error: '' });
        });
    };
    window.addEventListener('netra:session-expired', expireSession);
    window.addEventListener('storage', onStorage);
    retrySession();
    return () => {
      window.removeEventListener('netra:session-expired', expireSession);
      window.removeEventListener('storage', onStorage);
    };
  }, []);

  const login = async (username: string, password: string, role: Role): Promise<Role> => {
    const res = await api.login(username, password, role);
    localStorage.setItem('netra_jwt', res.token);
    const user = await api.me();
    void rememberOfflineStaff(user, res.token).catch(() => {});
    setState({ user, token: res.token, loading: false, error: '' });
    return res.role;
  };

  const logout = async () => {
    await api.logout().catch(() => {});
    forgetOfflineStaff();
    localStorage.removeItem('netra_jwt');
    setState({ user: null, token: null, loading: false, error: '' });
  };

  const updateUser = (user: User) => setState(current => ({ ...current, user }));
  return <Ctx.Provider value={{ ...state, login, logout, updateUser, retrySession }}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('AuthProvider required');
  return ctx;
}
