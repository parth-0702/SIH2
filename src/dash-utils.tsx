/** dash-utils.tsx — shared helpers for dashboard UI */
import type { JSX } from 'react';

export const GRADE_LABELS: Record<number, string> = {
  0: 'No DR', 1: 'Mild NPDR', 2: 'Moderate NPDR', 3: 'Severe NPDR', 4: 'Proliferative DR',
};
export const GRADE_COLORS: Record<number, string> = {
  0: 'var(--clinical-grade-0, #4ade80)', 1: 'var(--clinical-grade-1, #facc15)', 2: 'var(--clinical-grade-2, #fb923c)', 3: 'var(--clinical-grade-3, #f87171)', 4: 'var(--clinical-grade-4, #dc2626)',
};

export function formatDate(iso: string): string {
  if (!iso) return '—';
  const utc = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(iso) ? iso.replace(' ', 'T') + 'Z' : iso;
  return new Date(utc).toLocaleString('en-IN', {
    day: '2-digit', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

export function urgencyBadge(urgent: number): JSX.Element | null {
  return urgent ? <span className="badge badge-urgent">URGENT</span> : null;
}

export function statusBadge(status: string): JSX.Element {
  const cls = status === 'Pending' ? 'badge-pending' : status === 'Reviewed' ? 'badge-reviewed' : 'badge-referred';
  return <span className={`badge ${cls}`}>{status}</span>;
}

export function confLabel(c: number): string {
  return `${(c * 100).toFixed(1)}%`;
}
