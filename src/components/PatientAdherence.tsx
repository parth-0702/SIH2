import { useState } from 'react';
import { api, type Case, type PatientAdherence as Adherence } from '../api';

const METRIC_KINDS = [
  { key: 'exercise', label: 'Exercise' },
  { key: 'glucose', label: 'Glucose' },
  { key: 'hba1c', label: 'HbA1c' },
  { key: 'steps', label: 'Steps' },
] as const;

export type MetricKey = (typeof METRIC_KINDS)[number]['key'];

/** Compact stamp for table cells (nowrap-friendly). */
function formatStampCompact(value?: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

function formatStamp(value?: string | null): string {
  if (!value) return 'none';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function formatDateOnly(value?: string | null): string {
  if (!value) return 'No entries';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(date);
}

function entryValue(row: Record<string, unknown>): string {
  if (row.value != null) return String(row.value);
  if (row.repetitions != null) return `${row.repetitions} reps`;
  if (row.count != null) return String(row.count);
  if (row.steps != null) return String(row.steps);
  if (row.activity != null) return String(row.activity);
  if (row.duration_seconds != null) return `${row.duration_seconds}s`;
  return '—';
}

function stepCount(row?: Record<string, unknown>): string {
  const count = row?.count ?? row?.steps;
  return typeof count === 'number' && Number.isFinite(count) ? count.toLocaleString('en-IN') : '—';
}

function entryUnit(row: Record<string, unknown>): string {
  if (typeof row.unit === 'string' && row.unit) return row.unit;
  if (row.repetitions != null) return 'reps';
  if (row.count != null || row.steps != null) return 'steps';
  return '—';
}

function entryNotes(row: Record<string, unknown>): string {
  const parts: string[] = [];
  if (typeof row.context === 'string' && row.context) parts.push(row.context);
  if (typeof row.lab === 'string' && row.lab) parts.push(`lab: ${row.lab}`);
  if (typeof row.movement === 'string' && row.movement) parts.push(row.movement);
  if (row.source === 'health_connect') parts.push('Health Connect');
  else if (row.source === 'manual') parts.push('Manual entry');
  else if (typeof row.source === 'string' && row.source) parts.push(`source: ${row.source}`);
  if (typeof row.note === 'string' && row.note) parts.push(row.note);
  if (Array.isArray(row.items) && row.items.length) parts.push(row.items.map(String).join(', '));
  return parts.length ? parts.join(' · ') : '—';
}

/** Presentational surface used by the container and by static markup tests. */
export function PatientAdherenceView({
  cases,
  selectedPatient,
  summary,
  error,
  loading,
  expandedKey,
  onSelectPatient,
  onToggleExpand,
}: {
  cases: Case[];
  selectedPatient: string;
  summary: Adherence | null;
  error: string;
  loading: boolean;
  /** Single open metric, or null when all cards are collapsed (default). */
  expandedKey: MetricKey | null;
  onSelectPatient: (patientId: string) => void;
  onToggleExpand: (key: MetricKey) => void;
}) {
  const linked = cases.filter(c => c.patient_id);

  const metricRows = (key: MetricKey) =>
    (summary?.patient_entered_observations?.[key] ?? []) as Array<Record<string, unknown>>;

  const allEmpty = summary
    ? METRIC_KINDS.every(({ key }) => metricRows(key).length === 0)
    : false;

  const openKind = expandedKey ? METRIC_KINDS.find(m => m.key === expandedKey) : undefined;
  const openRows = expandedKey ? metricRows(expandedKey) : [];

  return (
    <section className="dash-section adherence-page">
      <div className="dash-section-header adherence-header">
        <div>
          <span className="queue-eyebrow">CLINICAL WORKSPACE</span>
          <h1>Patient adherence</h1>
          <p className="queue-subtitle">
            Patient app records from the last 7 days. These entries are separate from the doctor&apos;s plan.
          </p>
        </div>
        <label className="dash-label adherence-patient-select">
          Linked patient
          <select
            value={selectedPatient}
            aria-label="Linked patient"
            onChange={e => onSelectPatient(e.target.value)}
          >
            <option value="">Choose a patient</option>
            {linked.map(c => (
              <option key={c.id} value={c.patient_id!}>
                {c.patient_name} · {c.id.slice(0, 8)}
              </option>
            ))}
          </select>
        </label>
      </div>

      {linked.length === 0 && (
        <div className="queue-empty" role="status">
          <h2>No linked patients</h2>
          <p>No linked patients in your case queue yet. Patients appear here after a reviewed case is linked to a patient account.</p>
        </div>
      )}

      {error && <p className="dash-error" role="alert">{error}</p>}
      {loading && <p className="adherence-loading" role="status">Loading patient summary…</p>}

      {summary && !loading && (
        <>
          <div className="adherence-status-strip" aria-label="Patient status">
            <span className="badge badge-current adherence-chip">
              Account · {summary.activation_state === 'activated' ? 'Activated' : 'Not activated'}
            </span>
            <span className="badge badge-current adherence-chip">
              Last entry sync · {summary.last_sync_at ? formatStamp(summary.last_sync_at) : 'none'}
            </span>
            <span className="badge badge-current adherence-chip">
              Doctor grade · {summary.doctor_decision.final_grade ?? 'not recorded'}
            </span>
            <span className="badge badge-current adherence-chip">
              Plan version · {summary.doctor_decision.plan_version ?? 'none'}
            </span>
            <span className="badge badge-current adherence-chip">
              Follow-up · {summary.doctor_decision.follow_up_date || 'Not set'}
            </span>
          </div>

          {allEmpty && (
            <div className="dash-alert adherence-empty-banner" role="status">
              No patient entries in the last 7 days
            </div>
          )}

          <div className="queue-metrics adherence-card-grid">
            {METRIC_KINDS.map(({ key, label }) => {
              const rows = metricRows(key);
              const count = rows.length;
              const open = expandedKey === key;
              const lastAt = rows[0]?.recorded_at;
              return (
                <article key={key} className={`queue-metric adherence-card${open ? ' adherence-card-open' : ''}`}>
                  <div className="adherence-card-top">
                    <span className="adherence-card-label">{label}</span>
                    <span className={`badge ${count ? 'badge-reviewed' : 'badge-current'}`}>
                      {count ? 'Has entries' : 'No data'}
                    </span>
                  </div>
                  <strong className="adherence-card-count">{key === 'steps' ? stepCount(rows[0]) : count}</strong>
                  <small className="adherence-card-last">
                    {count ? `${key === 'steps' ? 'Latest step count' : 'Last entry'} · ${formatDateOnly(String(lastAt ?? ''))}` : 'No entries'}
                  </small>
                  <button
                    type="button"
                    className="button adherence-view-btn"
                    aria-expanded={open}
                    aria-controls="adherence-entries-panel"
                    id={`adherence-toggle-${key}`}
                    onClick={() => onToggleExpand(key)}
                  >
                    {open ? 'Hide entries' : 'View entries'}
                  </button>
                </article>
              );
            })}
          </div>

          {openKind && (
            <div
              className="adherence-entries-panel"
              id="adherence-entries-panel"
              role="region"
              aria-labelledby={`adherence-toggle-${openKind.key}`}
            >
              <div className="adherence-panel-heading">
                <h2>{openKind.label} entries</h2>
                <p className="queue-subtitle">Last 7 days · {openKind.key === 'steps' ? 'Health Connect and manual entries' : 'patient-entered observations'}</p>
              </div>
              {openRows.length === 0 ? (
                <p className="adherence-panel-empty">No entries in the last 7 days.</p>
              ) : (
                <div className="admin-table-wrap adherence-table-wrap">
                  <table className="admin-table adherence-table">
                    <thead>
                      <tr>
                        <th scope="col">Date / time</th>
                        <th scope="col">Value</th>
                        <th scope="col">Unit</th>
                        <th scope="col">Notes</th>
                      </tr>
                    </thead>
                    <tbody>
                      {openRows.map((row, i) => (
                        <tr key={String(row.id ?? `${openKind.key}-${i}`)}>
                          <td className="adherence-td-datetime">{formatStampCompact(String(row.recorded_at ?? ''))}</td>
                          <td>{openKind.key === 'steps' ? stepCount(row) : entryValue(row)}</td>
                          <td>{openKind.key === 'steps' ? 'steps' : entryUnit(row)}</td>
                          <td className="adherence-td-notes">{entryNotes(row)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}

export default function PatientAdherence({
  cases,
  role = 'doctor',
}: {
  cases: Case[];
  role?: 'doctor' | 'health_worker';
}) {
  const [summary, setSummary] = useState<Adherence | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [selectedPatient, setSelectedPatient] = useState('');
  const [expandedKey, setExpandedKey] = useState<MetricKey | null>(null);

  const loadSummary = async (patientId: string) => {
    setSummary(null);
    setError('');
    setExpandedKey(null);
    setSelectedPatient(patientId);
    if (!patientId) return;
    setLoading(true);
    try {
      const data = role === 'doctor'
        ? await api.doc.patientSummary(patientId)
        : await api.hw.patientSummary(patientId);
      setSummary(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load summary');
    } finally {
      setLoading(false);
    }
  };

  return (
    <PatientAdherenceView
      cases={cases}
      selectedPatient={selectedPatient}
      summary={summary}
      error={error}
      loading={loading}
      expandedKey={expandedKey}
      onSelectPatient={patientId => { void loadSummary(patientId); }}
      onToggleExpand={key => setExpandedKey(prev => (prev === key ? null : key))}
    />
  );
}
