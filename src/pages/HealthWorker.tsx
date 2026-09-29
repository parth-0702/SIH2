import { useState, useEffect, useRef, type FormEvent, type ChangeEvent } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../auth-context';
import { api, type Case, ApiError } from '../api';
import { GRADE_LABELS, formatDate, statusBadge } from '../dash-utils';
import SimulationPanel from '../components/SimulationPanel';
import CaseResultCard from '../components/CaseResultCard';

export default function HealthWorker() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [tab, setTab] = useState<'new' | 'cases' | 'simulate'>('cases');
  const [cases, setCases] = useState<Case[]>([]);
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);
  const [selectedCase, setSelectedCase] = useState<Case | null>(null);

  // Form state
  const [form, setForm] = useState({
    patient_name: '', patient_mobile: '', patient_place: '',
    patient_age: '', diabetes_duration: '', consent: false,
  });
  const [photo, setPhoto] = useState<File | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string>('');
  const [qcState, setQcState] = useState<'idle' | 'checking' | 'pass' | 'fail'>('idle');
  const [qcMsg, setQcMsg] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitResult, setSubmitResult] = useState<Case | null>(null);
  const [submitError, setSubmitError] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  const refresh = () => {
    api.hw.cases()
      .then(data => { setCases(data); setLoadError(''); setSelectedCase(current => current ? data.find(c => c.id === current.id) ?? null : null); })
      .catch(err => setLoadError(err instanceof Error ? err.message : 'Could not load cases'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { refresh(); const t = setInterval(refresh, 15000); return () => clearInterval(t); }, []);

  const handlePhotoChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    setPhoto(null); setPhotoPreview('');
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/jpg'].includes(file.type)) {
      setQcState('fail'); setQcMsg('Only JPEG/PNG files accepted.'); return;
    }
    if (file.size > 15 * 1024 * 1024) {
      setQcState('fail'); setQcMsg('File too large (max 15 MB).'); return;
    }
    setPhoto(file);
    setPhotoPreview(URL.createObjectURL(file));
    setQcState('idle'); setQcMsg('');
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!form.consent) { setSubmitError('Patient consent is required.'); return; }
    if (!photo) { setSubmitError('Please upload an eye photo.'); return; }
    if (qcState === 'fail') { setSubmitError('Please upload a better quality photo first.'); return; }
    setQcState('checking'); setSubmitting(true); setSubmitError(''); setSubmitResult(null);
    try {
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => fd.append(k, String(v)));
      fd.append('photo', photo);
      const result = await api.hw.submit(fd);
      setSubmitResult(result);
      setSelectedCase(result);
      setTab('cases');
      refresh();
      // Reset form
      setForm({ patient_name: '', patient_mobile: '', patient_place: '', patient_age: '', diabetes_duration: '', consent: false });
      setPhoto(null); setPhotoPreview(''); setQcState('idle'); setQcMsg('');
      if (fileRef.current) fileRef.current.value = '';
    } catch (err) {
      if (err instanceof ApiError && err.status === 422) {
        const body = err.body as { message?: string } | undefined;
        setQcState('fail');
        setQcMsg(body?.message || 'Image quality check failed.');
        setSubmitError('Image quality check failed. Please upload a better photo.');
      } else {
        setQcState('idle');
        setSubmitError(err instanceof Error ? err.message : 'Submission failed.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const downloadPdf = async (caseId: string) => {
    const token = localStorage.getItem('netra_jwt');
    const res = await fetch(`/api/hw/cases/${caseId}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) { setLoadError('PDF download failed. Please sign in again or retry.'); return; }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `netra_report_${caseId.slice(0,8)}.pdf`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  };

  const openCase = async (id: string) => {
    try {
      const c = await api.hw.caseDetail(id);
      setSelectedCase(c);
    } catch (err) { setLoadError(err instanceof Error ? err.message : 'Could not open case'); }
  };

  const handleLogout = async () => { await logout(); navigate('/login'); };

  return (
    <div className="dash-root">
      {/* Sidebar */}
      <aside className="dash-sidebar">
        <Link to="/" className="brand dash-brand">
          <svg viewBox="0 0 32 24" aria-hidden="true">
            <path d="M2 12Q16-5 30 12Q16 29 2 12Z" />
            <circle cx="16" cy="12" r="5" />
          </svg>
          NETRA<span>SCREEN</span>
        </Link>
        <div className="dash-user">
          <div className="dash-user-avatar">{user?.name[0]}</div>
          <div>
            <strong>{user?.name}</strong>
            <small>{user?.place_name}</small>
          </div>
        </div>
        <nav className="dash-nav">
          <button className={tab === 'cases' ? 'active' : ''} onClick={() => setTab('cases')}>
            <span>📋</span> My Cases
          </button>
          <button className={tab === 'new' ? 'active' : ''} onClick={() => { setTab('new'); setSubmitResult(null); }}>
            <span>➕</span> New Screening
          </button>
          <button className={tab === 'simulate' ? 'active' : ''} onClick={() => setTab('simulate')}>
            <span>🔬</span> Routing Simulation
          </button>
        </nav>
        <div className="dash-sidebar-footer">
          <p className="dash-disclaimer">Screening support tool.<br />Not a diagnosis.<br />The doctor makes the final decision.</p>
          <button className="dash-logout" onClick={handleLogout}>Sign out</button>
        </div>
      </aside>

      {/* Main content */}
      <main className="dash-main">
        <p className="dash-alert" role="note">PLACEHOLDER MODEL: grades and confidence are dummy values. Heatmaps are illustrations, not disease evidence.</p>
        {loadError && <p className="dash-error" role="alert">{loadError}</p>}
        {/* ── My Cases ── */}
        {tab === 'cases' && (
          <div className="dash-section">
            <div className="dash-section-header">
              <h1>My Cases</h1>
              <span className="dash-count">{cases.length} total</span>
            </div>

            {submitResult && (
              <div className="dash-alert dash-alert-success" role="status">
                ✓ Case submitted. {submitResult.notification}
              </div>
            )}

            {loading && <p className="dash-loading">Loading cases…</p>}
            {!loading && cases.length === 0 && (
              <div className="dash-empty">
                <span>🏥</span>
                <p>No cases yet. Submit your first screening.</p>
                <button className="button primary" onClick={() => setTab('new')}>New Screening ↗</button>
              </div>
            )}

            <div className="case-grid">
              {cases.map(c => (
                <button
                  key={c.id}
                  className={`case-card ${c.urgent ? 'case-card-urgent' : ''} ${c.simulated ? 'case-card-sim' : ''}`}
                  onClick={() => openCase(c.id)}
                >
                  <div className="case-card-top">
                    <span className="case-card-name">{c.patient_name}</span>
                    {c.urgent ? <span className="badge badge-urgent">URGENT</span> : null}
                    {c.simulated ? <span className="badge badge-sim">SIMULATED</span> : null}
                  </div>
                  <div className="case-card-meta">
                    <span>{c.patient_place}</span>
                    <span>{formatDate(c.submitted_at)}</span>
                  </div>
                  <div className="case-card-bottom">
                    {c.ai_grade !== undefined && c.ai_grade !== null && (
                      <span className={`grade-chip grade-${c.ai_grade}`}>
                        Placeholder grade {c.ai_grade} — {GRADE_LABELS[c.ai_grade]}
                      </span>
                    )}
                    {statusBadge(c.status)}
                    <span className="case-card-doctor">→ {c.doctor_name}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* ── New Screening Form ── */}
        {tab === 'new' && (
          <div className="dash-section">
            <div className="dash-section-header">
              <h1>New Screening</h1>
            </div>
            <form className="screening-form" onSubmit={handleSubmit}>
              <div className="form-grid-2">
                <label className="dash-label">
                  Patient Name *
                  <input type="text" required value={form.patient_name}
                    onChange={e => setForm(f => ({ ...f, patient_name: e.target.value }))} />
                </label>
                <label className="dash-label">
                  Mobile Number * (10 digits)
                  <input type="tel" required pattern="[0-9]{10}" value={form.patient_mobile}
                    onChange={e => setForm(f => ({ ...f, patient_mobile: e.target.value }))} />
                </label>
                <label className="dash-label">
                  Place / Village *
                  <input type="text" required value={form.patient_place}
                    onChange={e => setForm(f => ({ ...f, patient_place: e.target.value }))} />
                </label>
                <label className="dash-label">
                  Age *
                  <input type="number" min="1" max="120" required value={form.patient_age}
                    onChange={e => setForm(f => ({ ...f, patient_age: e.target.value }))} />
                </label>
                <label className="dash-label">
                  Diabetes Duration (years, optional)
                  <input type="number" min="0" value={form.diabetes_duration}
                    onChange={e => setForm(f => ({ ...f, diabetes_duration: e.target.value }))} />
                </label>
              </div>

              {/* Photo upload */}
              <div className="upload-section">
                <label className="dash-label" style={{ marginBottom: '10px' }}>Eye Photo * (JPEG/PNG, max 15 MB)</label>
                <div
                  className={`upload-drop ${qcState === 'fail' ? 'upload-drop-fail' : qcState === 'pass' ? 'upload-drop-pass' : ''}`}
                  onClick={() => fileRef.current?.click()}
                  onDragOver={e => e.preventDefault()}
                  onDrop={e => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) { const dt = new DataTransfer(); dt.items.add(f); if (fileRef.current) fileRef.current.files = dt.files; handlePhotoChange({ target: fileRef.current! } as ChangeEvent<HTMLInputElement>); } }}
                >
                  {photoPreview ? (
                    <img src={photoPreview} alt="Preview" className="upload-preview" />
                  ) : (
                    <>
                      <span className="upload-icon">👁</span>
                      <p>Click or drag to upload retinal photo</p>
                      <small>JPEG or PNG only</small>
                    </>
                  )}
                </div>
                <input ref={fileRef} type="file" accept="image/jpeg,image/png"
                  style={{ display: 'none' }} onChange={handlePhotoChange} />

                {qcState !== 'idle' && (
                  <div className={`qc-status qc-${qcState}`}>
                    {qcState === 'checking' && '⏳ Checking image quality…'}
                    {qcState === 'pass' && '✓ Image quality acceptable'}
                    {qcState === 'fail' && <><strong>⚠ Quality Issue:</strong> {qcMsg}</>}
                  </div>
                )}
              </div>

              {/* Consent */}
              <label className="consent-label">
                <input type="checkbox" required checked={form.consent}
                  onChange={e => setForm(f => ({ ...f, consent: e.target.checked }))} />
                <span>
                  I confirm the patient has given informed consent for this screening and for their
                  data to be reviewed by the assigned doctor.
                  <strong> (Required)</strong>
                </span>
              </label>

              {submitError && <p className="dash-error" role="alert">{submitError}</p>}

              <div className="form-actions">
                <button type="submit" id="hw-submit-btn" className="button primary"
                  disabled={submitting || !form.consent}>
                  {submitting ? 'Submitting & analysing…' : 'Submit & Analyse ↗'}
                </button>
                <small className="dash-note">OpenCV checks run on submit, followed by placeholder model output.</small>
              </div>
            </form>
          </div>
        )}

        {tab === 'simulate' && <SimulationPanel onChange={refresh} />}
      </main>

      {/* Case detail modal */}
      {selectedCase && (
        <CaseResultCard
          c={selectedCase}
          role="health_worker"
          onClose={() => setSelectedCase(null)}
          onPdf={() => downloadPdf(selectedCase.id)}
          photoUrl={api.hw.imageUrl(selectedCase.id, 'photo')}
          heatmapUrl={api.hw.imageUrl(selectedCase.id, 'heatmap')}
        />
      )}
    </div>
  );
}
