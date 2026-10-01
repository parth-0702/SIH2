import { LogoLoader } from '../components/LogoLoader';
import { Brand } from '../components/Brand';
import { useState, useEffect, useRef, type FormEvent, type ChangeEvent } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../auth-context';
import { api, type Case, ApiError } from '../api';
import ClinicalCaseQueue from '../components/ClinicalCaseQueue';
import { WorkspaceIcon } from '../components/WorkspaceIcon';
import SimulationPanel from '../components/SimulationPanel';
import CaseResultCard from '../components/CaseResultCard';
import HealthWorkerProfile from '../components/HealthWorkerProfile';

export default function HealthWorker() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const isProfile = useLocation().pathname === '/health-worker/profile';
  const [tab, setTab] = useState<'new' | 'cases' | 'simulate'>('cases');
  const [cases, setCases] = useState<Case[]>([]);
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [openingCase, setOpeningCase] = useState(false);
  const [downloadingReport, setDownloadingReport] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [selectedCase, setSelectedCase] = useState<Case | null>(null);

  // Form state
  const [form, setForm] = useState({
    patient_name: '', patient_mobile: '', patient_place: '',
    patient_age: '', diabetes_duration: '', consent: false,
  });
  const [photo, setPhoto] = useState<File | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string>('');
  const [photoDecoding, setPhotoDecoding] = useState(false);
  const [qcState, setQcState] = useState<'idle' | 'checking' | 'pass' | 'fail'>('idle');
  const [qcMsg, setQcMsg] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitResult, setSubmitResult] = useState<Case | null>(null);
  const [submitError, setSubmitError] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  const refresh = () => {
    api.hw.cases()
      .then(data => { setHasLoaded(true); setCases(data); setLoadError(''); setSelectedCase(current => current ? data.find(c => c.id === current.id) ?? null : null); })
      .catch(err => setLoadError(err instanceof Error ? err.message : 'Could not load cases'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { refresh(); const t = setInterval(refresh, 15000); return () => clearInterval(t); }, []);

  useEffect(() => {
    return () => { if (photoPreview) URL.revokeObjectURL(photoPreview); };
  }, [photoPreview]);

  const handlePhotoChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    setPhoto(null); setPhotoPreview(''); setPhotoDecoding(false);
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/jpg'].includes(file.type)) {
      setQcState('fail'); setQcMsg('Only JPEG/PNG files accepted.'); return;
    }
    if (file.size > 15 * 1024 * 1024) {
      setQcState('fail'); setQcMsg('File too large (max 15 MB).'); return;
    }
    setPhoto(file);
    setPhotoDecoding(true);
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
    setDownloadingReport(true);
    try {
      await api.hw.downloadPdf(caseId);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'PDF download failed. Please retry.');
    } finally {
      setDownloadingReport(false);
    }
  };

  const openCase = async (id: string) => {
    setOpeningCase(true);
    try {
      const c = await api.hw.caseDetail(id);
      setSelectedCase(c);
    } catch (err) { setLoadError(err instanceof Error ? err.message : 'Could not open case'); }
    finally { setOpeningCase(false); }
  };

  const handleLogout = async () => {
    setSigningOut(true);
    await logout();
    navigate('/login');
  };

  return (
    <div className="dash-root clinical-workspace">
      {/* Sidebar */}
      <aside className="dash-sidebar">
        <Link to="/" className="brand dash-brand">
          <Brand />
        </Link>
        <div className="dash-user">
          <div className="dash-user-avatar">{user?.name[0]}</div>
          <div>
            <strong>{user?.name}</strong>
            <small>{user?.place_name}</small>
          </div>
        </div>
        <nav className="dash-nav" aria-label="Health worker navigation">
          <button
            aria-current={!isProfile && tab === 'cases' ? 'page' : undefined}
            className={!isProfile && tab === 'cases' ? 'active' : ''}
            onClick={() => { setTab('cases'); if (isProfile) navigate('/health-worker'); }}
          >
            <WorkspaceIcon name="cases" /> My Cases
          </button>
          <button
            aria-current={!isProfile && tab === 'new' ? 'page' : undefined}
            className={!isProfile && tab === 'new' ? 'active' : ''}
            onClick={() => { setTab('new'); setSubmitResult(null); if (isProfile) navigate('/health-worker'); }}
          >
            <WorkspaceIcon name="plus" /> New Screening
          </button>
          <button
            aria-current={!isProfile && tab === 'simulate' ? 'page' : undefined}
            className={!isProfile && tab === 'simulate' ? 'active' : ''}
            onClick={() => { setTab('simulate'); if (isProfile) navigate('/health-worker'); }}
          >
            <WorkspaceIcon name="routing" /> Routing Simulation
          </button>
          <button
            aria-current={isProfile ? 'page' : undefined}
            className={isProfile ? 'active' : ''}
            onClick={() => navigate('/health-worker/profile')}
          >
            <WorkspaceIcon name="patient" /> My profile
          </button>
        </nav>
        <div className="dash-sidebar-footer">
          <p className="dash-disclaimer">Screening support tool.<br />Not a diagnosis.<br />The doctor makes the final decision.</p>
          <button className="dash-logout" onClick={handleLogout}>Sign out</button>
        </div>
      </aside>

      {openingCase && <LogoLoader fullscreen label="Opening case details…" />}
      {submitting && <LogoLoader fullscreen label="Uploading retinal image and running AI analysis…" />}
      {downloadingReport && <LogoLoader fullscreen label="Preparing your PDF report…" />}
      {signingOut && <LogoLoader fullscreen label="Signing you out…" />}
      {/* Main content */}
      <main className="dash-main">
        <p className="dash-alert" role="note">AI screening support · Model provenance is shown per case. Outputs require doctor review and are not a diagnosis.</p>
        {loadError && <p className="dash-error" role="alert">{loadError}</p>}
        {isProfile ? (
          <HealthWorkerProfile />
        ) : (
          <>
            {/* ── My Cases ── */}
            {tab === 'cases' && (
          <div className="dash-section">
            <div className="dash-section-header">
              <div><span className="queue-eyebrow">HEALTH WORKER WORKSPACE</span><h1>My cases</h1><p className="queue-subtitle">Every screening, referral and review in one place.</p></div>
              <button className="button primary" onClick={() => setTab('new')}><WorkspaceIcon name="plus" /> New screening</button>
            </div>

            {submitResult && (
              <div className="dash-alert dash-alert-success" role="status">
                ✓ Case submitted. {submitResult.notification}
              </div>
            )}

            <ClinicalCaseQueue error={!hasLoaded ? loadError : ''} onRetry={() => { setLoading(true); refresh(); }} cases={cases} loading={loading} onOpen={openCase} role="health_worker" />
          </div>
        )}

        {/* ── New Screening Form ── */}
        {tab === 'new' && (
          <div className="dash-section">
            <div className="dash-section-header">
              <div><span className="queue-eyebrow">HEALTH WORKER WORKSPACE</span><h1>New screening</h1><p className="queue-subtitle">A few details. One image. A clear next step.</p></div><span className="queue-role-tag">Patient intake</span>
            </div>
            <form className="screening-form" onSubmit={handleSubmit}>
              <section className="intake-panel" aria-labelledby="patient-details-title">
              <div className="intake-heading"><span>01</span><div><h2 id="patient-details-title">Patient details</h2><p>Fields marked * are required.</p></div><WorkspaceIcon name="patient" /></div>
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

              </section>
              {/* Photo upload */}
              <section className="upload-section intake-panel" aria-labelledby="retinal-image-title">
                <div className="intake-heading"><span>02</span><div><h2 id="retinal-image-title">Retinal image</h2><p>Upload a clear image for quality checks.</p></div><WorkspaceIcon name="eye" /></div>
                <label className="dash-label" style={{ marginBottom: '10px' }}>Eye Photo * (JPEG/PNG, max 15 MB)</label>
                <div
                  aria-busy={photoDecoding}
                  role="button" tabIndex={0} aria-label="Upload or replace retinal photo"
                  onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileRef.current?.click(); } }}
                  className={`upload-drop ${qcState === 'fail' ? 'upload-drop-fail' : qcState === 'pass' ? 'upload-drop-pass' : ''}`}
                  onClick={() => fileRef.current?.click()}
                  onDragOver={e => e.preventDefault()}
                  onDrop={e => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) { const dt = new DataTransfer(); dt.items.add(f); if (fileRef.current) fileRef.current.files = dt.files; handlePhotoChange({ target: fileRef.current! } as ChangeEvent<HTMLInputElement>); } }}
                >
                  {photoPreview ? (
                    <>
                      {photoDecoding && <LogoLoader label="Preparing image preview…" />}
                      <img
                        src={photoPreview}
                        alt="Preview"
                        className="upload-preview"
                        hidden={photoDecoding}
                        onLoad={() => setPhotoDecoding(false)}
                        onError={() => {
                          setPhotoDecoding(false);
                          setPhoto(null);
                          setQcState('fail');
                          setQcMsg('This image could not be opened. Please choose another file.');
                        }}
                      />
                    </>
                  ) : (
                    <>
                      <span className="upload-icon"><WorkspaceIcon name="upload" /></span>
                      <p>Drop your retinal image here</p>
                      <small>or click to browse · JPEG / PNG · up to 15 MB</small>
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
                {photo && <p className="upload-filename">{photo.name} · Click the image to replace</p>}
              </section>

              <section className="intake-confirmation" aria-label="Consent and submission">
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
                <small className="dash-note">Image-quality checks run on submit. AI results come from the configured trained-model service and require doctor review.</small>
              </div>
              </section>
            </form>
          </div>
        )}

        {tab === 'simulate' && <SimulationPanel onChange={refresh} />}
          </>
        )}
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
