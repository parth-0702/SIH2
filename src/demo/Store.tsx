import { createContext, useContext, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import type { ScreeningCase } from './domain';
type Role = 'operator' | 'clinician' | 'patient';
type Store = { cases: ScreeningCase[]; current?: ScreeningCase; role: Role; setRole: (role: Role) => void; select: (id: string) => void; add: (c: ScreeningCase) => void; update: (id: string, patch: Partial<ScreeningCase>) => void; reset: () => void; storageError: string };
const Context = createContext<Store | null>(null);
export function DemoProvider({ children }: { children: ReactNode }) {
  const [cases, setCases] = useState<ScreeningCase[]>(() => { try { const value = JSON.parse(localStorage.getItem('retina-demo-v2') || '[]'); return Array.isArray(value) ? value.filter(c => typeof c.id === 'string' && typeof c.image === 'string' && Array.isArray(c.audit)).slice(0, 12) : []; } catch { return []; } });
  const [id, setId] = useState<string>(); const [role, setRole] = useState<Role>('operator'); const [storageError, setStorageError] = useState('');
  useEffect(() => { try { localStorage.setItem('retina-demo-v2', JSON.stringify(cases)); setStorageError(''); } catch { setStorageError('Browser storage is full or unavailable. This session works, but new changes may not survive a refresh. Export reports before leaving.'); } }, [cases]);
  const current = cases.find(c => c.id === id) || cases[0];
  return <Context.Provider value={{ cases, current, role, setRole, storageError, select: setId, add: c => { setCases(old => [c, ...old].slice(0, 12)); setId(c.id); }, update: (key, patch) => setCases(old => old.map(c => c.id === key ? { ...c, ...patch } : c)), reset: () => { setCases([]); setId(undefined); } }}>{children}</Context.Provider>;
}
export function useDemo() { const context = useContext(Context); if (!context) throw new Error('DemoProvider is required.'); return context; }
