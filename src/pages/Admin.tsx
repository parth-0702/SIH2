import {useEffect, useState} from 'react';
import {useNavigate} from 'react-router-dom';
import {api, ApiError, type CareTemplate} from '../api';
import {useAuth} from '../auth-context';

export default function Admin() {
  const {logout} = useAuth();
  const navigate = useNavigate();
  const [templates, setTemplates] = useState<CareTemplate[]>([]);
  const [selected, setSelected] = useState<CareTemplate | null>(null);
  const [key, setKey] = useState('');
  const [scope, setScope] = useState('grade');
  const [grade, setGrade] = useState(0);
  const [profileTag, setProfileTag] = useState('');
  const [json, setJson] = useState('{"schema_version":1}');
  const [source, setSource] = useState('');
  const [errors, setErrors] = useState<Record<string, string[]>>({});
  const [draftErrors, setDraftErrors] = useState<Record<string, string[]>>({});
  const [message, setMessage] = useState('');
  const [audit, setAudit] = useState<Record<string, unknown>[]>([]);
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);
  const [treatment, setTreatment] = useState('unspecified');
  const [catalog, setCatalog] = useState<Array<{language: string; key: string; version: number; text: string; needs_review: boolean}>>([]);
  const [language, setLanguage] = useState('en');
  const [messageKey, setMessageKey] = useState('');
  const [messageText, setMessageText] = useState('');
  const [messageSource, setMessageSource] = useState('');
  const [needsReview, setNeedsReview] = useState(true);
  const load = async () => {
    const [rows, events, words] = await Promise.all([api.admin.templates(), api.admin.audit(), api.admin.catalog()]);
    setTemplates(rows.templates); setAudit(events.events); setCatalog(words.messages);
  };
  useEffect(() => { load().catch(e => setMessage(String(e))); }, []);
  useEffect(() => {
    const timer = window.setTimeout(async () => {
      try {
        const result = await api.admin.validateDraft({key, scope,
          grade: scope === 'grade' ? grade : null, profile_tag: scope === 'profile' ? profileTag : null,
          config: JSON.parse(json) as Record<string, unknown>});
        setDraftErrors(result.fields);
      } catch { setDraftErrors({config: ['Enter valid JSON to preview validation.']}); }
    }, 500);
    return () => window.clearTimeout(timer);
  }, [key, scope, grade, profileTag, json]);
  const run = async (work: () => Promise<unknown>) => {
    setErrors({}); setMessage('');
    try { const result = await work();
      if (result && typeof result === 'object' && 'config' in result && 'version' in result) setSelected(result as CareTemplate);
      await load(); setMessage('Saved.'); }
    catch (error) {
      if (error instanceof ApiError) {
        const body = error.body as {fields?: Record<string, string[]>} | undefined;
        setErrors(body?.fields ?? {});
      }
      setMessage(error instanceof Error ? error.message : 'Request failed');
    }
  };
  const parseConfig = () => JSON.parse(json) as Record<string, unknown>;
  return <div className="dash-root clinical-workspace"><main className="dash-main" style={{maxWidth: 1100, margin: 'auto'}}>
    <div className="dash-section-header"><div><h1>Care configuration</h1><p>Manage versions and inspect the patient view.</p></div>
      <button className="button" onClick={async () => {await logout(); navigate('/login');}}>Sign out</button></div>
    {message && <p role="alert" className="dash-alert">{message}</p>}
    <section className="dash-section"><h2>Templates and versions</h2>
      {templates.map(row => <button key={row.id} className="button" style={{margin: 4}} onClick={() => {
        setSelected(row); setKey(row.key); setScope(row.scope); setGrade(row.grade ?? 0);
        setProfileTag(row.profile_tag ?? ''); setJson(JSON.stringify(row.config, null, 2)); setSource(row.source ?? '');
      }}>{row.key} · v{row.version} · {row.status}{row.clinically_validated ? ' · validated' : ' · pending validation'}</button>)}
    </section>
    <section className="dash-section"><h2>{selected ? `Revise ${selected.key} v${selected.version}` : 'Create template'}</h2>
      <p>Editing saves a new draft version. Existing active versions remain unchanged until activation.</p>
      <div className="review-form">
        <label className="dash-label">Key<input value={key} disabled={!!selected} onChange={e => setKey(e.target.value)} /></label>
        <label className="dash-label">Scope<select value={scope} disabled={!!selected} onChange={e => setScope(e.target.value)}><option value="grade">Grade</option><option value="profile">Profile</option><option value="global">Global</option></select></label>
        {scope === 'grade' && <label className="dash-label">Doctor grade<select value={grade} disabled={!!selected} onChange={e => setGrade(Number(e.target.value))}>{[0,1,2,3,4].map(n => <option key={n} value={n}>{n}</option>)}</select></label>}
        {scope === 'profile' && <label className="dash-label">Profile tag<input value={profileTag} disabled={!!selected} onChange={e => setProfileTag(e.target.value)} /></label>}
        <label className="dash-label">Configuration JSON<textarea rows={18} value={json} onChange={e => setJson(e.target.value)} /></label>
        {Object.entries({...draftErrors, ...errors}).map(([field, issues]) => <p key={field} role="alert" className="dash-error">{field}: {issues.join('; ')}</p>)}
        <div className="modal-actions"><button className="button" onClick={() => {setSelected(null); setKey(''); setJson('{"schema_version":1}');}}>New</button>
          <button className="button primary" onClick={() => run(() => selected
            ? api.admin.revise(selected.key, parseConfig())
            : api.admin.create({key, scope, grade: scope === 'grade' ? grade : null,
                profile_tag: scope === 'profile' ? profileTag : null, config: parseConfig()}))}>Save draft</button></div>
      </div>
      {selected && <div className="review-form" style={{marginTop: 24}}>
        <label className="dash-label">Clinical validation source<input value={source} onChange={e => setSource(e.target.value)} /></label>
        <div className="modal-actions"><button className="button" onClick={() => run(() => api.admin.validate(selected.key, selected.version, source))}>Mark validated</button>
          <button className="button primary" onClick={() => run(() => api.admin.activate(selected.key, selected.version))}>Activate version</button></div>
      </div>}
    </section>
    <section className="dash-section"><h2>Preview resolved configuration</h2>
      <p>Sample view. Clinical fields require a doctor confirmed plan before they reach a patient.</p>
      <label className="dash-label">Doctor grade<select value={grade} onChange={e => setGrade(Number(e.target.value))}>{[0,1,2,3,4].map(n => <option key={n} value={n}>{n}</option>)}</select></label>
      <label className="dash-label">Treatment profile<select value={treatment} onChange={e => setTreatment(e.target.value)}>{['unspecified','insulin','oral','diet_only'].map(x => <option key={x}>{x}</option>)}</select></label>
      <button className="button" onClick={() => run(async () => setPreview(await api.admin.preview(grade, treatment)))}>Preview</button>
      {preview && <pre style={{whiteSpace: 'pre-wrap'}}>{JSON.stringify(preview, null, 2)}</pre>}
    </section>
    <section className="dash-section"><h2>Configuration audit</h2>{audit.map((event, i) => <p key={i}>{String(event.created_at)} · {String(event.action)} · {String(event.target_id)}</p>)}</section>
    <section className="dash-section"><h2>Localized messages</h2>
      <p>Translations marked for review are hidden from patients until an authorized reviewer supplies a source.</p>
      {catalog.map(row => <button className="button" style={{margin: 4}} key={`${row.language}:${row.key}:${row.version}`} onClick={() => {
        setLanguage(row.language); setMessageKey(row.key); setMessageText(row.text); setNeedsReview(row.needs_review);
      }}>{row.language} · {row.key} · v{row.version}{row.needs_review ? ' · needs review' : ''}</button>)}
      <label className="dash-label">Language<select value={language} onChange={e => setLanguage(e.target.value)}><option value="en">English</option><option value="hi">Hindi</option><option value="gu">Gujarati</option></select></label>
      <label className="dash-label">Message key<input value={messageKey} onChange={e => setMessageKey(e.target.value)} /></label>
      <label className="dash-label">Text<textarea value={messageText} onChange={e => setMessageText(e.target.value)} /></label>
      <label className="dash-label">Review source<input value={messageSource} onChange={e => setMessageSource(e.target.value)} /></label>
      <label><input type="checkbox" checked={needsReview} onChange={e => setNeedsReview(e.target.checked)} /> Needs review</label>
      <button className="button primary" onClick={() => run(() => api.admin.saveMessage(language, messageKey,
        {text: messageText, needs_review: needsReview, source: messageSource}))}>Save new message version</button>
    </section>
  </main></div>;
}
