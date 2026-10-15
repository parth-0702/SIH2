import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, type CareTemplate } from '../api';
import { useAuth } from '../auth-context';
import { Brand } from '../components/Brand';
import { WorkspaceIcon } from '../components/WorkspaceIcon';
import AdminAuditPanel from '../components/admin/AdminAuditPanel';
import AdminCatalogPanel, { type CatalogMessage } from '../components/admin/AdminCatalogPanel';
import AdminTemplatesPanel from '../components/admin/AdminTemplatesPanel';

type Section = 'templates' | 'catalog' | 'audit';

export default function Admin() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [section, setSection] = useState<Section>('templates');
  const [templates, setTemplates] = useState<CareTemplate[]>([]);
  const [catalog, setCatalog] = useState<CatalogMessage[]>([]);
  const [audit, setAudit] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [status, setStatus] = useState('');
  const [signingOut, setSigningOut] = useState(false);

  const load = useCallback(async () => {
    setLoadError('');
    const [rows, events, words] = await Promise.all([
      api.admin.templates(),
      api.admin.audit(),
      api.admin.catalog(),
    ]);
    setTemplates(rows.templates);
    setAudit(events.events);
    setCatalog(words.messages);
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      await load();
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : 'Could not load admin configuration');
    } finally {
      setLoading(false);
    }
  }, [load]);

  useEffect(() => { void refresh(); }, [refresh]);

  const pendingCatalog = useMemo(() => {
    const latest = new Map<string, CatalogMessage>();
    for (const row of catalog) {
      const id = `${row.language}:${row.key}`;
      const prev = latest.get(id);
      if (!prev || row.version >= prev.version) latest.set(id, row);
    }
    return Array.from(latest.values()).filter(row => row.needs_review).length;
  }, [catalog]);

  const handleLogout = async () => {
    setSigningOut(true);
    await logout();
    navigate('/login');
  };

  return (
    <div className="dash-root clinical-workspace admin-workspace">
      <aside className="dash-sidebar">
        <Link to="/" className="brand dash-brand">
          <Brand />
        </Link>
        <div className="dash-user">
          <div className="dash-user-avatar">{(user?.name || 'A').charAt(0)}</div>
          <div>
            <strong>{user?.name || 'Administrator'}</strong>
            <small>{user?.place_name || 'Platform operations'}</small>
          </div>
        </div>
        <nav className="dash-nav" aria-label="Admin navigation">
          <button
            type="button"
            className={section === 'templates' ? 'active' : undefined}
            aria-current={section === 'templates' ? 'page' : undefined}
            title="Draft, validate, and activate care-plan template versions"
            onClick={() => setSection('templates')}
          >
            <WorkspaceIcon name="cases" />
            <span className="admin-nav-copy">
              <strong>Care templates</strong>
              <small>Draft, validate &amp; activate plan configs</small>
            </span>
          </button>
          <button
            type="button"
            className={section === 'catalog' ? 'active' : undefined}
            aria-current={section === 'catalog' ? 'page' : undefined}
            title="Review and approve localized patient message text"
            onClick={() => setSection('catalog')}
          >
            <WorkspaceIcon name="patient" />
            <span className="admin-nav-copy">
              <strong>Message catalog</strong>
              <small>Approve patient-facing translations</small>
            </span>
            {pendingCatalog > 0 && <span className="admin-nav-badge" aria-label={`${pendingCatalog} pending`}>{pendingCatalog}</span>}
          </button>
          <button
            type="button"
            className={section === 'audit' ? 'active' : undefined}
            aria-current={section === 'audit' ? 'page' : undefined}
            title="Read-only history of configuration changes"
            onClick={() => setSection('audit')}
          >
            <WorkspaceIcon name="routing" />
            <span className="admin-nav-copy">
              <strong>Audit log</strong>
              <small>Who changed templates &amp; catalog</small>
            </span>
          </button>
        </nav>
        <div className="dash-pending-count">
          <span className="dash-pending-num">{loading ? '—' : templates.filter(t => t.status === 'draft').length}</span>
          <span>draft template versions</span>
        </div>
        <div className="dash-sidebar-footer">
          <p className="dash-disclaimer">Configuration changes affect patient guidance after activation. Clinical decisions remain with doctors.</p>
          <button className="dash-logout" onClick={handleLogout} disabled={signingOut}>
            {signingOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </aside>

      <main className="dash-main">
        <p className="dash-alert" role="note" style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap', justifyContent: 'space-between' }}>
          <span>Admin configuration · Templates and catalog text must be validated before patients rely on them.</span>
          <button type="button" className="button" onClick={() => void refresh()} disabled={loading}>
            {loading ? 'Refreshing…' : 'Refresh data'}
          </button>
        </p>
        {loadError && (
          <div className="dash-error" role="alert" style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
            <span>{loadError}</span>
            <button type="button" className="button" onClick={() => void refresh()}>Retry</button>
          </div>
        )}
        {status && (
          <div className="dash-alert dash-alert-success forward-arrival-alert" role="status">
            <span>{status}</span>
            <button type="button" className="button" onClick={() => setStatus('')}>Dismiss</button>
          </div>
        )}

        {section === 'templates' && (
          <AdminTemplatesPanel
            templates={templates}
            loading={loading}
            onChanged={load}
            onStatus={setStatus}
          />
        )}
        {section === 'catalog' && (
          <AdminCatalogPanel
            messages={catalog}
            loading={loading}
            onChanged={load}
            onStatus={setStatus}
          />
        )}
        {section === 'audit' && (
          <AdminAuditPanel events={audit} loading={loading} />
        )}
      </main>
    </div>
  );
}
