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
  query: '',
  priority: 'all',
  status: 'all',
  from: '',
  to: '',
  sort: 'priority',
};

export function submittedTime(value: string): number {
  // Legacy API timestamps omit the UTC suffix.
  const iso = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(value)
    ? value.replace(' ', 'T') + 'Z'
    : value;
  return new Date(iso).getTime();
}

export function localDateKey(time: number): string {
  if (!Number.isFinite(time)) return '';
  const date = new Date(time);
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

function matchesQuery(record: Case, query: string): boolean {
  const fields = [
    record.patient_name,
    record.id,
    record.patient_place,
    record.health_worker_name,
    record.doctor_name,
  ];
  return fields.some(value => value?.toLocaleLowerCase().includes(query));
}

function compareCases(a: Case, b: Case, sort: CaseFilters['sort']): number {
  if (sort === 'priority') {
    const aPending = a.status === 'Pending';
    const bPending = b.status === 'Pending';
    if (aPending !== bPending) return aPending ? -1 : 1;
    if (Boolean(a.urgent) !== Boolean(b.urgent)) return a.urgent ? -1 : 1;
  }

  // Keep undated cases last in either direction and break ties by case ID.
  const aTime = submittedTime(a.submitted_at);
  const bTime = submittedTime(b.submitted_at);
  if (!Number.isFinite(aTime)) return Number.isFinite(bTime) ? 1 : a.id.localeCompare(b.id);
  if (!Number.isFinite(bTime)) return -1;
  const order = sort === 'oldest' ? aTime - bTime : bTime - aTime;
  return order || a.id.localeCompare(b.id);
}

export function filterCases(cases: Case[], filters: CaseFilters): Case[] {
  const query = filters.query.trim().toLocaleLowerCase();
  const matches = cases.filter(record => {
    if (query && !matchesQuery(record, query)) return false;
    if (filters.priority === 'urgent' && !record.urgent) return false;
    if (filters.priority === 'routine' && record.urgent) return false;
    if (filters.status !== 'all' && record.status !== filters.status) return false;
    if (!filters.from && !filters.to) return true;

    const date = localDateKey(submittedTime(record.submitted_at));
    if (!date) return false;
    return (!filters.from || date >= filters.from) && (!filters.to || date <= filters.to);
  });
  return matches.sort((a, b) => compareCases(a, b, filters.sort));
}
