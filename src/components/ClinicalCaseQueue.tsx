import { LogoLoader } from './LogoLoader';
import { useMemo, useState } from 'react';
import type { Case } from '../api';
import { DEFAULT_FILTERS, filterCases, type CaseFilters } from '../case-filters';
import { formatDate, GRADE_LABELS } from '../dash-utils';
import { useI18n } from '../i18n/I18nContext';

export default function ClinicalCaseQueue({ cases, loading, onOpen, role = 'doctor', error = '', onRetry }: {
  cases: Case[]; loading: boolean; onOpen: (id: string) => void; role?: 'doctor' | 'health_worker'; error?: string; onRetry?: () => void;
}) {
  const { t, gradeLabel, statusLabel, dateLocale } = useI18n();
  const isHw = role === 'health_worker';
  const [filters, setFilters] = useState<CaseFilters>({ ...DEFAULT_FILTERS });
  const visible = useMemo(() => filterCases(cases, filters), [cases, filters]);
  const update = <K extends keyof CaseFilters>(key: K, value: CaseFilters[K]) =>
    setFilters(current => ({ ...current, [key]: value }));
  const invalidRange = Boolean(filters.from && filters.to && filters.from > filters.to);
  const filtered = filters.query !== '' || filters.priority !== 'all' || filters.status !== 'all' || filters.from !== '' || filters.to !== '';

  const formatLocalDate = (iso: string) => {
    if (!isHw) return formatDate(iso);
    if (!iso) return '—';
    const utc = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(iso) ? iso.replace(' ', 'T') + 'Z' : iso;
    return new Date(utc).toLocaleString(dateLocale, {
      day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    });
  };

  const renderStatusBadge = (status: string) => {
    const cls = status === 'Pending' ? 'badge-pending' : status === 'Reviewed' ? 'badge-reviewed' : 'badge-referred';
    return <span className={`badge ${cls}`}>{isHw ? statusLabel(status) : status}</span>;
  };

  const counts = [
    { label: isHw ? t.metricSubmitted : 'Assigned cases', value: cases.length, note: isHw ? t.metricSubmittedNote : 'All your cases' },
    { label: isHw ? t.metricPending : 'Awaiting review', value: cases.filter(c => c.status === 'Pending').length, note: isHw ? t.metricPendingNote : 'Ready for your assessment' },
    { label: isHw ? t.metricUrgent : 'Urgent attention', value: cases.filter(c => c.urgent && c.status === 'Pending').length, note: isHw ? t.metricUrgentNote : 'Urgent · pending review' },
    { label: isHw ? t.metricDone : 'Review completed', value: cases.filter(c => c.status !== 'Pending').length, note: isHw ? t.metricDoneNote : 'Reviewed or referred' },
  ];

  if (loading) return <LogoLoader label={isHw ? t.fetchingCases : 'Fetching your cases…'} />;
  if (error) {
    return (
      <div className="queue-empty">
        <h2>{isHw ? t.casesLoadErrorTitle : 'Cases could not be loaded'}</h2>
        <p role="alert">{error}</p>
        <button type="button" className="button" onClick={onRetry}>{isHw ? t.retry : 'Retry'}</button>
      </div>
    );
  }

  return (
    <>
      <div className="queue-metrics" aria-label={isHw ? t.queueOverviewLabel : 'Queue overview'}>
        {counts.map((item, i) => (
          <div className={`queue-metric metric-${i}`} key={item.label}>
            <span>{item.label}</span>
            <strong>{loading ? '—' : item.value}</strong>
            <small>{item.note}</small>
          </div>
        ))}
      </div>

      <section className="queue-filters" aria-label={isHw ? t.filterAriaLabel : 'Filter cases'}>
        <div className="queue-filter-top">
          <label className="queue-search">
            {isHw ? t.searchLabel : 'Search cases'}
            <input
              type="search"
              placeholder={isHw ? t.searchPlaceholder : 'Patient name, case ID or location'}
              value={filters.query}
              onChange={e => update('query', e.target.value)}
            />
          </label>
          <label>
            {isHw ? t.sortLabel : 'Sort by'}
            <select value={filters.sort} onChange={e => update('sort', e.target.value as CaseFilters['sort'])}>
              <option value="priority">{isHw ? t.sortPriority : 'Urgent first'}</option>
              <option value="newest">{isHw ? t.sortNewest : 'Newest first'}</option>
              <option value="oldest">{isHw ? t.sortOldest : 'Oldest first'}</option>
            </select>
          </label>
        </div>
        <div className="queue-filter-row">
          <label>
            {isHw ? t.priorityLabel : 'Priority'}
            <select value={filters.priority} onChange={e => update('priority', e.target.value as CaseFilters['priority'])}>
              <option value="all">{isHw ? t.priorityAll : 'All priorities'}</option>
              <option value="urgent">{isHw ? t.priorityUrgentOnly : 'Urgent only'}</option>
              <option value="routine">{isHw ? t.priorityRoutineOnly : 'Routine only'}</option>
            </select>
          </label>
          <label>
            {isHw ? t.statusLabel : 'Status'}
            <select value={filters.status} onChange={e => update('status', e.target.value as CaseFilters['status'])}>
              <option value="all">{isHw ? t.statusAll : 'All statuses'}</option>
              <option value="Pending">{isHw ? t.statusPending : 'Pending'}</option>
              <option value="Reviewed">{isHw ? t.statusReviewed : 'Reviewed'}</option>
              <option value="Referred">{isHw ? t.statusReferred : 'Referred'}</option>
            </select>
          </label>
          <label>
            {isHw ? t.dateFrom : 'Submitted from'}
            <input type="date" value={filters.from} max={filters.to || undefined} aria-invalid={invalidRange} aria-describedby={invalidRange ? 'date-range-error' : undefined} onChange={e => update('from', e.target.value)} />
          </label>
          <label>
            {isHw ? t.dateTo : 'Submitted to'}
            <input type="date" value={filters.to} min={filters.from || undefined} aria-invalid={invalidRange} aria-describedby={invalidRange ? 'date-range-error' : undefined} onChange={e => update('to', e.target.value)} />
          </label>
          <button type="button" className="queue-reset" disabled={!filtered && filters.sort === 'priority'} onClick={() => setFilters({ ...DEFAULT_FILTERS })}>
            {isHw ? t.resetFilters : 'Reset filters'}
          </button>
        </div>
        {invalidRange && <p className="queue-range-error" id="date-range-error" role="alert">{isHw ? t.dateRangeError : 'The start date must be on or before the end date.'}</p>}
      </section>

      <div className="queue-results-heading">
        <p role="status">{loading ? (isHw ? t.fetchingCases : 'Loading cases…') : (isHw ? t.casesCount(visible.length, cases.length) : `${visible.length} of ${cases.length} cases`)}</p>
        <span>{isHw ? t.datesLocalHint : 'Dates shown in your local time'}</span>
      </div>

      {!loading && visible.length === 0 && (
        <div className="queue-empty">
          <span aria-hidden="true">◎</span>
          <h2>{cases.length ? (isHw ? t.noMatchingTitle : 'No matching cases') : (isHw ? t.queueClearTitle : 'Your queue is clear')}</h2>
          <p>{cases.length ? (isHw ? t.noMatchingDesc : 'Try another date range, priority or search term.') : (role === 'doctor' ? 'Assigned cases will appear here when they are ready for review.' : t.queueClearDesc)}</p>
          {filtered && <button type="button" className="button" onClick={() => setFilters({ ...DEFAULT_FILTERS })}>{isHw ? t.clearFilters : 'Clear filters'}</button>}
        </div>
      )}

      <div className="case-grid" aria-busy={loading}>
        {visible.map(c => (
          <button type="button" key={c.id} className="case-card" onClick={() => onOpen(c.id)}>
            <div className="case-card-top">
              <span className="queue-case-id">{isHw ? t.casePrefix : 'CASE'} {c.id.slice(0, 8)}</span>
              <span className="queue-flags">
                {!!c.urgent && <span className="badge badge-urgent">{c.severity_priority === false ? (isHw ? t.badgePriorityReview : 'Priority review') : (isHw ? t.badgeUrgent : 'Urgent')}</span>}
                {!!c.forwarded_at && (
                  <span className="badge badge-forwarded" title={c.forward_reason || undefined}>
                    {(c.forward_count ?? 1) > 1
                      ? (isHw ? t.badgeForwardedCount(c.forward_count ?? 1) : `Forwarded ${c.forward_count} times`)
                      : (isHw ? t.badgeForwarded : 'Forwarded by health worker')}
                    {c.forward_reason ? ` · ${c.forward_reason}` : ''}
                  </span>
                )}
                {!!c.transferred_at && (
                  <span className="badge badge-forwarded">
                    {isHw ? t.badgeTransferredFrom(c.transferred_from_doctor_name || '') : `Transferred from ${c.transferred_from_doctor_name || 'doctor'}`}
                  </span>
                )}
                {role === 'health_worker' && c.patient_email && (
                  <span className={`badge ${(c.email_consent || c.patient_email_consent) && !c.email_opt_out ? 'badge-notify-on' : 'badge-notify-off'}`}>
                    {(c.email_consent || c.patient_email_consent) && !c.email_opt_out ? t.badgeNotifyOn : t.badgeNotifyOff}
                  </span>
                )}
                {!!c.simulated && <span className="badge badge-sim">{isHw ? t.badgeSimulated : 'Simulated'}</span>}
              </span>
            </div>
            <span className="case-card-name">
              {c.patient_name}
              {c.capture_mode && (
                c.capture_mode === 'both'
                  ? ` · ${isHw ? t.bothEyesSuffix : 'Both eyes'}`
                  : ` · ${isHw ? t.singleEyeSuffix(c.capture_mode === 'right' ? t.rightWord : t.leftWord) : `${c.capture_mode} eye only`}`
              )}
            </span>
            <div className="case-card-meta">
              <span>{c.patient_place}</span>
              <span>{isHw ? t.submittedPrefix : 'Submitted'} {formatLocalDate(c.submitted_at)}</span>
            </div>
            <div className="queue-assessment">
              <span className="queue-label">{c.model_mode === 'trained' ? (isHw ? t.aiAssessmentLabel : 'AI screening assessment') : (isHw ? t.placeholderAssessmentLabel : 'Placeholder assessment')}</span>
              {!!c.uncertain_eyes?.length && (
                <strong>
                  {isHw
                    ? t.uncertainPrediction(c.uncertain_eyes.map(e => (e === 'right' ? t.rightWord : t.leftWord)).join(' & '))
                    : `Uncertain prediction · ${c.uncertain_eyes.join(' and ')}`}
                </strong>
              )}
              {c.ai_grade != null ? (
                <span className={`grade-chip predicted-grade grade-${c.ai_grade}`}>
                  {isHw ? t.predictedGradeChip(c.ai_grade, gradeLabel(c.ai_grade)) : `Predicted Grade ${c.ai_grade} · ${GRADE_LABELS[c.ai_grade] ?? 'Unavailable'}`}
                </span>
              ) : (
                <span className="queue-confidence">{isHw ? t.noGradeAvailable : 'No grade available'}</span>
              )}
              {c.ai_confidence != null && (
                <span className="queue-confidence">
                  {isHw
                    ? c.model_mode === 'trained'
                      ? (c.model_calibrated ? t.confidenceCalibrated((c.ai_confidence * 100).toFixed(0)) : t.confidenceUncalibrated((c.ai_confidence * 100).toFixed(0)))
                      : t.confidenceDummy((c.ai_confidence * 100).toFixed(0))
                    : `${(c.ai_confidence * 100).toFixed(0)}% ${c.model_mode === 'trained' ? `${c.model_calibrated ? 'calibrated ' : 'uncalibrated '}confidence` : 'dummy confidence'}`}
                </span>
              )}
            </div>
            <span className="case-card-from">
              {role === 'doctor'
                ? `Submitted by ${c.health_worker_name || 'Health worker'}`
                : (c.doctor_name ? t.assignedTo(c.doctor_name) : t.awaitingAssignment)}
            </span>
            <div className="queue-card-footer">
              {renderStatusBadge(c.status)}
              <span>{isHw ? t.viewCase : 'View case'} <b aria-hidden="true">↗</b></span>
            </div>
          </button>
        ))}
      </div>
    </>
  );
}
