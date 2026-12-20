import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, type AdminOperations, type AuditEvent, type StaffRole } from '../api';
import { useAuth } from '../auth-context';
import { CreateStaffDialog } from '../components/CreateStaffDialog';
import './AdminAudit.css';

const sections = ['Case audit log', 'Staff access', 'Referral directory'] as const;
const message = (reason: unknown) => reason instanceof Error ? reason.message : 'Request failed. Please retry.';

export default function AdminAudit() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [events, setEvents] = useState<AuditEvent[]>();
  const [operations, setOperations] = useState<AdminOperations>();
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [section, setSection] = useState<string>(sections[0]);
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState('');
  const [newStaffRole, setNewStaffRole] = useState<StaffRole>();

  useEffect(() => {
    let active = true;
    function failed(reason: unknown) { if (active) setError(message(reason)); }
    api.admin.audit().then(data => { if (active) setEvents(data.events); }, failed);
    api.admin.operations().then(data => { if (active) setOperations(data); }, failed);
    return () => { active = false; };
  }, [revision]);

  function refresh() {
    setError('');
    setEvents(undefined);
    setOperations(undefined);
    setRevision(value => value + 1);
  }

  async function change(prompt: string, action: () => Promise<unknown>, confirmation: string) {
    if (!window.confirm(prompt)) return;
    setBusy(true);
    setNotice('');
    try {
      await action();
      setNotice(confirmation);
      refresh();
    } catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }

  const matches = (value: string) => value.toLowerCase().includes(query.trim().toLowerCase());
  const filtered = events?.filter(e => (!kind || e.event_type === kind)
    && matches([e.case_id, e.actor_id ?? 'System', e.event_type.replaceAll('_', ' ')].join(' ')));
  const staff = operations?.staff.filter(s => matches([s.name, s.username, s.role.replace('_', ' ')].join(' ')));
  const facilities = operations?.facilities.filter(f => matches(f.name + ' ' + f.area));
  const templates = operations?.templates;

  return (
    <div className="admin-shell"><main className="admin-ops">
      <header><div><small>NETRA-SCREEN / ADMIN</small><h1>Operations</h1></div>
        <button disabled={busy} onClick={() => { setNotice(''); refresh(); }}>Refresh</button>
        <button onClick={async () => { await logout(); navigate('/login'); }}>Sign out</button>
      </header>
      <dl>
        <div><dt>Recent events</dt><dd>{events?.length ?? '…'}</dd></div>
        <div><dt>Cases in log</dt><dd>{events ? new Set(events.map(e => e.case_id)).size : '…'}</dd></div>
        <div><dt>Staff accounts</dt><dd>{operations?.staff.length ?? '…'}</dd></div>
        <div><dt>Sites in routing</dt><dd>{operations?.facilities.filter(f => f.active).length ?? '…'}</dd></div>
      </dl>
      {templates && <p>Approved templates · {templates.approved} of {templates.total}
        {templates.demo && ' · Demo dates enabled for this workspace only'}</p>}
      <nav aria-label="Administration">{sections.map(label =>
        <button key={label} aria-pressed={label === section} onClick={() => {
          setSection(label); setQuery(''); setKind(''); setNotice('');
        }}>{label}</button>)}</nav>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      <section>
        <div className="admin-section-heading">
          <h2>{section}</h2>
          {section === sections[1] && <div className="admin-staff-actions">
            <button className="admin-primary" onClick={() => setNewStaffRole('doctor')}>Add doctor</button>
            <button className="admin-primary" onClick={() => setNewStaffRole('health_worker')}>Add health worker</button>
          </div>}
        </div>
        <p>{section === sections[0] ? 'Up to 100 recent events. Patient names and clinical notes are omitted.'
          : section === sections[1] ? 'Create staff accounts and manage active sessions.'
          : 'Changes apply to new referrals. Confirm availability with the hospital before travel.'}</p>
        <div className="admin-filters">
          <input type="search" aria-label="Search" placeholder={section === sections[0] ? 'Case ID, actor ID or event' :
            section === sections[1] ? 'Name, username or role' : 'Hospital or area'} value={query} onChange={e => setQuery(e.target.value)} />
          {section === sections[0] && <select aria-label="Event type" value={kind} onChange={e => setKind(e.target.value)}>
            <option value="">All events</option>
            {[...new Set(events?.map(e => e.event_type))].sort().map(type =>
              <option key={type} value={type}>{type.replaceAll('_', ' ')}</option>)}
          </select>}
        </div>
        {section === sections[0] ? <ul>{filtered?.map((event, index) => (
          <li key={index}>
            <div><strong>{event.event_type.replaceAll('_', ' ')}</strong><small>{event.case_id}</small></div>
            <span>{event.actor_id == null ? 'System' : 'Actor ' + event.actor_id}</span>
            <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time>
          </li>
        ))}</ul> : section === sections[1] ? <ul>{staff?.map(s =>
          <li key={s.id}><div><strong>{s.name}</strong><small>{s.username} · {s.role.replace('_', ' ')}</small></div>
            <button disabled={busy} onClick={() => change('End all sessions for ' + s.username + '?',
              () => api.admin.signOutStaff(s.id), 'Ended sessions for ' + s.username)}>End sessions</button>
          </li>)}</ul> : <ul>{facilities?.map(f =>
          <li key={f.osm}><div><strong>{f.name}</strong><small>{f.area} · {f.active ? 'Included' : 'Excluded'}</small></div>
            <button disabled={busy} onClick={() => change((f.active ? 'Exclude ' : 'Include ') + f.name + ' for future referrals?',
              () => api.admin.setRouting(f.osm, !f.active), 'Updated routing for ' + f.name)}>
              {f.active ? 'Exclude' : 'Include'}</button>
          </li>)}</ul>}
        {!(section === sections[0] ? filtered : section === sections[1] ? staff : facilities)?.length &&
          <p>{(section === sections[0] ? events : operations) ? 'No matching records.' : !error && 'Loading…'}</p>}
        {section === sections[2] && <p>Directory data © OpenStreetMap contributors · <a href="https://www.openstreetmap.org/copyright">ODbL</a></p>}
      </section>
      {newStaffRole && <CreateStaffDialog role={newStaffRole} onClose={() => setNewStaffRole(undefined)}
        onCreated={name => { setNotice(`${name} was added.`); setQuery(''); refresh(); }} />}
    </main></div>
  );
}
