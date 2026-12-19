import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, type AuditEvent } from '../api';
import { useAuth } from '../auth-context';

export default function AdminAudit() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [events, setEvents] = useState<AuditEvent[]>();
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let active = true;
    api.admin.audit().then(
      data => { if (active) setEvents(data.events); },
      reason => { if (active) setError(reason instanceof Error ? reason.message : 'Could not load the audit log.'); },
    );
    return () => { active = false; };
  }, [revision]);

  return (
    <main className="dash-main clinical-workspace">
      <h1>Case audit log</h1>
      <p>Showing up to 100 recent case events.</p>
      <button className="button" onClick={() => { setError(''); setEvents(undefined); setRevision(value => value + 1); }}>
        Refresh
      </button>{' '}
      <button className="button" onClick={async () => { await logout(); navigate('/login'); }}>Sign out</button>
      {error ? <p role="alert">{error}</p> : !events ? <p role="status">Loading audit events…</p> :
        events.length === 0 ? <p>No case events recorded.</p> : (
          <ul>
            {events.map((event, index) => (
              <li key={`${event.case_id}-${event.created_at}-${index}`}>
                <strong>{event.event_type.replaceAll('_', ' ')}</strong>
                {' · '}{event.case_id}{' · '}{event.actor_id ?? 'System'}{' · '}
                <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time>
              </li>
            ))}
          </ul>
        )}
    </main>
  );
}
