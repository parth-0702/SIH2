/** auth-context.tsx — React auth context: stores JWT + user in localStorage. */
import { createContext, useContext, useState, useEffect, type ReactNode } from 'react';
import type { User, Role } from './api';
import { api } from './api';

interface AuthState {
  user: User | null;
  token: string | null;
  loading: boolean;
}

interface AuthCtx extends AuthState {
  login: (username: string, password: string, role: Role) => Promise<Role>;
  logout: () => Promise<void>;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({
    user: null,
    token: localStorage.getItem('netra_jwt'),
    loading: true,
  });

  useEffect(() => {
    const token = localStorage.getItem('netra_jwt');
    if (!token) { setState(s => ({ ...s, loading: false })); return; }
    api.me()
      .then(user => setState({ user, token, loading: false }))
      .catch(() => {
        localStorage.removeItem('netra_jwt');
        setState({ user: null, token: null, loading: false });
      });
  }, []);

  const login = async (username: string, password: string, role: Role): Promise<Role> => {
    const res = await api.login(username, password, role);
    localStorage.setItem('netra_jwt', res.token);
    const user = await api.me();
    setState({ user, token: res.token, loading: false });
    return res.role;
  };

  const logout = async () => {
    await api.logout().catch(() => {});
    localStorage.removeItem('netra_jwt');
    setState({ user: null, token: null, loading: false });
  };

  return <Ctx.Provider value={{ ...state, login, logout }}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('AuthProvider required');
  return ctx;
}
