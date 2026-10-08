import { LogoLoader } from '../components/LogoLoader';
import { Brand } from '../components/Brand';
import { useState, useEffect, useMemo, useRef, type FormEvent, type ChangeEvent } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../auth-context';
import { api, type Case, ApiError } from '../api';
import ClinicalCaseQueue from '../components/ClinicalCaseQueue';
import { WorkspaceIcon } from '../components/WorkspaceIcon';
import CaseResultCard from '../components/CaseResultCard';
import HealthWorkerProfile from '../components/HealthWorkerProfile';

export default function HealthWorker() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const isProfile = useLocation().pathname === '/health-worker/profile';
  const [tab, setTab] = useState<'new' | 'cases'>('cases');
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
    patient_age: '', diabetes_duration: '', place_token: '', consent: false,
  });
  const [photo, setPhoto] = useState<File | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string>('');
  const [enhancedPhoto, setEnhancedPhoto] = useState<File | null>(null);
  const [enhancedPreview, setEnhancedPreview] = useState<string>('');
  const [imageVariant, setImageVariant] = useState<'original' | 'enhanced'>('original');
  const [enhancing, setEnhancing] = useState(false);
  const [enhancementEligible, setEnhancementEligible] = useState(false);
  const [qcIssues, setQcIssues] = useState<string[]>([]);
  const [geocoding, setGeocoding] = useState(false);
  const [locationMatches, setLocationMatches] = useState<{ display_name: string; token: string; latitude: number; longitude: number }[]>([]);
  const [detectingLocation, setDetectingLocation] = useState(false);
  const [confirmedCoords, setConfirmedCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [doctorNetwork, setDoctorNetwork] = useState<Array<{
    id: number;
    name: string;
    place_name: string;
    city: string;
    region: string;
    specialty: string;
    latitude: number;
    longitude: number;
    pending_count: number;
  }>>([]);
  const [showDoctorNetwork, setShowDoctorNetwork] = useState(false);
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

  useEffect(() => {
    refresh();
    api.hw.doctors().then(setDoctorNetwork).catch(() => {});
    const t = setInterval(refresh, 15000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    return () => { if (photoPreview) URL.revokeObjectURL(photoPreview); };
  }, [photoPreview]);

  const estimatedDoctor = useMemo(() => {
    if (!confirmedCoords || !doctorNetwork.length) return null;
    const haversine = (lat1: number, lon1: number, lat2: number, lon2: number) => {
      const R = 6371;
      const p1 = (lat1 * Math.PI) / 180;
      const p2 = (lat2 * Math.PI) / 180;
      const dp = ((lat2 - lat1) * Math.PI) / 180;
      const dl = ((lon2 - lon1) * Math.PI) / 180;
      const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
      return R * 2 * Math.asin(Math.sqrt(a));
    };
    const ranked = doctorNetwork.map(d => ({
      ...d,
      distance_km: haversine(confirmedCoords.lat, confirmedCoords.lon, d.latitude, d.longitude),
    })).sort((a, b) => a.distance_km - b.distance_km);
    return ranked[0] ?? null;
  }, [confirmedCoords, doctorNetwork]);

  const handlePhotoChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    setPhoto(null); setPhotoPreview(''); setEnhancedPhoto(null); setEnhancedPreview(''); setImageVariant('original'); setEnhancementEligible(false); setQcIssues([]); setPhotoDecoding(false);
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

  const handleUseCurrentLocation = () => {
    if (!navigator.geolocation) {
      setSubmitError('Geolocation is not supported by your browser. Please type the village name.');
      return;
    }
    setDetectingLocation(true);
    setSubmitError('');
    navigator.geolocation.getCurrentPosition(
      async (position) => {
        try {
          const { latitude, longitude } = position.coords;
          const res = await api.hw.reverseGeocode(latitude, longitude);
          setForm(f => ({
            ...f,
            patient_place: res.display_name,
            place_token: res.token,
          }));
          setLocationMatches([]);
          setConfirmedCoords({ lat: latitude, lon: longitude });
        } catch (err) {
          setSubmitError(err instanceof Error ? err.message : 'Could not detect current location.');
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
      setSubmitError(err instanceof Error ? err.message : 'Place lookup failed.');
    } finally { setGeocoding(false); }
  };

  const enhancePhoto = async () => {
    if (!photo) return;
    setEnhancing(true); setSubmitError('');
    try {
      const data = new FormData(); data.append('photo', photo);
      const result = await api.hw.enhance(data);
      const response = await fetch(result.image); const blob = await response.blob();
      const derivative = new File([blob], `enhanced-${photo.name.replace(/\.[^.]+$/, '')}.png`, { type: 'image/png' });
      setEnhancedPhoto(derivative); setEnhancedPreview(result.image); setImageVariant(result.eligibleForInference ? 'enhanced' : 'original');
      setEnhancementEligible(result.eligibleForInference);
      setQcIssues(result.enhancedQc.issue_codes);
      setQcState(result.eligibleForInference ? 'pass' : 'fail');
      setQcMsg(result.eligibleForInference ? `${result.enhancedQc.message} ${result.warning}` : `${result.enhancedQc.message} Retake required because enhancement cannot bypass: ${result.blockingIssues.join(', ') || 'quality failure'}.`);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Image enhancement failed.');
    } finally { setEnhancing(false); }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!form.consent) { setSubmitError('Patient consent is required.'); return; }
    if (!form.place_token) { setSubmitError('Find and select the patient village before submitting.'); return; }
    if (!photo) { setSubmitError('Please upload an eye photo.'); return; }
    if (qcState === 'fail') { setSubmitError('Please upload a better quality photo first.'); return; }
    setQcState('checking'); setSubmitting(true); setSubmitError(''); setSubmitResult(null);
    try {
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => fd.append(k, String(v)));
      const selectedPhoto = imageVariant === 'enhanced' ? enhancedPhoto : photo;
      if (!selectedPhoto) throw new Error('Selected image is unavailable.');
      fd.append('photo', selectedPhoto);
      fd.append('image_variant', imageVariant);
      if (imageVariant === 'enhanced') fd.append('original_photo', photo);
      const result = await api.hw.submit(fd);
      setSubmitResult(result);
      setSelectedCase(result);
      setTab('cases');
      refresh();
      // Reset form
      setForm({ patient_name: '', patient_mobile: '', patient_place: '', patient_age: '', diabetes_duration: '', place_token: '', consent: false });
      setLocationMatches([]);
      setPhoto(null); setPhotoPreview(''); setEnhancedPhoto(null); setEnhancedPreview(''); setImageVariant('original'); setEnhancementEligible(false); setQcIssues([]); setQcState('idle'); setQcMsg('');
      if (fileRef.current) fileRef.current.value = '';
    } catch (err) {
      if (err instanceof ApiError && err.status === 422) {
        const body = err.body as { message?: string; qc?: { issue_codes?: string[] } } | undefined;
        setQcState('fail');
        setQcIssues(body?.qc?.issue_codes || []);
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
      {submitting && <LogoLoader fullscreen labels={[
        'Securely uploading retinal image…',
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
                  <div style={{ display: 'flex', gap: '8px', marginTop: '6px' }}>
                    <input
                      type="text"
                      required
                      placeholder="e.g. Rajkot, Gondal, Surat, Sanand..."
                      value={form.patient_place}
                      onChange={e => {
                        setForm(f => ({ ...f, patient_place: e.target.value, place_token: '' }));
                        setLocationMatches([]);
                        setConfirmedCoords(null);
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
                <button
                  type="button"
                  className="button"
                  onClick={() => setShowDoctorNetwork(!showDoctorNetwork)}
                  style={{ background: '#e0f2fe', color: '#0369a1', borderColor: '#bae6fd' }}
                >
                  {showDoctorNetwork ? '▴ Hide Doctor Network' : '🏥 View Doctor Network & Locations ▾'}
                </button>
                <div style={{ display: 'flex', gap: '6px', alignItems: 'center', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '11px', color: '#64748b' }}>Quick demo locations:</span>
                  {['Rajkot', 'Gondal', 'Jamnagar', 'Ahmedabad', 'Sanand', 'Surat', 'Vadodara', 'Mumbai'].map(city => (
                    <button
                      key={city}
                      type="button"
                      className="button"
                      style={{ fontSize: '11px', padding: '4px 10px', height: 'auto', lineHeight: 1.4 }}
                      onClick={async () => {
                        setForm(f => ({ ...f, patient_place: city, place_token: '' }));
                        setLocationMatches([]);
                        setConfirmedCoords(null);
                        setGeocoding(true);
                        try {
                          const res = await api.hw.geocode(city);
                          setLocationMatches(res.results);
                          if (res.results.length > 0) {
                            const first = res.results[0];
                            setForm(f => ({ ...f, patient_place: first.display_name, place_token: first.token }));
                            setConfirmedCoords({ lat: first.latitude, lon: first.longitude });
                          }
                        } catch {}
                        finally { setGeocoding(false); }
                      }}
                    >
                      {city}
                    </button>
                  ))}
                </div>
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
                      setConfirmedCoords({ lat: match.latitude, lon: match.longitude });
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
                  {estimatedDoctor && (
                    <div className="dash-alert dash-alert-info" style={{ marginTop: '8px', display: 'flex', alignItems: 'center', gap: '10px' }}>
                      <span style={{ fontSize: '20px' }}>🎯</span>
                      <div>
                        <strong>Auto-Allocation Target:</strong> Nearest doctor is <strong>{estimatedDoctor.name}</strong> at <em>{estimatedDoctor.place_name} ({estimatedDoctor.city})</em> · approx.{' '}
                        <strong>{estimatedDoctor.distance_km < 1 ? '< 1' : estimatedDoctor.distance_km.toFixed(1)} km</strong> away.
                      </div>
                    </div>
                  )}
                </div>
              )}

              {showDoctorNetwork && (
                <div className="doctor-network-panel" style={{ marginTop: '16px', padding: '16px', background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '8px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
                    <h3 style={{ margin: 0, fontSize: '15px', color: '#0f172a' }}>🏥 Active Doctor Network & Allocation Hubs</h3>
                    <span style={{ fontSize: '12px', color: '#64748b' }}>Haversine proximity auto-allocator</span>
                  </div>
                  <p style={{ fontSize: '12px', color: '#475569', margin: '0 0 12px' }}>
                    Netra-Screen dynamically routes each screening case to the closest available ophthalmologist / vitreoretinal specialist with queue capacity.
                  </p>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: '10px' }}>
                    {doctorNetwork.map(doc => (
                      <div key={doc.id} style={{ padding: '10px 12px', background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '6px', fontSize: '12px' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                          <strong style={{ color: '#0f172a' }}>{doc.name}</strong>
                          <span style={{ fontSize: '11px', padding: '2px 6px', borderRadius: '4px', background: ['Rajkot', 'Ahmedabad', 'Surat', 'Jamnagar', 'Vadodara'].includes(doc.city) ? '#dcfce7' : '#f1f5f9', color: ['Rajkot', 'Ahmedabad', 'Surat', 'Jamnagar', 'Vadodara'].includes(doc.city) ? '#15803d' : '#475569' }}>
                            {doc.city}
                          </span>
                        </div>
                        <div style={{ color: '#334155', marginTop: '3px' }}>{doc.place_name}</div>
                        <div style={{ color: '#64748b', fontSize: '11px', marginTop: '4px', display: 'flex', justifyContent: 'space-between' }}>
                          <span>{doc.specialty}</span>
                          <span style={{ fontWeight: 500 }}>Queue: {doc.pending_count} pending</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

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
                      {enhancedPreview ? <div className="enhancement-compare">
                        <figure><img src={photoPreview} alt="Immutable original retinal photograph" className={`upload-preview${imageVariant === 'original' ? ' selected' : ''}`} /><figcaption>Original · preserved</figcaption></figure>
                        <figure><img src={enhancedPreview} alt="Enhanced retinal photograph preview" className={`upload-preview${imageVariant === 'enhanced' ? ' selected' : ''}`} /><figcaption>Enhanced derivative · {imageVariant === 'enhanced' ? 'selected' : 'not selected'}</figcaption></figure>
                      </div> : <img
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
                        />}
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
                {photo && qcIssues.length === 1 && qcIssues.includes('dark') && !enhancedPreview && <div className="image-choice-actions">
                  <button type="button" className="button" onClick={enhancePhoto} disabled={enhancing}>{enhancing ? 'Enhancing…' : 'Enhance image'}</button>
                  <button type="button" className="button" onClick={() => fileRef.current?.click()}>Retake / replace image</button>
                </div>}
                {photo && qcState === 'fail' && !(qcIssues.length === 1 && qcIssues.includes('dark')) && <div className="image-choice-actions">
                  <button type="button" className="button primary" onClick={() => fileRef.current?.click()}>Retake / replace blurry image</button>
                  <small className="dash-note">Blurry images are not enhanced because missing retinal detail cannot be reconstructed reliably.</small>
                </div>}
                {enhancedPreview && <div className="image-choice-actions" aria-label="Choose image used for analysis">
                  <button type="button" className={`button${imageVariant === 'enhanced' ? ' primary' : ''}`} disabled={!enhancementEligible} onClick={() => { setImageVariant('enhanced'); setQcState(enhancementEligible ? 'pass' : 'fail'); }}>Use enhanced image</button>
                  <button type="button" className={`button${imageVariant === 'original' ? ' primary' : ''}`} onClick={() => { setImageVariant('original'); setQcState('fail'); setQcMsg('The original image remains underexposed. Enhance it or replace it before submission.'); }}>Use original image</button>
                  <small className="dash-note">Enhancement is an unvalidated viewing aid. The original remains unchanged and is stored for audit when the derivative is selected.</small>
                </div>}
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
          originalPhotoUrl={selectedCase.image_enhanced ? api.hw.imageUrl(selectedCase.id, 'original_photo') : undefined}
        />
      )}
    </div>
  );
}
