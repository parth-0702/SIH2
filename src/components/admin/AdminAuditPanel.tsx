import { useMemo, useState } from 'react';
import { formatStamp } from './adminConfig';

export type AuditEvent = Record<string, unknown>;

interface AdminAuditPanelProps {
  events: AuditEvent[];
  loading: boolean;
}

export default function AdminAuditPanel({ events, loading }: AdminAuditPanelProps) {
  const [actor, setActor] = useState('');
  const [action, setAction] = useState('');
  const [query, setQuery] = useState('');

  const actions = useMemo(
    () => Array.from(new Set(events.map(e => String(e.action || '')).filter(Boolean))).sort(),
    [events],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return events.filter(event => {
      const actorId = String(event.actor_id ?? event.actor ?? '');
      const act = String(event.action ?? '');
      const target = String(event.target_id ?? event.target ?? '');
      if (actor && !actorId.includes(actor.trim())) return false;
      if (action && act !== action) return false;
      if (q && ![actorId, act, target, String(event.target_type || '')].join(' ').toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [events, actor, action, query]);

  if (loading) {
    return <div className="admin-skeleton" aria-busy="true" aria-label="Loading audit log">
      <div className="admin-skeleton-row" /><div className="admin-skeleton-row" /><div className="admin-skeleton-row" />
    </div>;
  }

  return (
    <div>
      <div className="dash-section-header">
        <div>
          <span className="queue-eyebrow">ADMIN WORKSPACE</span>
          <h1>Audit log</h1>
          <p className="queue-subtitle">Configuration changes recorded for templates and catalog messages.</p>
        </div>
        <span className="queue-role-tag">{filtered.length} shown</span>
      </div>

      <div className="admin-toolbar">
        <label>
          Search
          <input
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="Target, action, actor…"
            aria-label="Search audit events"
          />
        </label>
        <label>
          Actor id
          <input value={actor} onChange={e => setActor(e.target.value)} placeholder="e.g. 99" aria-label="Filter by actor id" />
        </label>
        <label>
          Action
          <select value={action} onChange={e => setAction(e.target.value)} aria-label="Filter by action">
            <option value="">All actions</option>
            {actions.map(item => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
      </div>

      {!filtered.length ? (
        <div className="queue-empty" role="status">
          <span aria-hidden="true">—</span>
          <h2>No audit events match</h2>
          <p>Clear filters or perform a template/catalog change to generate new entries.</p>
          <button type="button" className="button" onClick={() => { setActor(''); setAction(''); setQuery(''); }}>
            Clear filters
          </button>
        </div>
      ) : (
        <div className="admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Actor</th>
                <th scope="col">Action</th>
                <th scope="col">Target</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((event, index) => (
                <tr key={`${String(event.created_at)}-${index}`}>
                  <td>{formatStamp(String(event.created_at || ''))}</td>
                  <td>{event.actor_id != null ? String(event.actor_id) : '—'}</td>
                  <td>
                    <span className="badge badge-sim" title={String(event.action || '')}>
                      {String(event.action || '—')}
                    </span>
                  </td>
                  <td>
                    <div>{String(event.target_type || 'item')}</div>
                    <small style={{ color: '#708391' }}>{String(event.target_id || '—')}</small>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
