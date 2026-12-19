import type { Case } from './api';

export interface CaseFilters {
  query: string;
  priority: 'all' | 'urgent' | 'routine';
  status: 'all' | Case['status'];
  from: string;
  to: string;
  sort: 'priority' | 'newest' | 'oldest';
}
export const DEFAULT_FILTERS: CaseFilters = {
  query: '', priority: 'all', status: 'all', from: '', to: '', sort: 'priority',
};
export function submittedTime(value: string): number {
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(value)
    ? value.replace(' ', 'T') + 'Z' : value;
  return new Date(iso).getTime();
}
export function localDateKey(time: number): string {
  const date = new Date(time);
  if (!Number.isFinite(time)) return '';
  return `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`;
}
export function filterCases(cases: Case[], filters: CaseFilters): Case[] {
  const query = filters.query.trim().toLocaleLowerCase();
  return cases.filter(c => {
    if (query && ![c.patient_name, c.id, c.patient_place, c.health_worker_name, c.doctor_name]
      .some(value => value?.toLocaleLowerCase().includes(query))) return false;
    if (filters.priority === 'urgent' && !c.urgent) return false;
    if (filters.priority === 'routine' && c.urgent) return false;
    if (filters.status !== 'all' && c.status !== filters.status) return false;
    const date = localDateKey(submittedTime(c.submitted_at));
    if ((filters.from || filters.to) && !date) return false;
    return (!filters.from || date >= filters.from) && (!filters.to || date <= filters.to);
  }).sort((a,b) => {
    if (filters.sort === 'priority' && (a.status === 'Pending') !== (b.status === 'Pending')) {
      return a.status === 'Pending' ? -1 : 1;
    }
    if (filters.sort === 'priority' && Boolean(a.urgent) !== Boolean(b.urgent)) return a.urgent ? -1 : 1;
    const aTime = submittedTime(a.submitted_at);
    const bTime = submittedTime(b.submitted_at);
    if (!Number.isFinite(aTime)) return Number.isFinite(bTime) ? 1 : a.id.localeCompare(b.id);
    if (!Number.isFinite(bTime)) return -1;
    const order = filters.sort === 'oldest' ? aTime-bTime : bTime-aTime;
    return order || a.id.localeCompare(b.id);
  });
}
