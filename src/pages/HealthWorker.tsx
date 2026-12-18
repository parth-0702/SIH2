import { LogoLoader } from '../components/LogoLoader';
import { Brand } from '../components/Brand';
import { AccessibilityBar } from '../components/AccessibilityBar';
import { useState, useEffect, type FormEvent } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../auth-context';
import { api, type Case, type Eye, ApiError } from '../api';
import { useI18n } from '../i18n/I18nContext';
import ClinicalCaseQueue from '../components/ClinicalCaseQueue';
import { WorkspaceIcon } from '../components/WorkspaceIcon';
import CaseResultCard from '../components/CaseResultCard';
import ForwardCaseModal from '../components/ForwardCaseModal';
import HealthWorkerProfile from '../components/HealthWorkerProfile';
import { EyeCapture, emptyCapture, appendCapture, type Capture } from '../components/EyeCapture';

export default function HealthWorker() {
  const { user, logout } = useAuth();
  const { t, lang } = useI18n();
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
  const [forwardCase, setForwardCase] = useState<Case | null>(null);
  const [forwardSuccess, setForwardSuccess] = useState('');
  const [online, setOnline] = useState<boolean>(() => (typeof navigator === 'undefined' ? true : navigator.onLine));

  // Form state
  const [form, setForm] = useState({
    patient_name: '', patient_mobile: '', patient_place: '',
    patient_age: '', diabetes_duration: '', place_token: '', consent: false, patient_email: '', email_consent: false,
  });
  const [capture, setCapture] = useState<Capture>(emptyCapture);
  const [eyeError, setEyeError] = useState<{ side: Eye; message: string; issues: string[] }>();
  const [geocoding, setGeocoding] = useState(false);
  const [locationMatches, setLocationMatches] = useState<{ display_name: string; token: string }[]>([]);
  const [detectingLocation, setDetectingLocation] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitResult, setSubmitResult] = useState<Case | null>(null);
  const [submitError, setSubmitError] = useState('');

  const refresh = () => {
    api.hw.cases()
      .then(data => {
        setHasLoaded(true);
        setCases(data);
        setLoadError('');
        setSelectedCase(current => current ? data.find(c => c.id === current.id) ?? null : null);
      })
      .catch(err => setLoadError(err instanceof Error ? err.message : t.errLoadCases))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 15000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const handleOnline = () => {
      setOnline(true);
      refresh();
    };
    const handleOffline = () => {
      setOnline(false);
    };
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  const handleUseCurrentLocation = () => {
    if (!navigator.geolocation) {
      setSubmitError(t.errGeoUnsupported);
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
          patient_place: t.findingLocationName,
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
            setSubmitError(t.errGeoForbidden);
          } else {
            setSubmitError(err instanceof Error ? err.message : t.errGeoLookupFail);
          }
        } finally {
          setDetectingLocation(false);
        }
      },
      (error) => {
        setDetectingLocation(false);
        let msg = t.errGeoGeneric;
        if (error.code === error.PERMISSION_DENIED) {
          msg = t.errGeoDenied;
        } else if (error.code === error.POSITION_UNAVAILABLE) {
          msg = t.errGeoUnavailable;
        } else if (error.code === error.TIMEOUT) {
          msg = t.errGeoTimeout;
        }
        setSubmitError(msg);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
    );
  };

  const findPatientPlace = async () => {
    if (form.patient_place.trim().length < 3) {
      setSubmitError(t.errGeoLookupShort);
      return;
    }
    setGeocoding(true);
    setSubmitError('');
    setLocationMatches([]);
    try {
      const result = await api.hw.geocode(form.patient_place);
      setLocationMatches(result.results);
      if (!result.results.length) setSubmitError(t.errGeoNoMatch);
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setSubmitError(t.errGeoForbidden);
      } else {
        setSubmitError(err instanceof Error ? err.message : t.errGeoLookupFail);
      }
    } finally {
      setGeocoding(false);
    }
  };

  const emailTrimmed = form.patient_email.trim();
  const emailLooksValid = !emailTrimmed || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailTrimmed.toLowerCase());
  const emailHasBreaks = /[\s\r\n]/.test(form.patient_email);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!form.consent) { setSubmitError(t.errConsentRequired); return; }
    if (!form.place_token) { setSubmitError(t.errPlaceRequired); return; }
    if (emailTrimmed && (emailHasBreaks || !emailLooksValid)) {
      setSubmitError(t.errEmailInvalid);
      return;
    }
    if (emailTrimmed && !form.email_consent) {
      setSubmitError(t.errEmailConsentRequired);
      return;
    }
    if (!navigator.onLine) {
      setSubmitError(t.offlineBanner);
      return;
    }
    setEyeError(undefined);
    setSubmitting(true);
    setSubmitError('');
    setSubmitResult(null);
    try {
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => fd.append(k, String(v)));
      fd.set('patient_email_consent', String(form.email_consent));
      appendCapture(fd, capture);
      const result = await api.hw.submit(fd);
      setSubmitResult(result);
      setSelectedCase(result);
      setTab('cases');
      refresh();
      setForm({ patient_name: '', patient_mobile: '', patient_place: '', patient_age: '', diabetes_duration: '', place_token: '', consent: false, patient_email: '', email_consent: false });
      setLocationMatches([]);
      setCapture(emptyCapture());
    } catch (err) {
      const body = err instanceof ApiError ? err.body as { code?: string; eye?: string; error?: string; message?: string; qc?: { issue_codes?: string[] } } : undefined;
      if (body?.code === 'duplicate_eye') {
        setCapture(prev => ({ ...prev, confirmed: false }));
      }
      const message = body?.message || body?.error || (err instanceof Error ? err.message : t.errSubmitFailed);
      if (body?.eye === 'left' || body?.eye === 'right') {
        const issues = body.qc?.issue_codes ?? [];
        setEyeError({ side: body.eye, message, issues });
      }
      setSubmitError(body?.eye ? `${body.eye === 'right' ? t.rightWord : t.leftWord}: ${message}` : message);
    } finally {
      setSubmitting(false);
    }
  };

  const downloadPdf = async (caseId: string) => {
    setDownloadingReport(true);
    try {
      await api.hw.downloadPdf(caseId);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : t.errPdfFailed);
    } finally {
      setDownloadingReport(false);
    }
  };

  const openCase = async (id: string) => {
    setOpeningCase(true);
    try {
      const c = await api.hw.caseDetail(id);
      setSelectedCase(c);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : t.errCaseOpenFailed);
    } finally {
      setOpeningCase(false);
    }
  };

  const handleLogout = async () => {
    setSigningOut(true);
    await logout();
    navigate('/login');
  };

  return (
    <div className="dash-root clinical-workspace" lang={lang}>
      <a className="r5-skip-link" href="#hw-main">{t.skipToMain}</a>

      {/* Sidebar */}
      <aside className="dash-sidebar">
        <Link to="/" className="brand dash-brand" aria-label="Netra-Screen">
          <Brand />
        </Link>
        <div className="dash-user">
          <div className="dash-user-avatar" aria-hidden="true">{user?.name[0]}</div>
          <div>
            <strong>{user?.name}</strong>
            <small>{user?.place_name}</small>
          </div>
        </div>
        <nav className="dash-nav" aria-label={t.navAriaLabel}>
          <button
            type="button"
            aria-current={!isProfile && tab === 'cases' ? 'page' : undefined}
            className={!isProfile && tab === 'cases' ? 'active' : ''}
            onClick={() => { setTab('cases'); if (isProfile) navigate('/health-worker'); }}
          >
            <WorkspaceIcon name="cases" /> {t.navCases}
          </button>
          <button
            type="button"
            aria-current={!isProfile && tab === 'new' ? 'page' : undefined}
            className={!isProfile && tab === 'new' ? 'active' : ''}
            onClick={() => { setTab('new'); setSubmitResult(null); if (isProfile) navigate('/health-worker'); }}
          >
            <WorkspaceIcon name="plus" /> {t.navNew}
          </button>
          <button
            type="button"
            aria-current={isProfile ? 'page' : undefined}
            className={isProfile ? 'active' : ''}
            onClick={() => navigate('/health-worker/profile')}
          >
            <WorkspaceIcon name="patient" /> {t.navProfile}
          </button>
        </nav>
        <div className="dash-sidebar-footer">
          <p className="dash-disclaimer">
            {t.disclaimerLine1}<br />{t.disclaimerLine2}<br />{t.disclaimerLine3}
          </p>
          <button type="button" className="dash-logout" onClick={handleLogout}>{t.signOut}</button>
        </div>
      </aside>

      {openingCase && <LogoLoader fullscreen label={t.openingCase} />}
      {submitting && <LogoLoader fullscreen labels={t.loadingSteps} />}
      {downloadingReport && <LogoLoader fullscreen label={t.preparingPdf} />}
      {signingOut && <LogoLoader fullscreen label={t.signingOut} />}

      {/* Main content */}
      <main id="hw-main" className="dash-main" tabIndex={-1}>
        <AccessibilityBar />

        {!online && (
          <div className="r5-offline-banner" role="alert">
            <span>{t.offlineBanner}</span>
          </div>
        )}

        <p className="dash-alert" role="note">{t.workspaceAlert}</p>
        {loadError && <p className="dash-error" role="alert">{loadError}</p>}

        {isProfile ? (
          <HealthWorkerProfile />
        ) : (
          <>
            {/* ── My Cases ── */}
            {tab === 'cases' && (
              <div className="dash-section">
                <div className="dash-section-header">
                  <div>
                    <span className="queue-eyebrow">{t.eyebrow}</span>
                    <h1>{t.casesTitle}</h1>
                    <p className="queue-subtitle">{t.casesSubtitle}</p>
                  </div>
                  <button type="button" className="button primary" onClick={() => setTab('new')}>
                    <WorkspaceIcon name="plus" /> {t.newScreeningBtn}
                  </button>
                </div>

                {submitResult && (
                  <div className="dash-alert dash-alert-success" role="status">
                    ✓ {t.caseSubmittedPrefix} {submitResult.notification}
                  </div>
                )}
                {forwardSuccess && (
                  <div className="dash-alert dash-alert-success" role="status">{forwardSuccess}</div>
                )}

                <ClinicalCaseQueue
                  error={!hasLoaded ? loadError : ''}
                  onRetry={() => { setLoading(true); refresh(); }}
                  cases={cases}
                  loading={loading}
                  onOpen={openCase}
                  role="health_worker"
                />
              </div>
            )}

            {/* ── New Screening Form ── */}
            {tab === 'new' && (
              <div className="dash-section">
                <div className="dash-section-header">
                  <div>
                    <span className="queue-eyebrow">{t.eyebrow}</span>
                    <h1>{t.newTitle}</h1>
                    <p className="queue-subtitle">{t.newSubtitle}</p>
                  </div>
                  <span className="queue-role-tag">{t.patientIntakeTag}</span>
                </div>
                <form
                  className="screening-form"
                  onSubmit={handleSubmit}
                  onChange={event => {
                    if ((event.target as HTMLElement).closest('.intake-panel:not(.upload-section)')) {
                      setCapture(prev => prev.confirmed ? { ...prev, confirmed: false } : prev);
                    }
                  }}
                >
                  <section className="intake-panel" aria-labelledby="patient-details-title">
                    <div className="intake-heading">
                      <span>01</span>
                      <div>
                        <h2 id="patient-details-title">{t.step1Title}</h2>
                        <p>{t.step1Hint}</p>
                      </div>
                      <WorkspaceIcon name="patient" />
                    </div>
                    <div className="form-grid-2">
                      <label className="dash-label">
                        {t.patientName}
                        <input
                          type="text"
                          required
                          value={form.patient_name}
                          onChange={e => setForm(f => ({ ...f, patient_name: e.target.value }))}
                        />
                      </label>
                      <label className="dash-label">
                        {t.patientMobile}
                        <input
                          type="tel"
                          required
                          pattern="[0-9]{10}"
                          inputMode="numeric"
                          value={form.patient_mobile}
                          onChange={e => setForm(f => ({ ...f, patient_mobile: e.target.value }))}
                        />
                      </label>
                      <label className="dash-label">
                        {t.patientEmail}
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
                        <small className="field-hint">{t.patientEmailHint}</small>
                        {emailTrimmed && (emailHasBreaks || !emailLooksValid) && (
                          <small className="field-error" role="alert">{t.patientEmailInvalid}</small>
                        )}
                      </label>
                      {emailTrimmed ? (
                        <label className="consent-label">
                          <input
                            type="checkbox"
                            checked={form.email_consent}
                            onChange={e => setForm(f => ({ ...f, email_consent: e.target.checked }))}
                          />
                          <span>{t.patientEmailConsent}</span>
                        </label>
                      ) : null}
                      <label className="dash-label">
                        {t.patientPlace}
                        <div className="r5-place-input-row">
                          <input
                            type="text"
                            required
                            placeholder={t.patientPlacePlaceholder}
                            value={form.patient_place}
                            onChange={e => {
                              setForm(f => ({ ...f, patient_place: e.target.value, place_token: '' }));
                              setLocationMatches([]);
                            }}
                          />
                          <button
                            type="button"
                            className="button"
                            title={t.useCurrentLocation}
                            onClick={handleUseCurrentLocation}
                            disabled={detectingLocation || geocoding}
                          >
                            {detectingLocation ? `📍 ${t.detectingLocation}` : `📍 ${t.useCurrentLocation}`}
                          </button>
                        </div>
                      </label>
                      <label className="dash-label">
                        {t.patientAge}
                        <input
                          type="number"
                          min="1"
                          max="120"
                          required
                          inputMode="numeric"
                          value={form.patient_age}
                          onChange={e => setForm(f => ({ ...f, patient_age: e.target.value }))}
                        />
                      </label>
                      <label className="dash-label">
                        {t.diabetesDuration}
                        <input
                          type="number"
                          min="0"
                          inputMode="numeric"
                          value={form.diabetes_duration}
                          onChange={e => setForm(f => ({ ...f, diabetes_duration: e.target.value }))}
                        />
                      </label>
                    </div>

                    <div className="profile-location-action" style={{ display: 'flex', flexWrap: 'wrap', gap: '10px', alignItems: 'center', marginTop: '12px' }}>
                      <button
                        type="button"
                        className="button"
                        onClick={findPatientPlace}
                        disabled={geocoding || detectingLocation}
                      >
                        {geocoding ? t.findingVillage : `🔍 ${t.findVillageBtn}`}
                      </button>
                    </div>

                    {locationMatches.length > 0 && (
                      <div className="place-matches" role="group" aria-label={t.selectMatchingLocation}>
                        <strong>{t.selectMatchingLocation}</strong>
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
                        <small>{t.osmAttribution}</small>
                      </div>
                    )}

                    {form.place_token && (
                      <div style={{ marginTop: '12px' }}>
                        <p className="profile-saved" role="status" style={{ margin: 0 }}>
                          {t.locationConfirmed}
                        </p>
                      </div>
                    )}
                  </section>

                  {/* Photo upload */}
                  <section className="upload-section intake-panel" aria-labelledby="retinal-image-title">
                    <div className="intake-heading">
                      <span>02</span>
                      <div>
                        <h2 id="retinal-image-title">{t.step2Title}</h2>
                        <p>{t.step2Hint}</p>
                      </div>
                      <WorkspaceIcon name="eye" />
                    </div>
                    <EyeCapture
                      value={capture}
                      error={eyeError}
                      busy={submitting}
                      onChange={next => {
                        setCapture(next);
                        setSubmitError('');
                        if (eyeError && (next.mode !== capture.mode || next[eyeError.side] !== capture[eyeError.side])) {
                          setEyeError(undefined);
                        }
                      }}
                    />
                  </section>

                  <section className="intake-confirmation" aria-label={t.consentTitle}>
                    <label className="consent-label">
                      <input
                        type="checkbox"
                        required
                        checked={form.consent}
                        onChange={e => setForm(f => ({ ...f, consent: e.target.checked }))}
                      />
                      <span>
                        {t.consentText}{' '}
                        <strong>{t.consentRequiredTag}</strong>
                      </span>
                    </label>

                    {submitError && <p className="dash-error" role="alert">{submitError}</p>}

                    <div className="form-actions">
                      <button
                        type="submit"
                        id="hw-submit-btn"
                        className="button primary"
                        disabled={submitting || !capture.confirmed || !form.consent || (Boolean(emailTrimmed) && !form.email_consent) || (Boolean(emailTrimmed) && !emailLooksValid)}
                      >
                        {submitting ? t.submittingBtn : t.submitBtn}
                      </button>
                      <small className="dash-note">{t.submitNote}</small>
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
              `${t.caseForwardedPrefix} ${doctorName}.${updated.warning ? ` ${updated.warning}` : ''}`
            );
            refresh();
          }}
        />
      )}
    </div>
  );
}
