import { LogoLoader } from '../components/LogoLoader';
import { Brand } from '../components/Brand';
import { useState, useEffect, type FormEvent } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../auth-context';
import { api, type Case, type Eye, ApiError } from '../api';
import ClinicalCaseQueue from '../components/ClinicalCaseQueue';
import { WorkspaceIcon } from '../components/WorkspaceIcon';
import CaseResultCard from '../components/CaseResultCard';
import ForwardCaseModal from '../components/ForwardCaseModal';
import HealthWorkerProfile from '../components/HealthWorkerProfile';
import PatientAdherence from '../components/PatientAdherence';

import { EyeCapture, emptyCapture, appendCapture, type Capture } from '../components/EyeCapture';

export default function HealthWorker() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const isProfile = useLocation().pathname === '/health-worker/profile';
  const isAdherence = useLocation().pathname === '/health-worker/adherence';
  const [tab, setTab] = useState<'new' | 'cases'>('cases');
  const [cases, setCases] = useState<Case[]>([]);
  const [loadError, setLoadError] = useState('');
  const [loading, setLoading] = useState(true);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [openingCase, setOpeningCase] = useState(false);
  const [downloadingReport, setDownloadingReport] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [selectedCase, setSelectedCase] = useState<Case | null>(null);
  const [forwardCase, setForwardCase] = useState<Case | null>(null);
  const [forwardSuccess, setForwardSuccess] = useState('');

  // Form state
  const [form, setForm] = useState({
    patient_name: '', patient_mobile: '', patient_place: '',
    patient_age: '', diabetes_duration: '', place_token: '', consent: false, patient_email: '', email_consent: false,
  });
  const [capture, setCapture] = useState<Capture>(emptyCapture);
  const [eyeError, setEyeError] = useState<{side: Eye; message: string; issues: string[]}>();
  const [geocoding, setGeocoding] = useState(false);
  const [locationMatches, setLocationMatches] = useState<{ display_name: string; token: string }[]>([]);
  const [detectingLocation, setDetectingLocation] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitResult, setSubmitResult] = useState<Case | null>(null);
  const [submitError, setSubmitError] = useState('');
  const refresh = () => {
    api.hw.cases()
      .then(data => { setHasLoaded(true); setCases(data); setLoadError(''); setSelectedCase(current => current ? data.find(c => c.id === current.id) ?? null : null); })
      .catch(err => setLoadError(err instanceof Error ? err.message : 'Could not load cases'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 15000);
    return () => clearInterval(t);
  }, []);

  const handleUseCurrentLocation = () => {
    if (!navigator.geolocation) {
      setSubmitError('Geolocation is not supported by your browser. Please type the village name.');
      return;
    }
    setDetectingLocation(true);
    setSubmitError('');
    navigator.geolocation.getCurrentPosition(
      async (position) => {
        const { latitude, longitude } = position.coords;
        setLocationMatches([]);
        setForm(f => ({
          ...f,
          patient_place: 'Finding current location name…',
          place_token: '',
        }));
        try {
          const res = await api.hw.reverseGeocode(latitude, longitude);
          setForm(f => ({
            ...f,
            patient_place: res.display_name,
            place_token: res.token,
          }));
        } catch (err) {
          setForm(f => ({ ...f, patient_place: '', place_token: '' }));
          if (err instanceof ApiError && err.status === 403) {
            setSubmitError(
              'Forbidden: this browser session is not a health worker account. Sign out, then sign in again as a health worker.'
            );
          } else {
            setSubmitError(err instanceof Error ? err.message : 'Could not identify the current location name.');
          }
        } finally {
          setDetectingLocation(false);
        }
      },
      (error) => {
        setDetectingLocation(false);
        let msg = 'Could not access device location.';
        if (error.code === error.PERMISSION_DENIED) {
          msg = 'Location permission was denied. Please allow location access or type village name.';
        } else if (error.code === error.POSITION_UNAVAILABLE) {
          msg = 'GPS location unavailable. Please type village name.';
        } else if (error.code === error.TIMEOUT) {
          msg = 'Location request timed out. Please retry or type village name.';
        }
        setSubmitError(msg);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
    );
  };

  const findPatientPlace = async () => {
    if (form.patient_place.trim().length < 3) { setSubmitError('Enter a complete place or village name first.'); return; }
    setGeocoding(true); setSubmitError(''); setLocationMatches([]);
    try {
      const result = await api.hw.geocode(form.patient_place);
      setLocationMatches(result.results);
      if (!result.results.length) setSubmitError('No matching place was found. Add district/state details and search again.');
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setSubmitError(
          'Forbidden: this browser session is not a health worker account. Sign out, then sign in again as a health worker (Role: Health worker). If a doctor tab is open, close it or log out there first.'
        );
      } else {
        setSubmitError(err instanceof Error ? err.message : 'Place lookup failed.');
      }
    } finally { setGeocoding(false); }
  };

  const emailTrimmed = form.patient_email.trim();
  const emailLooksValid = !emailTrimmed || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailTrimmed.toLowerCase());
  const emailHasBreaks = /[\s\r\n]/.test(form.patient_email);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!form.consent) { setSubmitError('Patient consent is required.'); return; }
    if (!form.place_token) { setSubmitError('Find and select the patient village before submitting.'); return; }
    if (emailTrimmed && (emailHasBreaks || !emailLooksValid)) {
      setSubmitError('Enter a valid patient email with no spaces or line breaks.');
      return;
    }
    if (emailTrimmed && !form.email_consent) {
      setSubmitError('Tick the email consent checkbox, or clear the patient email field.');
      return;
    }
    setEyeError(undefined); setSubmitting(true); setSubmitError(''); setSubmitResult(null);
    try {
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => fd.append(k, String(v)));
      // Keep legacy field name in sync for older backends.
      fd.set('patient_email_consent', String(form.email_consent));
      appendCapture(fd, capture);
      const result = await api.hw.submit(fd);
      setSubmitResult(result);
      setSelectedCase(result);
      setTab('cases');
      refresh();
      // Reset form
      setForm({ patient_name: '', patient_mobile: '', patient_place: '', patient_age: '', diabetes_duration: '', place_token: '', consent: false, patient_email: '', email_consent: false });
      setLocationMatches([]);
      setCapture(emptyCapture());
    } catch (err) {
      const body = err instanceof ApiError ? err.body as {code?: string; eye?: string; error?: string; message?: string; qc?: {issue_codes?: string[]}} : undefined;
      if (body?.code === 'duplicate_eye') {
        setCapture(prev => ({...prev, confirmed: false}));
      }
      const message = body?.message || body?.error || (err instanceof Error ? err.message : 'Submission failed.');
      if (body?.eye === "left" || body?.eye === "right") setEyeError({side: body.eye, message, issues: body.qc?.issue_codes ?? []});
      setSubmitError(body?.eye ? `${body.eye === 'right' ? 'Right' : 'Left'} eye: ${message}` : message);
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
            onClick={() => { setTab('cases'); if (isProfile || isAdherence) navigate('/health-worker'); }}
          >
            <WorkspaceIcon name="cases" /> My Cases
          </button>
          <button
            aria-current={!isProfile && tab === 'new' ? 'page' : undefined}
            className={!isProfile && tab === 'new' ? 'active' : ''}
            onClick={() => { setTab('new'); setSubmitResult(null); if (isProfile || isAdherence) navigate('/health-worker'); }}
          >
            <WorkspaceIcon name="plus" /> New Screening
          </button>
          <button
            aria-current={isProfile ? 'page' : undefined}
            className={isProfile ? 'active' : ''}
            onClick={() => navigate('/health-worker/profile')}
          >
            <WorkspaceIcon name="patient" /> My profile
          </button>
          <button aria-current={isAdherence ? 'page' : undefined} className={isAdherence ? 'active' : ''}
            onClick={() => navigate('/health-worker/adherence')}>
            <WorkspaceIcon name="patient" /> Patient adherence
          </button>
        </nav>
        <div className="dash-sidebar-footer">
          <p className="dash-disclaimer">Screening support tool.<br />Not a diagnosis.<br />The doctor makes the final decision.</p>
          <button className="dash-logout" onClick={handleLogout}>Sign out</button>
        </div>
      </aside>

      {openingCase && <LogoLoader fullscreen label="Opening case details…" />}
      {submitting && <LogoLoader fullscreen labels={[
        'Securely uploading retinal images…',
        'Validating file and patient details…',
        'Checking focus, lighting and retinal field…',
        'Preparing the image for the AI model…',
        'Predicting the diabetic retinopathy grade…',
        'Generating the Grad-CAM attention view…',
        'Saving the report and assigning a doctor…',
      ]} />}
      {downloadingReport && <LogoLoader fullscreen label="Preparing your PDF report…" />}
      {signingOut && <LogoLoader fullscreen label="Signing you out…" />}
      {/* Main content */}
      <main className="dash-main">
        <p className="dash-alert" role="note">AI screening support · Model provenance is shown per case. Outputs require doctor review and are not a diagnosis.</p>
        {loadError && <p className="dash-error" role="alert">{loadError}</p>}
        {isAdherence ? <PatientAdherence cases={cases} role="health_worker" /> : isProfile ? (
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
            {forwardSuccess && (
              <div className="dash-alert dash-alert-success" role="status">{forwardSuccess}</div>
            )}

            <ClinicalCaseQueue error={!hasLoaded ? loadError : ''} onRetry={() => { setLoading(true); refresh(); }} cases={cases} loading={loading} onOpen={openCase} role="health_worker" />
          </div>
        )}

        {/* ── New Screening Form ── */}
        {tab === 'new' && (
          <div className="dash-section">
            <div className="dash-section-header">
              <div><span className="queue-eyebrow">HEALTH WORKER WORKSPACE</span><h1>New screening</h1><p className="queue-subtitle">Record the patient’s details and verify each retinal photo.</p></div><span className="queue-role-tag">Patient intake</span>
            </div>
            <form className="screening-form" onSubmit={handleSubmit} onChange={event => {
              if ((event.target as HTMLElement).closest('.intake-panel:not(.upload-section)')) {
                setCapture(prev => prev.confirmed ? {...prev, confirmed: false} : prev);
              }
            }}>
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
                  Patient email (optional)
                  <input
                    type="email"
                    value={form.patient_email}
                    maxLength={254}
                    autoComplete="email"
                    aria-invalid={Boolean(emailTrimmed && (emailHasBreaks || !emailLooksValid))}
                    onChange={e => setForm(f => ({
                      ...f,
                      patient_email: e.target.value,
                      email_consent: e.target.value.trim() ? f.email_consent : false,
                    }))}
                  />
                  <small className="field-hint">Patient will receive status updates by email</small>
                  {emailTrimmed && (emailHasBreaks || !emailLooksValid) && (
                    <small className="field-error" role="alert">Enter a valid email with no spaces or line breaks.</small>
                  )}
                </label>
                {emailTrimmed ? (
                  <label className="consent-label">
                    <input
                      type="checkbox"
                      checked={form.email_consent}
                      onChange={e => setForm(f => ({ ...f, email_consent: e.target.checked }))}
                    />
                    Patient agrees to receive updates about this screening by email
                  </label>
                ) : null}
                <label className="dash-label">
                  Place / Village *
                  <div style={{ display: 'flex', gap: '8px', marginTop: '6px' }}>
                    <input
                      type="text"
                      required
                      placeholder="e.g. Rajkot, Gondal, Surat, Sanand..."
                      value={form.patient_place}
                      onChange={e => {
                        setForm(f => ({ ...f, patient_place: e.target.value, place_token: '' }));
                        setLocationMatches([]);
                      }}
                      style={{ flex: 1 }}
                    />
                    <button
                      type="button"
                      className="button"
                      title="Auto-detect current GPS location"
                      onClick={handleUseCurrentLocation}
                      disabled={detectingLocation || geocoding}
                      style={{ whiteSpace: 'nowrap' }}
                    >
                      {detectingLocation ? '📍 Detecting…' : '📍 Use current location'}
                    </button>
                  </div>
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

              <div className="profile-location-action" style={{ display: 'flex', flexWrap: 'wrap', gap: '10px', alignItems: 'center', marginTop: '12px' }}>
                <button
                  type="button"
                  className="button"
                  onClick={findPatientPlace}
                  disabled={geocoding || detectingLocation}
                >
                  {geocoding ? 'Finding place…' : '🔍 Find village location'}
                </button>
              </div>

              {locationMatches.length > 0 && <div className="place-matches" role="group" aria-label="Matching patient locations">
                <strong>Select the matching location:</strong>
                {locationMatches.map(match => (
                  <button
                    type="button"
                    key={match.token}
                    className={`place-match${form.place_token === match.token ? ' selected' : ''}`}
                    onClick={() => {
                      setForm(f => ({ ...f, place_token: match.token, patient_place: match.display_name }));
                    }}
                  >
                    {match.display_name}
                  </button>
                ))}
                <small>Location data © OpenStreetMap & verified regional hubs</small>
              </div>}

              {form.place_token && (
                <div style={{ marginTop: '12px' }}>
                  <p className="profile-saved" role="status" style={{ margin: 0 }}>
                    ✓ Patient location confirmed for nearest-doctor assignment.
                  </p>
                </div>
              )}

              </section>
              {/* Photo upload */}
              <section className="upload-section intake-panel" aria-labelledby="retinal-image-title">
                <div className="intake-heading"><span>02</span><div><h2 id="retinal-image-title">Retinal images</h2><p>Use the patient’s right and left, even when facing them.</p></div><WorkspaceIcon name="eye" /></div>
                <EyeCapture value={capture} error={eyeError} busy={submitting} onChange={next => {
                  setCapture(next); setSubmitError('');
                  if (eyeError && (next.mode !== capture.mode || next[eyeError.side] !== capture[eyeError.side])) setEyeError(undefined);
                }} />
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
                  disabled={submitting || !capture.confirmed || !form.consent || (Boolean(emailTrimmed) && !form.email_consent) || (Boolean(emailTrimmed) && !emailLooksValid)}>
                  {submitting ? 'Submitting & analysing…' : 'Submit & Analyse ↗'}
                </button>
                <small className="dash-note">Image-quality checks run on submit. AI results come from the configured trained-model service and require doctor review.</small>
              </div>
              </section>
            </form>
          </div>
        )}

          </>
        )}
      </main>

      {/* Case detail modal */}
      {selectedCase && !forwardCase && (
        <CaseResultCard
          c={selectedCase}
          role="health_worker"
          onClose={() => setSelectedCase(null)}
          onPdf={() => downloadPdf(selectedCase.id)}
          photoUrl={api.hw.imageUrl(selectedCase.id, 'photo')}
          heatmapUrl={api.hw.imageUrl(selectedCase.id, 'heatmap')}
          originalPhotoUrl={selectedCase.image_enhanced ? api.hw.imageUrl(selectedCase.id, 'original_photo') : undefined}
          onForward={selectedCase.status === 'Pending' ? () => setForwardCase(selectedCase) : undefined}
          onCaseUpdated={(updated) => {
            setSelectedCase(updated);
            setCases((prev) => prev.map((row) => (row.id === updated.id ? { ...row, ...updated } : row)));
          }}
        />
      )}
      {forwardCase && (
        <ForwardCaseModal
          caseItem={forwardCase}
          onClose={() => setForwardCase(null)}
          onSuccess={(updated, doctorName) => {
            setForwardCase(null);
            setSelectedCase(null);
            setForwardSuccess(
              `Case forwarded to ${doctorName}.${updated.warning ? ` ${updated.warning}` : ''}`
            );
            refresh();
          }}
        />
      )}
    </div>
  );
}
