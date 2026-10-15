import { useEffect, useMemo, useState } from 'react';
import { api, ApiError, type CareTemplate } from '../../api';
import AdminConfirmDialog from './AdminConfirmDialog';
import {
  FEATURE_KEYS, FEATURE_LABELS, GLUCOSE_CONTEXTS, HIDDEN_TAB_OPTIONS,
  configDiff, configToForm, emptyConfigForm, formToConfig, formatStamp,
  plainFieldError, type ConfigFormState,
} from './adminConfig';

interface AdminTemplatesPanelProps {
  templates: CareTemplate[];
  loading: boolean;
  onChanged: () => Promise<void>;
  onStatus: (message: string) => void;
}

type ConfirmKind = 'activate' | 'validate' | null;

function scopeBadge(scope: string) {
  if (scope === 'global') return 'badge badge-referred';
  if (scope === 'profile') return 'badge badge-forwarded';
  return 'badge badge-sim';
}

function statusBadge(row: CareTemplate) {
  if (row.status === 'active') return 'badge badge-reviewed';
  if (row.status === 'retired') return 'badge badge-current';
  if (row.clinically_validated) return 'badge badge-recommended';
  return 'badge badge-pending';
}

function statusLabel(row: CareTemplate) {
  if (row.status === 'active') return 'Active';
  if (row.status === 'retired') return 'Retired';
  if (row.clinically_validated) return 'Validated';
  return 'Draft';
}

function lifecycleStep(row: CareTemplate | null): 'draft' | 'validated' | 'active' | 'retired' {
  if (!row) return 'draft';
  if (row.status === 'active') return 'active';
  if (row.status === 'retired') return 'retired';
  if (row.clinically_validated) return 'validated';
  return 'draft';
}

export default function AdminTemplatesPanel({ templates, loading, onChanged, onStatus }: AdminTemplatesPanelProps) {
  const [search, setSearch] = useState('');
  const [scopeFilter, setScopeFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [selected, setSelected] = useState<CareTemplate | null>(null);
  const [creating, setCreating] = useState(false);
  const [key, setKey] = useState('');
  const [scope, setScope] = useState('grade');
  const [grade, setGrade] = useState(0);
  const [profileTag, setProfileTag] = useState('');
  const [form, setForm] = useState<ConfigFormState>(emptyConfigForm());
  const [baselineConfig, setBaselineConfig] = useState<Record<string, unknown>>({ schema_version: 1 });
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [advancedJson, setAdvancedJson] = useState('{\n  "schema_version": 1\n}');
  const [jsonMode, setJsonMode] = useState(false);
  const [source, setSource] = useState('');
  const [draftErrors, setDraftErrors] = useState<Record<string, string[]>>({});
  const [saveErrors, setSaveErrors] = useState<Record<string, string[]>>({});
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<ConfirmKind>(null);
  const [previewGrade, setPreviewGrade] = useState(0);
  const [treatment, setTreatment] = useState('unspecified');
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);

  const config = useMemo(() => {
    if (jsonMode) {
      try { return JSON.parse(advancedJson) as Record<string, unknown>; }
      catch { return null; }
    }
    return formToConfig(form);
  }, [form, jsonMode, advancedJson]);

  const fieldErrors = { ...draftErrors, ...saveErrors };
  const errorCount = Object.values(fieldErrors).reduce((n, list) => n + list.length, 0);
  const schemaValid = !!config && errorCount === 0 && Object.keys(draftErrors).length === 0;

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return templates.filter(row => {
      if (scopeFilter !== 'all' && row.scope !== scopeFilter) return false;
      if (statusFilter === 'draft' && !(row.status === 'draft' && !row.clinically_validated)) return false;
      if (statusFilter === 'validated' && !(row.status === 'draft' && row.clinically_validated)) return false;
      if (statusFilter === 'active' && row.status !== 'active') return false;
      if (statusFilter === 'retired' && row.status !== 'retired') return false;
      if (q && ![row.key, row.scope, row.profile_tag ?? '', String(row.grade ?? '')].join(' ').toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [templates, search, scopeFilter, statusFilter]);

  const diffs = useMemo(
    () => (config ? configDiff(baselineConfig, config) : []),
    [baselineConfig, config],
  );

  useEffect(() => {
    if (!creating && !selected) {
      setDraftErrors({});
      return;
    }
    if (!config) {
      setDraftErrors({ config: ['Enter valid JSON in Advanced to preview validation.'] });
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const result = await api.admin.validateDraft({
          key: selected ? selected.key : key,
          scope: selected ? selected.scope : scope,
          grade: (selected ? selected.scope : scope) === 'grade'
            ? (selected ? selected.grade ?? 0 : grade)
            : null,
          profile_tag: (selected ? selected.scope : scope) === 'profile'
            ? (selected ? selected.profile_tag : profileTag)
            : null,
          config,
        });
        setDraftErrors(result.fields);
      } catch {
        setDraftErrors({ config: ['Could not validate this draft. Check your connection and retry.'] });
      }
    }, 400);
    return () => window.clearTimeout(timer);
  }, [config, creating, selected, key, scope, grade, profileTag]);

  const openCreate = () => {
    setSelected(null);
    setCreating(true);
    setKey('');
    setScope('grade');
    setGrade(0);
    setProfileTag('');
    setForm(emptyConfigForm());
    setBaselineConfig({ schema_version: 1 });
    setAdvancedJson('{\n  "schema_version": 1\n}');
    setJsonMode(false);
    setSource('');
    setSaveErrors({});
    setPreview(null);
  };

  const openRow = (row: CareTemplate) => {
    setCreating(false);
    setSelected(row);
    setKey(row.key);
    setScope(row.scope);
    setGrade(row.grade ?? 0);
    setProfileTag(row.profile_tag ?? '');
    setForm(configToForm(row.config || { schema_version: 1 }));
    setBaselineConfig(row.config || { schema_version: 1 });
    setAdvancedJson(JSON.stringify(row.config || { schema_version: 1 }, null, 2));
    setJsonMode(false);
    setSource(row.source || '');
    setSaveErrors({});
    setPreview(null);
  };

  const syncJsonFromForm = () => {
    const next = formToConfig(form);
    setAdvancedJson(JSON.stringify(next, null, 2));
  };

  const applyAdvancedJson = () => {
    try {
      const parsed = JSON.parse(advancedJson) as Record<string, unknown>;
      setForm(configToForm(parsed));
      setJsonMode(false);
      setSaveErrors({});
    } catch {
      setSaveErrors({ config: ['Advanced JSON is not valid. Fix it before applying to the form.'] });
    }
  };

  const runSave = async () => {
    if (!config) {
      setSaveErrors({ config: ['Configuration JSON is invalid.'] });
      return;
    }
    setBusy(true);
    setSaveErrors({});
    onStatus('');
    try {
      const result = selected
        ? await api.admin.revise(selected.key, config)
        : await api.admin.create({
            key,
            scope,
            grade: scope === 'grade' ? grade : null,
            profile_tag: scope === 'profile' ? profileTag : null,
            config,
          });
      await onChanged();
      openRow(result);
      onStatus(selected ? `Saved new draft version of ${result.key}.` : `Created draft ${result.key}.`);
    } catch (error) {
      if (error instanceof ApiError) {
        const body = error.body as { fields?: Record<string, string[]> } | undefined;
        setSaveErrors(body?.fields ?? {});
      }
      onStatus(error instanceof Error ? error.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  };

  const runValidate = async () => {
    if (!selected) return;
    setBusy(true);
    onStatus('');
    try {
      const result = await api.admin.validate(selected.key, selected.version, source);
      await onChanged();
      openRow(result);
      onStatus(`Marked ${result.key} v${result.version} as clinically validated.`);
    } catch (error) {
      if (error instanceof ApiError) {
        const body = error.body as { fields?: Record<string, string[]> } | undefined;
        setSaveErrors(body?.fields ?? {});
      }
      onStatus(error instanceof Error ? error.message : 'Validation failed');
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  };

  const runActivate = async () => {
    if (!selected) return;
    setBusy(true);
    onStatus('');
    try {
      const result = await api.admin.activate(selected.key, selected.version);
      await onChanged();
      openRow(result);
      onStatus(`Activated ${result.key} v${result.version}. Previous active versions for this key were retired.`);
    } catch (error) {
      onStatus(error instanceof Error ? error.message : 'Activation failed');
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  };

  const runPreview = async () => {
    setBusy(true);
    onStatus('');
    try {
      setPreview(await api.admin.preview(previewGrade, treatment));
    } catch (error) {
      onStatus(error instanceof Error ? error.message : 'Preview failed');
    } finally {
      setBusy(false);
    }
  };

  const step = lifecycleStep(selected);
  const canActivate = !!selected
    && selected.status === 'draft'
    && selected.clinically_validated
    && schemaValid
    && !busy;

  if (loading) {
    return <div className="admin-skeleton" aria-busy="true" aria-label="Loading care templates">
      <div className="admin-skeleton-row" /><div className="admin-skeleton-row" /><div className="admin-skeleton-row" />
    </div>;
  }

  return (
    <div>
      <div className="dash-section-header">
        <div>
          <span className="queue-eyebrow">ADMIN WORKSPACE</span>
          <h1>Care templates</h1>
          <p className="queue-subtitle">Versioned care instructions used by doctors and the patient app.</p>
        </div>
        <button type="button" className="button primary" onClick={openCreate}>New template</button>
      </div>

      <div className="admin-toolbar">
        <label>
          Search
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Key, scope, profile…" aria-label="Search templates" />
        </label>
        <label>
          Scope
          <select value={scopeFilter} onChange={e => setScopeFilter(e.target.value)} aria-label="Filter by scope">
            <option value="all">All scopes</option>
            <option value="global">Global</option>
            <option value="grade">Grade</option>
            <option value="profile">Profile</option>
          </select>
        </label>
        <label>
          Status
          <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)} aria-label="Filter by status">
            <option value="all">All statuses</option>
            <option value="draft">Draft</option>
            <option value="validated">Validated</option>
            <option value="active">Active</option>
            <option value="retired">Retired</option>
          </select>
        </label>
      </div>

      {!filtered.length ? (
        <div className="queue-empty" role="status">
          <span aria-hidden="true">+</span>
          <h2>No templates match</h2>
          <p>Adjust filters or create a new care template draft.</p>
          <button type="button" className="button primary" onClick={openCreate}>Create template</button>
        </div>
      ) : (
        <div className="admin-table-wrap">
          <table className="admin-table">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Scope</th>
                <th scope="col">Status</th>
                <th scope="col">Version</th>
                <th scope="col">Last updated</th>
                <th scope="col">Updated by</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(row => {
                const updated = row.validated_at || row.created_at || row.updated_at;
                const by = row.validated_by ?? row.created_by ?? row.updated_by;
                const active = selected?.id === row.id;
                return (
                  <tr key={row.id} className={active ? 'admin-row-selected' : undefined}>
                    <td>
                      <button type="button" className="linkish" onClick={() => openRow(row)}>
                        {row.key}
                      </button>
                    </td>
                    <td>
                      <span className={scopeBadge(row.scope)}>
                        {row.scope}{row.scope === 'grade' && row.grade != null ? ` ${row.grade}` : ''}
                        {row.scope === 'profile' && row.profile_tag ? ` · ${row.profile_tag}` : ''}
                      </span>
                    </td>
                    <td><span className={statusBadge(row)}>{statusLabel(row)}</span></td>
                    <td>v{row.version}</td>
                    <td>{formatStamp(updated)}</td>
                    <td>{by != null ? String(by) : '—'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {(creating || selected) && (
        <section className="admin-editor" aria-labelledby="template-editor-title">
          <div className="dash-section-header" style={{ marginBottom: 12 }}>
            <div>
              <h2 id="template-editor-title">{selected ? `Revise ${selected.key} v${selected.version}` : 'Create template'}</h2>
              <p className="queue-subtitle">
                Saving creates or revises a draft. Active versions stay unchanged until you activate.
              </p>
            </div>
            <button type="button" className="button" onClick={() => { setSelected(null); setCreating(false); }}>Close</button>
          </div>

          <ol className="admin-stepper" aria-label="Template lifecycle">
            <li className={step === 'draft' ? 'active' : 'done'}>
              <strong>Draft</strong>
              Editable configuration
            </li>
            <li className={step === 'validated' ? 'active' : step === 'active' || step === 'retired' ? 'done' : undefined}>
              <strong>Validated</strong>
              Clinical source recorded
            </li>
            <li className={step === 'active' ? 'active' : step === 'retired' ? 'done' : undefined}>
              <strong>Active</strong>
              Used for patients &amp; doctors
            </li>
          </ol>

          {errorCount > 0 && (
            <div className="admin-error-banner" role="alert">
              <strong>{errorCount} validation {errorCount === 1 ? 'issue' : 'issues'} remaining</strong>
              Fix the highlighted fields before activating this version.
            </div>
          )}

          <div className="admin-editor-grid">
            <label className="dash-label">
              Key
              <input value={selected ? selected.key : key} disabled={!!selected} onChange={e => setKey(e.target.value)} aria-invalid={!!fieldErrors.key} />
              {fieldErrors.key && <span className="admin-field-error">{plainFieldError('key', fieldErrors.key)}</span>}
            </label>
            <label className="dash-label">
              Scope
              <select value={selected ? selected.scope : scope} disabled={!!selected} onChange={e => setScope(e.target.value)} aria-invalid={!!fieldErrors.scope}>
                <option value="grade">Grade</option>
                <option value="profile">Profile</option>
                <option value="global">Global</option>
              </select>
              {fieldErrors.scope && <span className="admin-field-error">{plainFieldError('scope', fieldErrors.scope)}</span>}
            </label>
            {(selected ? selected.scope : scope) === 'grade' && (
              <label className="dash-label">
                Doctor grade
                <select value={selected ? selected.grade ?? 0 : grade} disabled={!!selected} onChange={e => setGrade(Number(e.target.value))}>
                  {[0, 1, 2, 3, 4].map(n => <option key={n} value={n}>{n}</option>)}
                </select>
                {fieldErrors.grade && <span className="admin-field-error">{plainFieldError('grade', fieldErrors.grade)}</span>}
              </label>
            )}
            {(selected ? selected.scope : scope) === 'profile' && (
              <label className="dash-label">
                Profile tag
                <input value={selected ? selected.profile_tag ?? '' : profileTag} disabled={!!selected} onChange={e => setProfileTag(e.target.value)} />
                {fieldErrors.profile_tag && <span className="admin-field-error">{plainFieldError('profile_tag', fieldErrors.profile_tag)}</span>}
              </label>
            )}
          </div>

          <fieldset className="admin-fieldset">
            <legend>Care features</legend>
            <div className="admin-check-grid">
              {FEATURE_KEYS.map(feature => (
                <label key={feature} className="admin-check">
                  <input
                    type="checkbox"
                    checked={form.features[feature]}
                    disabled={jsonMode}
                    onChange={e => setForm(f => ({ ...f, features: { ...f.features, [feature]: e.target.checked } }))}
                  />
                  {FEATURE_LABELS[feature]}
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset className="admin-fieldset">
            <legend>Exercise clearance</legend>
            <label className="admin-check">
              <input
                type="checkbox"
                checked={form.exerciseEnabled}
                disabled={jsonMode}
                onChange={e => setForm(f => ({ ...f, exerciseEnabled: e.target.checked }))}
              />
              Include exercise block (requires doctor clearance)
            </label>
            <div className="admin-editor-grid" style={{ marginTop: 12 }}>
              <label className="dash-label span-2">
                Allowed activities (comma-separated)
                <input
                  value={form.allowedActivities}
                  disabled={jsonMode || !form.exerciseEnabled}
                  onChange={e => setForm(f => ({ ...f, allowedActivities: e.target.value }))}
                  placeholder="chair_stands, walking"
                />
              </label>
              <label className="dash-label">
                Max session seconds
                <input
                  type="number"
                  min={1}
                  max={7200}
                  value={form.maxSessionSeconds}
                  disabled={jsonMode || !form.exerciseEnabled}
                  onChange={e => setForm(f => ({ ...f, maxSessionSeconds: e.target.value }))}
                />
              </label>
            </div>
            {fieldErrors.exercise && <span className="admin-field-error">{plainFieldError('exercise', fieldErrors.exercise)}</span>}
          </fieldset>

          <fieldset className="admin-fieldset">
            <legend>Follow-up</legend>
            <div className="admin-editor-grid">
              <label className="dash-label">
                Interval (days)
                <input type="number" min={1} max={730} value={form.followUpIntervalDays} disabled={jsonMode}
                  onChange={e => setForm(f => ({ ...f, followUpIntervalDays: e.target.value }))} />
              </label>
              <label className="dash-label">
                Reminder lead days (comma-separated)
                <input value={form.reminderLeadDays} disabled={jsonMode}
                  onChange={e => setForm(f => ({ ...f, reminderLeadDays: e.target.value }))} placeholder="7, 3, 1" />
              </label>
              <label className="dash-label">
                Overdue escalation (days)
                <input type="number" min={1} max={365} value={form.overdueEscalationDays} disabled={jsonMode}
                  onChange={e => setForm(f => ({ ...f, overdueEscalationDays: e.target.value }))} />
              </label>
            </div>
          </fieldset>

          <fieldset className="admin-fieldset">
            <legend>Monitoring &amp; alerts</legend>
            <div className="admin-editor-grid">
              <label className="dash-label">
                Glucose checks per day
                <input type="number" min={0} max={12} value={form.glucosePerDay} disabled={jsonMode}
                  onChange={e => setForm(f => ({ ...f, glucosePerDay: e.target.value }))} />
              </label>
              <label className="dash-label">
                Urgency level
                <select value={form.urgencyLevel} disabled={jsonMode}
                  onChange={e => setForm(f => ({ ...f, urgencyLevel: e.target.value as ConfigFormState['urgencyLevel'] }))}>
                  <option value="">Not set</option>
                  <option value="routine">Routine</option>
                  <option value="elevated">Elevated</option>
                  <option value="urgent">Urgent</option>
                </select>
              </label>
              <label className="dash-label span-2">
                Glucose contexts
                <div className="admin-check-grid" style={{ marginTop: 8 }}>
                  {GLUCOSE_CONTEXTS.map(ctx => (
                    <label key={ctx} className="admin-check">
                      <input
                        type="checkbox"
                        checked={form.glucoseContexts.includes(ctx)}
                        disabled={jsonMode}
                        onChange={e => setForm(f => ({
                          ...f,
                          glucoseContexts: e.target.checked
                            ? [...f.glucoseContexts, ctx]
                            : f.glucoseContexts.filter(item => item !== ctx),
                        }))}
                      />
                      {ctx}
                    </label>
                  ))}
                </div>
              </label>
              <label className="dash-label">
                HbA1c interval (days)
                <input type="number" min={1} max={730} value={form.hba1cIntervalDays} disabled={jsonMode}
                  onChange={e => setForm(f => ({ ...f, hba1cIntervalDays: e.target.value }))} />
              </label>
              <label className="dash-label">
                Banner key
                <input value={form.bannerKey} disabled={jsonMode}
                  onChange={e => setForm(f => ({ ...f, bannerKey: e.target.value }))} />
              </label>
            </div>
          </fieldset>

          <fieldset className="admin-fieldset">
            <legend>Patient UI tabs</legend>
            <div className="admin-editor-grid">
              <label className="dash-label span-2">
                Tab order (comma-separated)
                <input value={form.tabOrder} disabled={jsonMode}
                  onChange={e => setForm(f => ({ ...f, tabOrder: e.target.value }))}
                  placeholder="home,eyes,records,activity,profile" />
              </label>
              <label className="dash-label span-2">
                Hidden tabs
                <div className="admin-check-grid" style={{ marginTop: 8 }}>
                  {HIDDEN_TAB_OPTIONS.map(tab => (
                    <label key={tab} className="admin-check">
                      <input
                        type="checkbox"
                        checked={form.hiddenTabs.includes(tab)}
                        disabled={jsonMode}
                        onChange={e => setForm(f => ({
                          ...f,
                          hiddenTabs: e.target.checked
                            ? [...f.hiddenTabs, tab]
                            : f.hiddenTabs.filter(item => item !== tab),
                        }))}
                      />
                      {tab}
                    </label>
                  ))}
                </div>
              </label>
            </div>
          </fieldset>

          {diffs.length > 0 && (
            <div className="admin-diff" aria-live="polite">
              <table>
                <thead>
                  <tr><th scope="col">Field</th><th scope="col">Before</th><th scope="col">After</th></tr>
                </thead>
                <tbody>
                  {diffs.map(row => (
                    <tr key={row.path}>
                      <td>{row.path}</td>
                      <td className="before">{row.before}</td>
                      <td className="after">{row.after}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <details
            className="admin-advanced"
            open={advancedOpen}
            onToggle={e => {
              const open = (e.target as HTMLDetailsElement).open;
              setAdvancedOpen(open);
              if (open && !jsonMode) syncJsonFromForm();
            }}
          >
            <summary>Advanced · raw configuration JSON</summary>
            <p className="queue-subtitle">Read-only preview of the form output. Enable edit mode only if you need schema fields not shown above.</p>
            <label className="admin-check">
              <input type="checkbox" checked={jsonMode} onChange={e => {
                if (e.target.checked) syncJsonFromForm();
                setJsonMode(e.target.checked);
              }} />
              Edit JSON directly (disables form fields)
            </label>
            <textarea
              value={advancedJson}
              readOnly={!jsonMode}
              onChange={e => setAdvancedJson(e.target.value)}
              aria-label="Configuration JSON"
            />
            {jsonMode && (
              <div className="modal-actions">
                <button type="button" className="button" onClick={applyAdvancedJson}>Apply JSON to form</button>
              </div>
            )}
            {fieldErrors.config && <span className="admin-field-error">{plainFieldError('config', fieldErrors.config)}</span>}
          </details>

          <div className="modal-actions">
            <button type="button" className="button primary" disabled={busy || !config || (!selected && !key.trim())} onClick={runSave}>
              {busy ? 'Saving…' : 'Save draft'}
            </button>
          </div>

          {selected && (
            <div className="review-form" style={{ marginTop: 22 }}>
              <label className="dash-label">
                Clinical validation source
                <input value={source} onChange={e => setSource(e.target.value)} aria-invalid={!!fieldErrors.source} />
                {fieldErrors.source && <span className="admin-field-error">{plainFieldError('source', fieldErrors.source)}</span>}
              </label>
              <div className="modal-actions">
                <button
                  type="button"
                  className="button"
                  disabled={busy || !source.trim() || selected.status !== 'draft'}
                  onClick={() => setConfirm('validate')}
                >
                  Mark validated
                </button>
                <button
                  type="button"
                  className="button primary"
                  disabled={!canActivate}
                  title={!selected.clinically_validated ? 'Validate this draft before activating' : !schemaValid ? 'Fix validation issues first' : undefined}
                  onClick={() => setConfirm('activate')}
                >
                  Activate version
                </button>
              </div>
              <p className="queue-subtitle" style={{ marginTop: 10 }}>
                Deactivate is not available as a separate API action. Activating a newer draft retires the currently active version for this key.
              </p>
            </div>
          )}
        </section>
      )}

      <section className="admin-editor" style={{ marginTop: 22 }} aria-labelledby="preview-title">
        <h2 id="preview-title">Preview resolved configuration</h2>
        <p className="queue-subtitle">Sample merge of active global, grade, and profile templates.</p>
        <div className="admin-editor-grid">
          <label className="dash-label">
            Doctor grade
            <select value={previewGrade} onChange={e => setPreviewGrade(Number(e.target.value))}>
              {[0, 1, 2, 3, 4].map(n => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <label className="dash-label">
            Treatment profile
            <select value={treatment} onChange={e => setTreatment(e.target.value)}>
              {['unspecified', 'insulin', 'oral', 'diet_only'].map(x => <option key={x} value={x}>{x}</option>)}
            </select>
          </label>
        </div>
        <div className="modal-actions">
          <button type="button" className="button" onClick={runPreview} disabled={busy}>Preview</button>
        </div>
        {preview && (
          <div className="admin-preview-box">
            <dl>
              {Object.entries(preview).slice(0, 24).map(([k, v]) => (
                <div key={k} style={{ display: 'contents' }}>
                  <dt>{k}</dt>
                  <dd>{typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}
      </section>

      {confirm === 'validate' && selected && (
        <AdminConfirmDialog
          title="Mark template validated?"
          body={`This records a clinical validation source for ${selected.key} v${selected.version}. Patients still will not receive this version until it is activated.`}
          confirmLabel="Mark validated"
          busy={busy}
          onCancel={() => setConfirm(null)}
          onConfirm={runValidate}
        />
      )}
      {confirm === 'activate' && selected && (
        <AdminConfirmDialog
          title="Activate this template version?"
          body={`Activating ${selected.key} v${selected.version} makes it the live care configuration for matching patients and doctor suggestions. Any previously active version of this key will be retired. Doctors keep independent clinical judgment; patients only see doctor-approved plans.`}
          confirmLabel="Activate version"
          busy={busy}
          onCancel={() => setConfirm(null)}
          onConfirm={runActivate}
        />
      )}
    </div>
  );
}
