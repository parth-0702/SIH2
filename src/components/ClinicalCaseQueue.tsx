import { LogoLoader } from './LogoLoader';
import { useMemo, useState } from 'react';
import type { Case } from '../api';
import { DEFAULT_FILTERS, filterCases, type CaseFilters } from '../case-filters';
import { formatDate, GRADE_LABELS, statusBadge } from '../dash-utils';

export default function ClinicalCaseQueue({ cases, loading, onOpen, role = 'doctor', error = '', onRetry }: {
  cases: Case[]; loading: boolean; onOpen: (id: string) => void; role?: 'doctor' | 'health_worker'; error?: string; onRetry?: () => void;
}) {
  const [filters, setFilters] = useState<CaseFilters>({...DEFAULT_FILTERS});
  const visible = useMemo(() => filterCases(cases, filters), [cases, filters]);
  const update = <K extends keyof CaseFilters>(key: K, value: CaseFilters[K]) =>
    setFilters(current => ({...current, [key]: value}));
  const invalidRange = Boolean(filters.from && filters.to && filters.from > filters.to);
  const filtered = filters.query !== '' || filters.priority !== 'all' || filters.status !== 'all' || filters.from !== '' || filters.to !== '';
  const counts = [
    {label:role === 'doctor' ? 'Assigned cases' : 'Submitted cases', value:cases.length, note:'All your cases'},
    {label:'Awaiting review', value:cases.filter(c=>c.status==='Pending').length, note:role === 'doctor' ? 'Ready for your assessment' : 'With the assigned doctor'},
    {label:'Urgent attention', value:cases.filter(c=>c.urgent && c.status==='Pending').length, note:'Urgent · pending review'},
    {label:'Review completed', value:cases.filter(c=>c.status!=='Pending').length, note:'Reviewed or referred'},
  ];
  if (loading) return <LogoLoader label="Fetching your cases…" />;
  if (error) return <div className="queue-empty"><h2>Cases could not be loaded</h2><p role="alert">{error}</p><button className="button" onClick={onRetry}>Retry</button></div>;
  return <>
    <div className="queue-metrics" aria-label="Queue overview">
      {counts.map((item,i)=><div className={`queue-metric metric-${i}`} key={item.label}>
        <span>{item.label}</span><strong>{loading ? '—' : item.value}</strong><small>{item.note}</small>
      </div>)}
    </div>
    <section className="queue-filters" aria-label="Filter cases">
      <div className="queue-filter-top">
        <label className="queue-search">Search cases
          <input type="search" placeholder="Patient name, case ID or location" value={filters.query} onChange={e=>update('query',e.target.value)}/>
        </label>
        <label>Sort by<select value={filters.sort} onChange={e=>update('sort',e.target.value as CaseFilters['sort'])}>
          <option value="priority">Urgent first</option><option value="newest">Newest first</option><option value="oldest">Oldest first</option>
        </select></label>
      </div>
      <div className="queue-filter-row">
        <label>Priority<select value={filters.priority} onChange={e=>update('priority',e.target.value as CaseFilters['priority'])}>
          <option value="all">All priorities</option><option value="urgent">Urgent only</option><option value="routine">Routine only</option>
        </select></label>
        <label>Status<select value={filters.status} onChange={e=>update('status',e.target.value as CaseFilters['status'])}>
          <option value="all">All statuses</option><option>Pending</option><option>Reviewed</option><option>Referred</option>
        </select></label>
        <label>Submitted from<input type="date" value={filters.from} max={filters.to || undefined} aria-invalid={invalidRange} aria-describedby={invalidRange?'date-range-error':undefined} onChange={e=>update('from',e.target.value)}/></label>
        <label>Submitted to<input type="date" value={filters.to} min={filters.from || undefined} aria-invalid={invalidRange} aria-describedby={invalidRange?'date-range-error':undefined} onChange={e=>update('to',e.target.value)}/></label>
        <button type="button" className="queue-reset" disabled={!filtered && filters.sort==='priority'} onClick={()=>setFilters({...DEFAULT_FILTERS})}>Reset filters</button>
      </div>
      {invalidRange && <p className="queue-range-error" id="date-range-error" role="alert">The start date must be on or before the end date.</p>}
    </section>
    <div className="queue-results-heading">
      <p role="status">{loading ? 'Loading cases…' : `${visible.length} of ${cases.length} cases`}</p>
      <span>Dates shown in your local time</span>
    </div>
    {!loading && visible.length === 0 && <div className="queue-empty">
      <span aria-hidden="true">◎</span><h2>{cases.length ? 'No matching cases' : 'Your queue is clear'}</h2>
      <p>{cases.length ? 'Try another date range, priority or search term.' : (role === 'doctor' ? 'Assigned cases will appear here when they are ready for review.' : 'Start a new screening to add your first case.')}</p>
      {filtered && <button type="button" className="button" onClick={()=>setFilters({...DEFAULT_FILTERS})}>Clear filters</button>}
    </div>}
    <div className="case-grid" aria-busy={loading}>
      {visible.map(c=><button type="button" key={c.id} className="case-card" onClick={()=>onOpen(c.id)}>
        <div className="case-card-top"><span className="queue-case-id">CASE {c.id.slice(0,8)}</span>
          <span className="queue-flags">
            {!!c.urgent && <span className="badge badge-urgent">{c.severity_priority === false ? 'Priority review' : 'Urgent'}</span>}
            {!!c.forwarded_at && <span className="badge badge-forwarded" title={c.forward_reason || undefined}>
              {(c.forward_count ?? 1) > 1
                ? `Forwarded ${c.forward_count} times`
                : 'Forwarded by health worker'}
              {c.forward_reason ? ` · ${c.forward_reason}` : ''}
            </span>}
            {!!c.transferred_at && (
              <span className="badge badge-forwarded">
                Transferred from {c.transferred_from_doctor_name || 'doctor'}
              </span>
            )}
            {role === 'health_worker' && c.patient_email && (
              <span className={`badge ${(c.email_consent || c.patient_email_consent) && !c.email_opt_out ? 'badge-notify-on' : 'badge-notify-off'}`}>
                {(c.email_consent || c.patient_email_consent) && !c.email_opt_out ? 'Notifications on' : 'Off'}
              </span>
            )}
            {!!c.simulated && <span className="badge badge-sim">Simulated</span>}
          </span>
        </div>
        <span className="case-card-name">{c.patient_name}{c.capture_mode && (c.capture_mode === 'both' ? ' · Both eyes' : ' · ' + c.capture_mode + ' eye only')}</span>
        <div className="case-card-meta"><span>{c.patient_place}</span><span>Submitted {formatDate(c.submitted_at)}</span></div>
        <div className="queue-assessment"><span className="queue-label">{c.model_mode === 'trained' ? 'AI screening assessment' : 'Placeholder assessment'}</span>
          {!!c.uncertain_eyes?.length && <strong>Uncertain prediction · {c.uncertain_eyes.join(' and ')}</strong>}
          {c.ai_grade != null ? <span className={`grade-chip predicted-grade grade-${c.ai_grade}`}>Predicted Grade {c.ai_grade} · {GRADE_LABELS[c.ai_grade] ?? 'Unavailable'}</span> : <span className="queue-confidence">No grade available</span>}
          {c.ai_confidence != null && <span className="queue-confidence">{(c.ai_confidence*100).toFixed(0)}% {c.model_mode === 'trained' ? `${c.model_calibrated ? 'calibrated ' : 'uncalibrated '}confidence` : 'dummy confidence'}</span>}
        </div>
        <span className="case-card-from">{role === 'doctor' ? `Submitted by ${c.health_worker_name || 'Health worker'}` : `Assigned to ${c.doctor_name || 'Awaiting assignment'}`}</span>
        <div className="queue-card-footer">{statusBadge(c.status)}<span>View case <b aria-hidden="true">↗</b></span></div>
      </button>)}
    </div>
  </>;
}
