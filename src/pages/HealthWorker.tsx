import { LogoLoader } from '../components/LogoLoader';
import { Brand } from '../components/Brand';
import { AccessibilityBar } from '../components/AccessibilityBar';
import { CaptureOnboarding, captureGuideSeenKey } from '../components/CaptureOnboarding';
import { useState, useEffect, useCallback, useMemo, useRef, type FormEvent } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { useAuth } from '../auth-context';
import { api, type Case, type Eye, ApiError } from '../api';
import { useI18n } from '../i18n/I18nContext';
import { useR1Strings } from '../i18n/r1-strings';
import { generatePseudoId } from '../utils/pseudoId';
import ClinicalCaseQueue from '../components/ClinicalCaseQueue';
import { WorkspaceIcon } from '../components/WorkspaceIcon';
import CaseResultCard from '../components/CaseResultCard';
import ForwardCaseModal from '../components/ForwardCaseModal';
import HealthWorkerProfile from '../components/HealthWorkerProfile';
import { EyeCapture, emptyCapture, hasRequiredPhotos, passesOfflineQuality, type Capture } from '../components/EyeCapture';
import './offline-capture-panel.css';
import { draftMessage, queueDraftOperation, useDraftAutosave, useDraftRestore } from '../workspace-draft';

import {
  canRetry, deleteCapture, emptyIntake, enableOfflineCapture, offlineEnabled,
  deleteWorkspaceDraft, loadScreeningDraft, queuedCaptures, saveCapture, saveScreeningDraft, submitCapture, syncCapture,
  type QueuedCapture, type ScreeningDraft,
} from '../offline-capture';

export default function HealthWorker() {
  const { user, token, logout } = useAuth();
  const { t, lang } = useI18n();
  const r1 = useR1Strings();
  const navigate = useNavigate();
  const isProfile = useLocation().pathname === '/health-worker/profile';

  const [tab, setTab] = useState<'new' | 'cases'>('cases');
  const [guideOpen, setGuideOpen] = useState(() => {
    try { return localStorage.getItem(captureGuideSeenKey) !== 'yes'; }
    catch { return true; }
  });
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
  const [form, setForm] = useState(emptyIntake);
  const [capture, setCapture] = useState<Capture>(emptyCapture);
  const [processingPhoto, setProcessingPhoto] = useState(false);
  const [eyeError, setEyeError] = useState<{ side: Eye; message: string; issues: string[] }>();
  const [geocoding, setGeocoding] = useState(false);
  const [locationMatches, setLocationMatches] = useState<{ display_name: string; token: string }[]>([]);
  const [detectingLocation, setDetectingLocation] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitResult, setSubmitResult] = useState<Case | null>(null);
  const [submitError, setSubmitError] = useState('');

  const [online, setOnline] = useState(navigator.onLine);
  const [offlineReady, setOfflineReady] = useState(() => Boolean(user && offlineEnabled(user.id)));
  const [preparingOffline, setPreparingOffline] = useState(false);
  const [setupOpen, setSetupOpen] = useState(false);
  const [pending, setPending] = useState<QueuedCapture[]>([]);
  const [syncMessage, setSyncMessage] = useState('');
  const [syncBusy, setSyncBusy] = useState(false);
  const [editing, setEditing] = useState<ScreeningDraft['editing']>();
  const [submissionId, setSubmissionId] = useState('');
  const syncing = useRef(false);
  const owner = user?.id;
  const draftKey = owner == null ? null : `health_worker:${owner}:screening`;
  const loadDraft = useCallback((key: string) => loadScreeningDraft(key, owner!), [owner]);
  const savedDraft = useDraftRestore(draftKey, loadDraft);
  const [restoredKey, setRestoredKey] = useState<string>();
  useEffect(() => {
    if (!savedDraft) return;
    const value = savedDraft.data;
    setForm(value?.form ?? emptyIntake);
    setCapture(value?.capture ?? emptyCapture());
    setSubmissionId(value?.submissionId ?? '');
    setEditing(value?.editing);
    if (value) setTab('new');
    setRestoredKey(savedDraft.key);
  }, [savedDraft]);
  const draftReady = restoredKey === draftKey;
  const snapshot = useMemo<ScreeningDraft | null>(() => {
    if (!Object.values(form).some(Boolean) && !capture.right && !capture.left &&
        capture.mode === 'both' && !capture.reason && !capture.override && !submissionId) return null;
    return {form, capture, submissionId, editing};
  }, [form, capture, submissionId, editing]);
  const saveDraft = useCallback((key: string, value: ScreeningDraft) =>
    saveScreeningDraft(key, owner!, value), [owner]);
  const draftStatus = useDraftAutosave(draftReady ? draftKey : null, snapshot, saveDraft);
  const refresh = useCallback(() => {
    if (!navigator.onLine) { setLoading(false); return; }
    api.hw.cases()
      .then(data => { setHasLoaded(true); setCases(data); setLoadError(''); setSelectedCase(current => current ? data.find(c => c.id === current.id) ?? null : null); })
      .catch(err => setLoadError(lang === 'en' && err instanceof Error ? err.message : t.errLoadCases))
      .finally(() => setLoading(false));
  }, [lang, t.errLoadCases]);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 15000);
    return () => clearInterval(t);
  }, [refresh]);

  const reloadQueue = useCallback(async () => {
    if (owner != null) setPending(await queuedCaptures(owner));
  }, [owner]);

  const syncPending = useCallback(async () => {
    if (!offlineReady || owner == null || !token || !navigator.onLine || syncing.current ||
        localStorage.getItem('netra_jwt') !== token) return;
    syncing.current = true;
    const run = async () => {
      let uploaded = 0;
      let willRetry = false;
      for (const item of await queuedCaptures(owner)) {
        if (!navigator.onLine || localStorage.getItem('netra_jwt') !== token) break;
        if (item.issue) continue;
        try {
          await syncCapture(item, token);
          await deleteCapture(item.id);
          uploaded++;
        } catch (error) {
          if (error instanceof ApiError && [401, 403].includes(error.status)) break;
          if (canRetry(error)) { willRetry = true; break; }
          item.issue = lang === 'en' && error instanceof Error ? error.message : r1.offlineCheckBeforeSync;
          await saveCapture(item);
        }
      }
      if (uploaded || willRetry) {
        const message = [uploaded ? r1.offlineSyncedMsg(uploaded) : '', willRetry ? r1.offlineRetryMsg : ''];
        setSyncMessage(message.filter(Boolean).join(' '));
      }
      if (uploaded) refresh();
    };
    setSyncBusy(true);
    try {
      if (navigator.locks) await navigator.locks.request('netra-capture-sync-' + owner, run);
      else await run();
      await reloadQueue();
    } catch {
      setSyncMessage(r1.offlineQueueErr);
    } finally {
      setSyncBusy(false);
      syncing.current = false;
    }
  }, [offlineReady, owner, token, refresh, reloadQueue, lang, r1.offlineCheckBeforeSync, r1.offlineQueueErr, r1.offlineRetryMsg, r1.offlineSyncedMsg]);

  useEffect(() => {
    const disconnected = () => { setOnline(false); setTab('new'); };
    const connected = () => { setOnline(true); refresh(); void syncPending(); };
    window.addEventListener('offline', disconnected);
    window.addEventListener('online', connected);
    if (!navigator.onLine) disconnected();
    if (offlineReady) {
      void reloadQueue().catch(() => setSyncMessage(r1.offlineQueueErr));
      void syncPending();
    }
    const timer = window.setInterval(() => void syncPending(), 30000);
    return () => {
      window.removeEventListener('offline', disconnected);
      window.removeEventListener('online', connected);
      window.clearInterval(timer);
    };
  }, [offlineReady, refresh, reloadQueue, syncPending, r1.offlineQueueErr]);

  const prepareOffline = async () => {
    if (!user) return;
    setPreparingOffline(true);
    setSyncMessage('');
    try {
      await enableOfflineCapture(user);
      setOfflineReady(true);
      setSetupOpen(false);
      setSyncMessage(r1.offlineReadyMsg);
    } catch (error) {
      setSyncMessage(lang === 'en' && error instanceof Error ? error.message : r1.offlineSetupFailed);
    } finally {
      setPreparingOffline(false);
    }
  };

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
            setSubmitError(lang === 'en' && err instanceof Error ? err.message : t.errGeoLookupFail);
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
        setSubmitError(lang === 'en' && err instanceof Error ? err.message : t.errGeoLookupFail);
      }
    } finally {
      setGeocoding(false);
    }
  };

  const emailTrimmed = form.patient_email.trim();
  const emailLooksValid = !emailTrimmed || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailTrimmed.toLowerCase());
  const emailHasBreaks = /[\s\r\n]/.test(form.patient_email);
  const submitDisabled = submitting || processingPhoto || !hasRequiredPhotos(capture) ||
    !form.consent || (Boolean(emailTrimmed) && (!form.email_consent || !emailLooksValid));

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (submitting || processingPhoto || !hasRequiredPhotos(capture)) return;
    const saveForSync = !navigator.onLine ||
      (e.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'queue';
    if (!form.consent) { setSubmitError(t.errConsentRequired); return; }
    if (saveForSync && !offlineReady) { setSubmitError(r1.offlineEnableFirstErr); return; }
    if (!saveForSync && !form.place_token) { setSubmitError(t.errPlaceRequired); return; }
    if (emailTrimmed && (emailHasBreaks || !emailLooksValid)) {
      setSubmitError(t.errEmailInvalid);
      return;
    }
    if (emailTrimmed && !form.email_consent) {
      setSubmitError(t.errEmailConsentRequired);
      return;
    }
    if (owner == null) return;
    const id = editing?.id || submissionId || Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, '0')).join('');
    setSubmissionId(id);
    const item: QueuedCapture = {
      id, owner, form, capture: { ...capture, confirmed: true },
      createdAt: editing?.createdAt ?? Date.now(),
    };
    const resetForm = async () => {
      setForm(emptyIntake);
      setLocationMatches([]);
      setCapture(emptyCapture());
      setEditing(undefined);
      setSubmissionId('');
      if (draftKey) await queueDraftOperation(draftKey, () => deleteWorkspaceDraft(draftKey)).catch(() => {});
    };
    const queue = async () => {
      if (!passesOfflineQuality(capture)) {
        throw new Error(r1.offlineRetakeErr);
      }
      await saveCapture(item);
      await resetForm();
      setSyncMessage(r1.offlineSavedMsg);
      await reloadQueue();
      if (navigator.onLine && saveForSync) void syncPending();
    };
    setEyeError(undefined); setSubmitting(true); setSubmitError(''); setSubmitResult(null);
    try {
      if (saveForSync) { await queue(); return; }
      const result = await submitCapture(item);
      if (editing) {
        await deleteCapture(editing.id);
        await reloadQueue();
      }
      setSubmitResult(result);
      setSelectedCase(result);
      setTab('cases');
      refresh();
      await resetForm();
    } catch (err) {
      if (offlineReady && canRetry(err)) {
        try { await queue(); return; }
        catch (error) { err = error; }
      }
      const body = err instanceof ApiError ? err.body as { code?: string; eye?: string; error?: string; message?: string; qc?: { issue_codes?: string[] } } : undefined;
      if (body?.code === 'place_verification_required') {
        setForm(current => ({...current, place_token: ''}));
      }
      if (body?.code === 'duplicate_eye') {
        setCapture(prev => ({ ...prev, confirmed: false }));
      }
      const message = lang === 'en'
        ? body?.message || body?.error || (err instanceof Error ? err.message : t.errSubmitFailed)
        : body?.code === 'duplicate_eye' ? t.errDuplicateEye
        : body?.qc?.issue_codes?.length ? t.errRetakeSuffix : t.errSubmitFailed;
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
      setLoadError(lang === 'en' && err instanceof Error ? err.message : t.errPdfFailed);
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
      setLoadError(lang === 'en' && err instanceof Error ? err.message : t.errCaseOpenFailed);
    } finally {
      setOpeningCase(false);
    }
  };

  const handleLogout = async () => {
    setSigningOut(true);
    await logout();
    navigate('/login');
  };

  function closeGuide() {
    setGuideOpen(false);
    try { localStorage.setItem(captureGuideSeenKey, 'yes'); }
    catch { /* The guide remains replayable without storage. */ }
  }

  const hasSyncableCaptures = pending.some(item => !item.issue);
  const queueIsSyncing = syncBusy && pending.length > 0;

  return (
    <div className="dash-root clinical-workspace" lang={lang}>
      <a className="r5-skip-link" href="#hw-main">{t.skipToMain}</a>

      {/* Sidebar */}
      <aside className="dash-sidebar">
        <Link to="/" className="brand dash-brand">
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
        <AccessibilityBar onReplayGuide={() => setGuideOpen(true)} />
        {guideOpen && <CaptureOnboarding onClose={closeGuide} onStart={() => {
          closeGuide();
          setTab('new');
          if (isProfile) navigate('/health-worker');
        }} />}

        <p className="dash-alert" role="note">{t.workspaceAlert}</p>
        {online && loadError && <p className="dash-error" role="alert">{loadError}</p>}
        {!isProfile && <section className="offline-capture-panel" aria-labelledby="offline-capture-title">
          <div className="offline-capture-header">
            <div className="offline-capture-heading">
              <span className="offline-capture-icon"><WorkspaceIcon name="upload" /></span>
              <div>
                <h2 id="offline-capture-title">{r1.offlineTitle}</h2>
                <p>{!online ? r1.offlineYouAreOffline : offlineReady ? r1.offlineReadyMsg : r1.offlineSetupPrompt}</p>
              </div>
            </div>
            <button className="button" type="button" disabled={!online || preparingOffline} onClick={() => setSetupOpen(true)}>
              {offlineReady ? r1.offlineRefreshBtn : r1.offlineEnableBtn}
            </button>
          </div>
          {setupOpen && <dialog open aria-labelledby="offline-setup-title" className="offline-capture-setup">
            <h3 id="offline-setup-title">{r1.offlineModalTitle}</h3>
            <p>{r1.offlineModalDesc}</p>
            <div className="offline-capture-actions">
              <button type="button" className="button primary" disabled={preparingOffline || !online} onClick={() => void prepareOffline()}>
                {preparingOffline ? r1.offlineDownloading : r1.offlineDownloadBtn}
              </button>
              <button type="button" className="button" disabled={preparingOffline} onClick={() => setSetupOpen(false)}>{t.cancel}</button>
            </div>
          </dialog>}
          {pending.length > 0 && <div className="offline-capture-queue" data-syncing={queueIsSyncing}>
            <div className="offline-capture-toolbar">
              <h3>{r1.savedCapturesTitle(pending.length)}</h3>
              <button type="button" className="button primary offline-capture-sync"
                disabled={!online || syncBusy || !hasSyncableCaptures} onClick={() => void syncPending()}>
                <WorkspaceIcon name="sync" />
                {queueIsSyncing ? r1.syncingBtn : r1.syncNowBtn}
              </button>
            </div>
            {queueIsSyncing && <div className="offline-capture-progress" aria-hidden="true" />}
            <ul className="offline-capture-list" role="list" aria-busy={queueIsSyncing}>
              {pending.map(item => <li key={item.id}>
                <div className="offline-capture-row">
                  <strong>{item.form.screening_patient_id}</strong>
                  <span className="offline-capture-state" data-attention={Boolean(item.issue)}>
                    {item.issue ? r1.needsAttention : r1.pendingSync}
                  </span>
                </div>
                {item.issue && <div className="offline-capture-review">
                  <p>{lang === 'en' ? item.issue : r1.offlineCheckBeforeSync}</p>
                  <button type="button" className="button" disabled={submitting || syncBusy || !!editing}
                    onClick={() => {
                      setEditing(item); setForm(item.form); setCapture({...item.capture, confirmed: false});
                      setLocationMatches([]); setSubmitError(''); setEyeError(undefined); setTab('new');
                    }}>{r1.reviewCaptureBtn}</button>
                </div>}
              </li>)}
            </ul>
          </div>}
          <div role="status">
            {queueIsSyncing ? <span className="sr-only">{r1.syncingBtn}</span>
              : syncMessage && <p className="offline-capture-message">{syncMessage}</p>}
          </div>
        </section>}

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
            {tab === 'new' && !draftReady && <LogoLoader label="Restoring screening draft…" />}
            {tab === 'new' && draftReady && (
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
                        {r1.pseudoIdLabel}
                        <div className="r1-pseudo-row">
                          <input type="text" required minLength={3} maxLength={40} pattern={String.raw`[A-Za-z0-9][A-Za-z0-9_\x2d]{2,39}`}
                            value={form.screening_patient_id} onChange={e => setForm(f => ({...f, screening_patient_id: e.target.value}))} />
                          <button
                            type="button"
                            className="button"
                            onClick={() => {
                              setForm(f => ({ ...f, screening_patient_id: generatePseudoId() }));
                              setCapture(prev => prev.confirmed ? { ...prev, confirmed: false } : prev);
                            }}
                          >
                            {r1.generateIdBtn}
                          </button>
                        </div>
                        <small className="field-hint">{r1.pseudoIdHint}</small>
                      </label>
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
                            disabled={!online || detectingLocation || geocoding}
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
                          max={form.patient_age || 120}
                          required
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
                        disabled={!online || geocoding || detectingLocation}
                      >
                        {geocoding ? t.findingVillage : `🔍 ${t.findVillageBtn}`}
                      </button>
                    </div>

                    {!online && <p className="dash-note">{r1.offlineVillageNote}</p>}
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
                      onProcessingChange={setProcessingPhoto}
                      value={capture}
                      error={eyeError}
                      busy={submitting}
                      offline={!online}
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
                    <p className="dash-note" role="status">{draftMessage(draftStatus, Boolean(snapshot && savedDraft?.data), savedDraft?.error)}</p>
                    <small id="capture-confirmation-note" className="dash-note">{t.captureConfirmationNote}</small>

                    <div className="form-actions">
                      <button
                        type="submit"
                        id="hw-submit-btn"
                        value={online ? 'upload' : 'queue'}
                        className="button primary"
                        aria-describedby="capture-confirmation-note"
                        disabled={submitDisabled}
                      >
                        {submitting ? t.submittingBtn : online ? t.submitBtn : r1.saveForSyncBtn}
                      </button>
                      {online && offlineReady && <button type="submit" className="button" value="queue"
                        aria-describedby="capture-confirmation-note"
                        disabled={submitDisabled}>
                        {r1.saveForSyncBtn}
                      </button>}
                      {editing && <button type="button" className="button" onClick={() => {
                        setEditing(undefined); setForm(emptyIntake); setCapture(emptyCapture()); setSubmissionId('');
                        setLocationMatches([]); setSubmitError(''); setEyeError(undefined);
                      }}>{r1.closeQueuedBtn}</button>}
                      <small className="dash-note">{r1.offlineSubmitNote}</small>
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
