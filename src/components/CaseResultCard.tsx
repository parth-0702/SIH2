import { SCAN_REPORT } from '../i18n/scan-report';
import { ScoreDetails } from './ScoreDetails';
import { labels, sides } from './EyeCapture';
import { LoadingImage, type LoadingImageStatus } from './LoadingImage';
import { LogoLoader } from './LogoLoader';
import { Link } from 'react-router-dom';
import { useCallback, useEffect, useRef, useState } from 'react';
import './case-detail.css';
import { api, downloadAuthenticatedBlob, BASE, type Case, type CaseAppointment } from '../api';
import { GRADE_COLORS, formatDate, urgencyBadge, confLabel } from '../dash-utils';
import { useI18n } from '../i18n/I18nContext';
import { SavedCarePlan } from './SavedCarePlan';
import { WalkthroughRecorder } from './WalkthroughRecorder';
import { ListenToAlert } from './ListenToAlert';

interface Props {
  c: Case;
  role: 'health_worker' | 'doctor';
  onClose: () => void;
  onPdf?: () => void;
  photoUrl: string;
  heatmapUrl: string;
  originalPhotoUrl?: string;
  onReview?: () => void;
  onForward?: () => void;
  onTransfer?: () => void;
  onCancelTransfer?: () => void | Promise<void>;
  onCaseUpdated?: (updated: Case) => void;
}

const TIMELINE_EVENTS = new Set([
  'forwarded', 'transfer_requested', 'transfer_accepted', 'transfer_declined',
  'transfer_cancelled', 'transfer_expired', 'doctor_assigned', 'submitted',
  'email_notification', 'email_opt_out', 'patient_contact_updated',
]);

function maskEmail(email: string): string {
  const [local, domain] = email.split('@');
  if (!domain) return '***';
  const head = local.slice(0, 1) || '*';
  return `${head}***@${domain}`;
}

export function classifyCaseAlert(c: Case): { phraseId: 'result_urgent' | 'result_uncertain' | 'result_routine' | 'result_normal'; tone: 'urgent' | 'uncertain' | 'routine' | 'normal' } {
  const grade = c.doctor_grade ?? c.ai_grade ?? 0;
  if (c.uncertainty?.flagged || (c.uncertain_eyes && c.uncertain_eyes.length > 0)) {
    return { phraseId: 'result_uncertain', tone: 'uncertain' };
  }
  if (grade >= 3 || (c.urgent && c.severity_priority !== false)) {
    return { phraseId: 'result_urgent', tone: 'urgent' };
  }
  if (c.urgent && c.severity_priority === false) {
    return { phraseId: 'result_uncertain', tone: 'uncertain' };
  }
  if (grade >= 1) {
    return { phraseId: 'result_routine', tone: 'routine' };
  }
  return { phraseId: 'result_normal', tone: 'normal' };
}

export default function CaseResultCard({
  c: record, role, onClose, onPdf, photoUrl, heatmapUrl, originalPhotoUrl, onReview, onForward, onTransfer, onCancelTransfer, onCaseUpdated,
}: Props) {
  const { t, lang, gradeLabel, statusLabel, dateLocale } = useI18n();
  const km = (value: number) => t.forwardDistanceKm(value.toFixed(1));
  const isHw = role === 'health_worker';
  const [chosen, choose] = useState(record.primary_eye);
  const eye = chosen && record.eyes?.[chosen] ? chosen : record.primary_eye;
  const c = eye && record.eyes?.[eye]
    ? { ...record, ...record.eyes[eye], urgent: record.urgent, doctor_grade: record.eye_grades?.[eye] }
    : record;
  if (eye) {
    const service = role === 'doctor' ? api.doc : api.hw;
    photoUrl = service.imageUrl(c.id, 'photo') + '&eye=' + eye;
    heatmapUrl = service.imageUrl(c.id, 'heatmap') + '&eye=' + eye;
    originalPhotoUrl = service.imageUrl(c.id, 'original_photo') + '&eye=' + eye;
  }

  const [cancellingTransfer, setCancellingTransfer] = useState(false);
  const [editingEmail, setEditingEmail] = useState(false);
  const [emailDraft, setEmailDraft] = useState(c.patient_email || '');
  const [emailConsentDraft, setEmailConsentDraft] = useState(Boolean(c.email_consent || c.patient_email_consent));
  const [emailBusy, setEmailBusy] = useState(false);
  const [emailError, setEmailError] = useState('');
  const [referralError, setReferralError] = useState(false);
  const [appointmentDraft, setAppointmentDraft] = useState<CaseAppointment | null>(null);
  const [appointmentSaving, setAppointmentSaving] = useState(false);
  const [appointmentError, setAppointmentError] = useState('');
  const legacyDate = record.care_plan?.plan.follow_up_date;
  const appointment = record.next_appointment ??
    (typeof legacyDate === 'string' && legacyDate ? {date: legacyDate, notes: ''} : null);
  const [showHeatmap, setShowHeatmap] = useState(false);
  const [showWalkthrough, setShowWalkthrough] = useState(false);
  const [hasWalkthrough, setHasWalkthrough] = useState(false);
  const [invitationStatus, setInvitationStatus] = useState(c.invitation_status);
  const [retryBusy, setRetryBusy] = useState(false);
  const [retryError, setRetryError] = useState('');
  const [gradcamBaseStatus, setGradcamBaseStatus] = useState<LoadingImageStatus>('loading');
  const [gradcamOverlayStatus, setGradcamOverlayStatus] = useState<LoadingImageStatus>('loading');
  const grade = c.doctor_grade ?? c.ai_grade ?? 0;
  const gradeColor = GRADE_COLORS[grade] ?? '#888';
  const hasRealModelOutput = c.model_mode === 'trained' && (c.explanation_type === 'gradcam' || c.explanation_type === 'retina_bounded_gradcam' || c.explanation_type === 'retina_bounded_gradcam_v2');
  const { tone } = classifyCaseAlert(c);
  const alertText = {
    urgent: t.voiceAlertUrgent, uncertain: t.voiceAlertUncertain,
    routine: t.voiceAlertRoutine, normal: t.voiceAlertNormal,
  }[tone];
  const hasTieredGradcam = c.explanation_type === 'retina_bounded_gradcam_v2';
  const gradcamReady = gradcamBaseStatus === 'ready' && gradcamOverlayStatus === 'ready';
  const gradcamLoading = gradcamBaseStatus === 'loading' || gradcamOverlayStatus === 'loading';
  const updateGradcamBaseStatus = useCallback((status: LoadingImageStatus) => setGradcamBaseStatus(status), []);
  const updateGradcamOverlayStatus = useCallback((status: LoadingImageStatus) => setGradcamOverlayStatus(status), []);

  const formatLocalDate = (iso: string) => {
    if (!isHw) return formatDate(iso);
    if (!iso) return '—';
    const utc = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(iso) ? iso.replace(' ', 'T') + 'Z' : iso;
    return new Date(utc).toLocaleString(dateLocale, {
      day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    });
  };

  useEffect(() => {
    setGradcamBaseStatus('loading');
    setGradcamOverlayStatus('loading');
  }, [c.id, photoUrl, heatmapUrl]);
  const [linkState, setLinkState] = useState<'checking' | 'expired' | 'active' | 'unknown'>('checking');
  const [refreshLink, setRefreshLink] = useState(0);
  useEffect(() => {
    setInvitationStatus(c.invitation_status);
    setRetryError('');
  }, [c.id, c.invitation_status]);
  useEffect(() => {
    if (role !== 'doctor' || c.status === 'Pending' || invitationStatus !== 'sent') return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    setLinkState('checking');
    api.doc.invitationInfo(c.id).then(info => {
      if (cancelled) return;
      setInvitationStatus(info.status);
      setLinkState(info.can_retry ? 'expired' : 'active');
      if (info.expires_at) {
        const delay = Date.parse(info.expires_at) - Date.now();
        timer = setTimeout(() => setRefreshLink(n => n + 1), Math.min(86400000, Math.max(60000, delay + 1000)));
      }
    }).catch(() => { if (!cancelled) setLinkState('unknown'); });
    return () => { cancelled = true; clearTimeout(timer); };
  }, [c.id, c.status, role, invitationStatus, refreshLink]);
  useEffect(() => {
    if (role !== 'doctor' || record.simulated) return;
    let active = true;
    api.doc.walkthrough(record.id)
      .then(res => { if (active) setHasWalkthrough(Boolean(res.walkthrough)); })
      .catch(() => {});
    return () => { active = false; };
  }, [role, record.id, record.simulated, record.status]);
  useEffect(() => {
    setEmailDraft(c.patient_email || '');
    setEmailConsentDraft(Boolean(c.email_consent || c.patient_email_consent));
  }, [c.id, c.patient_email, c.email_consent, c.patient_email_consent]);

  const notificationsOn = Boolean(
    c.patient_email && (c.email_consent || c.patient_email_consent) && !c.email_opt_out
  );

  const savePatientEmail = async (remove = false) => {
    setEmailBusy(true);
    setEmailError('');
    try {
      const updated = await api.hw.updatePatientContact(c.id, remove
        ? { patient_email: null, email_consent: false }
        : { patient_email: emailDraft.trim(), email_consent: emailConsentDraft });
      setEditingEmail(false);
      onCaseUpdated?.(updated);
    } catch (err) {
      setEmailError(lang === 'en' && err instanceof Error ? err.message : t.profileErrSave);
    } finally {
      setEmailBusy(false);
    }
  };

  const renderStatus = (status: string) => {
    const cls = status === 'Pending' ? 'badge-pending' : status === 'Reviewed' ? 'badge-reviewed' : 'badge-referred';
    return <span className={`badge ${cls}`}>{isHw ? statusLabel(status) : status}</span>;
  };

  const sideLabel = (side: 'right' | 'left') => (isHw ? (side === 'right' ? t.rightEyeLabel : t.leftEyeLabel) : labels[side]);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  return (
    <dialog ref={dialog} className="case-detail" aria-label={isHw ? t.caseDetailAria : 'Case detail'}
      onCancel={e => { e.preventDefault(); if (!showWalkthrough) onClose(); }}
      onClick={e => { if (e.target === e.currentTarget && !showWalkthrough) onClose(); }}>
      <div className="modal-card">
        <div className="modal-header">
          <div>
            <h2 className="modal-title">{c.patient_name}</h2>
            <div className="modal-meta">
              {c.screening_patient_id && <>{c.screening_patient_id} · </>}
              {c.patient_place} · {isHw ? t.ageMeta(c.patient_age) : `Age ${c.patient_age}`} · {formatLocalDate(c.submitted_at)}
            </div>
          </div>
          <div className="modal-header-right">
            {c.urgent && c.severity_priority === false
              ? <span className="badge badge-urgent">{isHw ? t.badgePriorityReview : 'Priority review'}</span>
              : (c.urgent ? <span className="badge badge-urgent">{isHw ? t.badgeUrgent : urgencyBadge(c.urgent)}</span> : null)}
            {renderStatus(c.status)}
            {c.forwarded_at ? (
              <span className="badge badge-forwarded">
                {(c.forward_count ?? 1) > 1
                  ? (isHw ? t.badgeForwardedCount(c.forward_count ?? 1) : `Forwarded ${c.forward_count} times`)
                  : (isHw ? t.badgeForwarded : 'Forwarded')}
              </span>
            ) : null}
            {c.transferred_at ? (
              <span className="badge badge-forwarded">
                {isHw ? t.badgeTransferredFrom(c.transferred_from_doctor_name || '') : `Transferred from ${c.transferred_from_doctor_name || 'doctor'}`}
              </span>
            ) : null}
            {c.simulated ? <span className="badge badge-sim">{isHw ? t.badgeSimulated : 'SIMULATED'}</span> : null}
            <button type="button" className="modal-close" onClick={onClose} aria-label={isHw ? t.close : 'Close'}>✕</button>
          </div>
        </div>

        <p className="dash-alert">
          {hasRealModelOutput
            ? (isHw ? t.realModelNotice('') : 'AI Screening Aid — Requires doctor review; not a diagnosis.')
            : (isHw ? t.legacyModelNotice : 'LEGACY PLACEHOLDER OUTPUT. These values are not clinical predictions.')}
        </p>

        {isHw && hasRealModelOutput && !c.simulated && c.status === 'Pending' && (
          <section className={`r5-voice-alert is-${tone}`} aria-label={t.voiceAlertTitle}>
            <p>{alertText}</p>
            <ListenToAlert clips={[tone]} message={alertText} />
          </section>
        )}

        {eye && (
          <section aria-label={isHw ? t.selectRetinalImageAria : 'Select retinal image'}>
            <div className="image-choice-actions">
              {sides.map(side => {
                const scan = record.eyes?.[side];
                return scan && (
                  <button
                    key={side}
                    type="button"
                    aria-pressed={side === eye}
                    className={side === eye ? 'button primary' : 'button'}
                    onClick={() => choose(side)}
                  >
                    {sideLabel(side)} · {isHw ? t.aiShort : 'AI'} {scan.ai_grade}
                    {scan.uncertainty?.flagged ? ` · ${isHw ? t.uncertainShort : 'Uncertain'}` : scan.urgent ? ` · ${isHw ? t.priorityShort : 'Priority'}` : ''}
                    {record.eye_grades?.[side] != null && ` · ${isHw ? t.doctorShort : 'Doctor'} ${record.eye_grades[side]}`}
                  </button>
                );
              })}
            </div>
            {record.missing_eye_reason && <p>{isHw ? t.singleEyeNote(record.missing_eye_reason) : `Single eye only. ${record.missing_eye_reason}`}</p>}
            {record.laterality_override && <p>{isHw ? t.overrideNote(record.laterality_override) : `Operator’s label check — ${record.laterality_override}`}</p>}
          </section>
        )}

        <div className="modal-body">
          <div className="modal-images">
            {c.simulated ? (
              <p>{isHw ? t.simulatedNoPhoto : 'SIMULATED routing case. No photo was acquired and no image quality checks were run.'}</p>
            ) : (
              <>
                <div className="case-photo-grid">
                <div className="modal-img-wrap">
                  <LoadingImage key={photoUrl} src={photoUrl} alt={isHw ? t.originalForInference : 'Retinal photo selected for model inference'} className="modal-img" />
                  <p>{c.image_enhanced
                    ? (isHw ? t.enhancedForInference(c.enhancement_version ?? '—') : `Enhanced image used for inference · ${c.enhancement_version ?? 'version unavailable'}`)
                    : (isHw ? t.originalForInference : 'Original image used for inference')}</p>
                </div>
                {c.image_enhanced && originalPhotoUrl && (
                  <div className="modal-img-wrap">
                    <LoadingImage key={originalPhotoUrl} src={originalPhotoUrl} alt={isHw ? t.immutableOriginal : 'Immutable original retinal photograph'} className="modal-img" />
                    <p>{isHw ? t.immutableOriginal : 'Immutable original · retained for audit'}</p>
                  </div>
                )}
                {(role === 'health_worker' || showHeatmap) && (
                  <div className="modal-img-wrap">
                    {hasRealModelOutput ? (
                      <>
                        <div className={`gradcam-stack${gradcamReady ? ' gradcam-ready' : ''}`} aria-busy={gradcamLoading}>
                          <LoadingImage key={`${photoUrl}-overlay-base`} src={photoUrl} alt={isHw ? t.originalForInference : 'Retinal photograph'} className="modal-img gradcam-base" showLoader={false} onStatusChange={updateGradcamBaseStatus} />
                          <div className={`gradcam-overlay-content${gradcamReady || gradcamOverlayStatus === 'error' ? ' visible' : ''}`}>
                            <LoadingImage key={`${heatmapUrl}-overlay`} src={heatmapUrl} alt={isHw ? t.gradcamCaptionTitle : 'Colour-coded Grad-CAM regions showing supporting, high and highest model influence'} className="modal-img gradcam-layer" showLoader={false} onStatusChange={updateGradcamOverlayStatus} />
                          </div>
                          {gradcamLoading && <div className="gradcam-composite-loader"><LogoLoader label={isHw ? t.preparingAttention : 'Preparing AI attention view…'} /></div>}
                          {gradcamReady && (hasTieredGradcam ? (
                            <div className="gradcam-key" aria-label={isHw ? t.gradcamLegendAria : 'Grad-CAM relative influence legend'}>
                              <span><i className="gradcam-swatch highest" aria-hidden="true" />{isHw ? t.gradcamHighest : 'Highest'}</span>
                              <span><i className="gradcam-swatch high" aria-hidden="true" />{isHw ? t.gradcamHigh : 'High'}</span>
                              <span><i className="gradcam-swatch supporting" aria-hidden="true" />{isHw ? t.gradcamSupporting : 'Supporting'}</span>
                            </div>
                          ) : (
                            <div className="gradcam-key gradcam-key-legacy">
                              <span><i className="gradcam-swatch legacy" aria-hidden="true" />{isHw ? t.gradcamLegacyStrong : 'Strongest influence'}</span>
                            </div>
                          ))}
                        </div>
                        <p className="gradcam-caption">
                          <strong>{isHw ? t.gradcamCaptionTitle : 'AI attention map'}</strong> · {hasTieredGradcam
                            ? (isHw ? t.gradcamCaptionTiered : 'Shows relative model influence, not disease boundaries.')
                            : (isHw ? t.gradcamCaptionLegacy : 'Shows strongest model influence, not disease boundaries.')}
                        </p>
                      </>
                    ) : (
                      <>
                        <LoadingImage key={heatmapUrl} src={heatmapUrl} alt={isHw ? t.legacyHeatmapCaption : 'Legacy placeholder heatmap illustration'} className="modal-img" />
                        <p>{isHw ? t.legacyHeatmapCaption : 'Legacy illustration · Not disease evidence'}</p>
                      </>
                    )}
                  </div>
                )}
                </div>
                {role === 'doctor' && <div className="case-photo-actions">
                  <Link className="button primary" to={`/doctor/cases/${c.id}/retina${eye ? '?eye=' + eye : ''}`}>Open full-page retinal view ↗</Link>
                  <button type="button" className="button" aria-pressed={showHeatmap} onClick={() => setShowHeatmap(previous => !previous)}>{showHeatmap ? 'Hide' : 'Show'} {hasRealModelOutput ? 'Grad-CAM overlay' : 'legacy illustration'}</button>
                </div>}
              </>
            )}
          </div>

          {/* AI Result */}
          <div className="modal-result">
            <div className={`result-grade-block grade-result-${c.ai_grade ?? 'unknown'}`} style={{ borderColor: gradeColor }}>
              <span className="grade-prediction-kicker">
                {hasRealModelOutput
                  ? (isHw ? t.predictedGradeKicker : 'MODEL-PREDICTED SCREENING GRADE')
                  : (isHw ? t.placeholderGradeKicker : 'PLACEHOLDER GRADE')}
              </span>
              <span className="result-grade-num" style={{ color: gradeColor }}>{isHw ? t.gradeWord(c.ai_grade ?? '—') : `Grade ${c.ai_grade ?? '—'}`}</span>
              <span className="result-grade-label">{gradeLabel(c.ai_grade)}</span>
              {c.ai_confidence !== undefined && (
                <span className="result-conf">{hasRealModelOutput ? t.modelScoreLabel : t.placeholderScoreLabel}: {confLabel(c.ai_confidence)}</span>
              )}
              <ScoreDetails score={c} />
            </div>

            {c.doctor_grade !== undefined && c.doctor_grade !== null && (
              <div className="result-doctor-grade">
                <span className="micro">{isHw ? t.doctorDecision : 'Doctor decision'}</span>
                <strong style={{ color: GRADE_COLORS[c.doctor_grade] }}>
                  {isHw ? t.gradeWord(c.doctor_grade) : `Grade ${c.doctor_grade}`} — {gradeLabel(c.doctor_grade)}
                </strong>
              </div>
            )}

            {/* Patient info */}
            {role === 'doctor' && c.status !== 'Pending' && <SavedCarePlan c={c} />}
            <dl className="modal-dl">
              <div>
                <dt>{isHw ? t.mobileField : 'Mobile'}</dt>
                <dd>
                  {role === 'doctor'
                    ? <a href={`tel:${c.patient_mobile}`} className="call-link">📞 {c.patient_mobile}</a>
                    : c.patient_mobile}
                </dd>
              </div>
              {role === 'health_worker' && (
                <div className="patient-email-row">
                  <dt>{t.emailField}</dt>
                  <dd>
                    {!editingEmail ? (
                      <>
                        <span>{c.patient_email ? maskEmail(c.patient_email) : t.notSet}</span>
                        <span className={`badge ${notificationsOn ? 'badge-notify-on' : 'badge-notify-off'}`}>
                          {notificationsOn ? t.badgeNotifyOn : t.badgeNotifyOff}
                        </span>
                        <button type="button" className="button" onClick={() => setEditingEmail(true)}>
                          {c.patient_email ? t.edit : t.addEmail}
                        </button>
                        {c.patient_email && (
                          <button type="button" className="button" disabled={emailBusy} onClick={() => savePatientEmail(true)}>
                            {t.remove}
                          </button>
                        )}
                      </>
                    ) : (
                      <div className="patient-email-edit">
                        <input
                          type="email"
                          maxLength={254}
                          value={emailDraft}
                          onChange={(e) => setEmailDraft(e.target.value)}
                          placeholder="patient@example.com"
                        />
                        {emailDraft.trim() ? (
                          <label className="consent-label">
                            <input
                              type="checkbox"
                              checked={emailConsentDraft}
                              onChange={(e) => setEmailConsentDraft(e.target.checked)}
                            />
                            <span>{t.patientEmailConsent}</span>
                          </label>
                        ) : null}
                        <div className="patient-email-edit-actions">
                          <button
                            type="button"
                            className="button primary"
                            disabled={emailBusy || (Boolean(emailDraft.trim()) && !emailConsentDraft)}
                            onClick={() => savePatientEmail(false)}
                          >
                            {emailBusy ? t.saving : t.save}
                          </button>
                          <button type="button" className="button" disabled={emailBusy} onClick={() => setEditingEmail(false)}>
                            {t.cancel}
                          </button>
                        </div>
                      </div>
                    )}
                    {emailError && <p className="dash-error" role="alert">{emailError}</p>}
                  </dd>
                </div>
              )}
              {c.diabetes_duration != null && <div><dt>{isHw ? t.diabetesDuration : 'Diabetes Duration'}</dt><dd>{isHw ? t.yearsShort(c.diabetes_duration) : `${c.diabetes_duration} yrs`}</dd></div>}
              <div>
                <dt>{isHw ? t.assignedDoctor : 'Assigned Doctor'}</dt>
                <dd>
                  {c.doctor_name} ({c.doctor_place}
                  {c.routing_distance_km != null ? ` · ${km(c.routing_distance_km)}` : ''})
                </dd>
              </div>
              {c.forwarded_at && (
                <div className="modal-forwarded-note">
                  <dt>{isHw ? t.forwardedField : 'Forwarded'}</dt>
                  <dd>
                    {(c.forward_count ?? 1) > 1
                      ? (isHw ? t.forwardedCountText(c.forward_count ?? 1) : `Forwarded ${c.forward_count} times. Latest by health worker`)
                      : (isHw ? t.forwardedSingleText : 'Forwarded by health worker')}
                    {c.forwarded_by_name ? ` (${c.forwarded_by_name})` : ''}
                    {c.forward_reason ? ` — ${c.forward_reason}` : ''}
                  </dd>
                </div>
              )}
              {c.transferred_at && (
                <div className="modal-forwarded-note">
                  <dt>{isHw ? t.transferredField : 'Transferred'}</dt>
                  <dd>
                    {isHw ? t.transferredFromText(c.transferred_from_doctor_name || '') : `Transferred from ${c.transferred_from_doctor_name || 'another doctor'}`}
                    {c.transfer_reason_type ? ` · ${t.historyEvents[c.transfer_reason_type] ?? t.transferredField}` : ''}
                    {c.transfer_note ? ` — ${c.transfer_note}` : ''}
                  </dd>
                </div>
              )}
            </dl>

            {role === 'doctor' && c.status === 'Pending' && c.open_transfer_request?.status === 'pending' && (
              <div className="transfer-pending-banner" role="status">
                <span>Transfer pending to {c.open_transfer_request.to_doctor_name}</span>
                {onCancelTransfer && (
                  <button
                    type="button"
                    className="button"
                    disabled={cancellingTransfer}
                    onClick={async () => {
                      setCancellingTransfer(true);
                      try { await onCancelTransfer(); }
                      finally { setCancellingTransfer(false); }
                    }}
                  >
                    {cancellingTransfer ? 'Cancelling…' : 'Cancel'}
                  </button>
                )}
              </div>
            )}

            {c.events && c.events.some((event) => TIMELINE_EVENTS.has(event.event_type)) && (
              <div className="case-timeline">
                <span className="micro">{isHw ? t.caseHistoryLabel : 'Case history · forwards, transfers & emails'}</span>
                <ol>
                  {c.events
                    .filter((event) => TIMELINE_EVENTS.has(event.event_type))
                    .map((event, index) => (
                      <li key={`${event.event_type}-${event.created_at}-${index}`}>
                        <strong>
                          {isHw ? t.historyEvents[event.event_type] : event.event_type === 'email_notification'
                            ? (event.detail || 'Email update')
                            : event.event_type.replaceAll('_', ' ')}
                        </strong>
                        <span>{formatLocalDate(event.created_at)}</span>
                        {(!isHw || lang === 'en') && event.event_type !== 'email_notification' && event.detail && <p>{event.detail}</p>}
                      </li>
                    ))}
                </ol>
              </div>
            )}

            {/* QC Info */}
            {!c.simulated && c.qc_blur != null && (
              <details className="qc-details">
                <summary>{isHw ? t.qcSummary : 'Image quality info'}</summary>
                <dl className="modal-dl">
                  <div><dt>{isHw ? t.qcBlur : 'Blur score'}</dt><dd>{c.qc_blur?.toFixed(1)}</dd></div>
                  <div><dt>{isHw ? t.qcBrightness : 'Brightness'}</dt><dd>{c.qc_brightness?.toFixed(1)}</dd></div>
                  <div><dt>{isHw ? t.qcCircle : 'Circle coverage'}</dt><dd>{((c.qc_circle ?? 0) * 100).toFixed(1)}%</dd></div>
                  {c.qc_message && <div><dt>{isHw ? t.qcMessage : 'Message'}</dt><dd>{isHw && lang !== 'en'
                    ? (c.qc_message === SCAN_REPORT.en.qualityPassed ? SCAN_REPORT[lang].qualityPassed : t.qcSummary)
                    : c.qc_message}</dd></div>}
                </dl>
              </details>
            )}

            {/* Doctor note */}
            {c.doctor_note && (role !== 'doctor' || !c.care_plan) && (
              <div className="modal-note">
                <span className="micro">{isHw ? t.clinicalNote : 'Clinical Note'}</span>
                <p>{c.doctor_note}</p>
              </div>
            )}
            {c.status === 'Referred' && c.referral?.selection === 'nearest_eye_hospital' && (
              <section>
                <span className="micro">{t.referralDestination}</span>
                <p>{c.referral.facility} · {c.referral.area} · {c.referral.distance_km == null ? t.forwardDistanceUnavailable : km(c.referral.distance_km)}</p>
                <small>© <a href="https://www.openstreetmap.org/copyright" rel="noreferrer" target="_blank">OpenStreetMap</a></small>
              </section>
            )}
            {c.referral_note && (role !== 'doctor' || !c.care_plan) && (
              <div className="modal-note">
                <span className="micro">{isHw ? t.referralNote : 'Referral Note'}</span>
                <p>{c.referral_note}</p>
              </div>
            )}
            {role === 'doctor' && c.status !== 'Pending' && (
              <div className="modal-note" role="status">
                <span className="micro">Patient app invitation</span>
                <p>{invitationStatus === 'sent' ? 'Invitation sent.' : invitationStatus === 'activated' ? 'Account activated.'
                  : invitationStatus === 'no_email_consent' ? 'No electronic invitation consent.'
                  : invitationStatus === 'delivery_not_configured' ? 'Email delivery needs to be configured. Contact your Netra-Screen administrator.'
                  : invitationStatus === 'failed' ? 'Mail delivery failed. Retry when the provider is available.'
                  : 'No invitation status recorded.'}</p>
                {invitationStatus === 'sent' && linkState === 'active' && <p>The link is still valid. Ask the patient to check their inbox or spam folder.</p>}
                {invitationStatus === 'sent' && linkState === 'unknown' &&
                  <button type="button" className="button" onClick={() => setRefreshLink(n => n + 1)}>Check invitation status again</button>}
                {(invitationStatus === 'failed' || invitationStatus === 'delivery_not_configured' || (invitationStatus === 'sent' && linkState === 'expired')) &&
                  <button className="button" type="button" disabled={retryBusy} onClick={async () => {
                    setRetryBusy(true); setRetryError('');
                    try { const result = await api.doc.retryInvitation(c.id); setInvitationStatus(result.delivery_status as Case['invitation_status']); }
                    catch (err) { setRetryError(err instanceof Error ? err.message : 'Retry failed'); }
                    finally { setLinkState('checking'); setRefreshLink(n => n + 1); setRetryBusy(false); }
                  }}>{retryBusy ? 'Sending…' : invitationStatus === 'sent' ? 'Replace expired invitation' : 'Retry invitation'}</button>}
                {retryError && <p role="alert">{retryError}</p>}
              </div>
            )}

            {role === 'doctor' && appointment && (
              <section className="case-appointment" aria-label="Next appointment">
                <strong>Next appointment</strong>
                <time dateTime={appointment.date}>{new Date(`${appointment.date}T00:00:00`).toLocaleDateString(undefined, {dateStyle: 'long'})}</time>
                {appointment.notes && <p>{appointment.notes}</p>}
              </section>
            )}
            {role === 'doctor' && onCaseUpdated && appointmentDraft && (
              <form className="case-appointment" id="case-appointment-editor" onSubmit={async event => {
                event.preventDefault();
                setAppointmentError('');
                setAppointmentSaving(true);
                try {
                  const saved = await api.doc.saveAppointment(record.id, appointmentDraft);
                  onCaseUpdated({...record, next_appointment: saved});
                  setAppointmentDraft(null);
                  requestAnimationFrame(() => document.getElementById('case-appointment-button')?.focus());
                } catch (error) {
                  setAppointmentError(error instanceof Error ? error.message : 'Could not save the appointment.');
                } finally {
                  setAppointmentSaving(false);
                }
              }}>
                <h3>Next appointment</h3>
                <label className="dash-label">Appointment date
                  <input type="date" required value={appointmentDraft.date} disabled={appointmentSaving}
                    onChange={event => setAppointmentDraft({...appointmentDraft, date: event.target.value})} />
                </label>
                <label className="dash-label">Appointment notes for the patient
                  <textarea rows={3} maxLength={2000} value={appointmentDraft.notes} disabled={appointmentSaving}
                    onChange={event => setAppointmentDraft({...appointmentDraft, notes: event.target.value})} />
                </label>
                <p className="dash-note">{record.status === 'Pending'
                  ? 'The patient can see the appointment in the app after the case is reviewed.'
                  : 'The date and notes appear in the patient app.'}</p>
                {appointmentError && <p role="alert" className="dash-error">{appointmentError}</p>}
                <div className="case-appointment-actions">
                  <button type="button" className="button" disabled={appointmentSaving} onClick={() => {
                    setAppointmentDraft(null);
                    document.getElementById('case-appointment-button')?.focus();
                  }}>Cancel</button>
                  <button type="submit" className="button primary" disabled={appointmentSaving}>
                    {appointmentSaving ? 'Saving…' : 'Save appointment'}
                  </button>
                </div>
              </form>
            )}
            {/* Actions */}
            <div className="modal-actions">
              {role === 'doctor' && onCaseUpdated && (
                <button type="button" className="button" id="case-appointment-button" aria-expanded={Boolean(appointmentDraft)}
                  aria-controls={appointmentDraft ? 'case-appointment-editor' : undefined} onClick={() => {
                    if (appointmentDraft) {
                      document.querySelector<HTMLInputElement>('#case-appointment-editor input')?.focus();
                      return;
                    }
                    setAppointmentError('');
                    setAppointmentDraft(appointment ?? {date: '', notes: ''});
                    requestAnimationFrame(() => document.querySelector<HTMLInputElement>('#case-appointment-editor input')?.focus());
                  }}>
                  {appointment ? 'Edit next appointment' : 'Set next appointment'}
                </button>
              )}
              {onPdf && (
                <button type="button" className="button" onClick={onPdf}>
                  {isHw ? t.downloadPdfBtn : 'Download PDF Report ↓'}
                </button>
              )}
              {record.status === 'Referred' && (
                <button type="button" className="button" onClick={() => {
                  setReferralError(false);
                  const workspace = isHw ? 'hw' : 'doc';
                  void downloadAuthenticatedBlob(
                    `${BASE}/${workspace}/cases/${encodeURIComponent(record.id)}/referral-slip`,
                    `netra_referral_${record.id.slice(0, 8)}.pdf`,
                  ).catch(() => setReferralError(true));
                }}>{t.referralSlip}</button>
              )}
              {referralError && <p role="alert">{t.referralSlipError}</p>}
              {role === 'health_worker' && onForward && c.status === 'Pending' && (
                <button type="button" className="button primary" onClick={onForward}>
                  {t.forwardCaseBtn}
                </button>
              )}
              {role === 'doctor' && onTransfer && c.status === 'Pending' && !c.open_transfer_request && (
                <button type="button" className="button" onClick={onTransfer}>
                  Transfer to doctor ↗
                </button>
              )}
              {role === 'doctor' && onReview && c.status === 'Pending' && (
                <button type="button" className="button primary" onClick={onReview}>
                  Review Case ↗
                </button>
              )}
              {role === 'doctor' && onReview && c.status !== 'Pending' && (
                <button type="button" className="button" onClick={onReview}>Update review and care plan</button>
              )}
              {role === 'doctor' && !record.simulated && (
                <button type="button" className="button" onClick={() => setShowWalkthrough(true)}>
                  {hasWalkthrough ? 'View / update walkthrough' : 'Record visual walkthrough'}
                </button>
              )}
              {role === 'doctor' && c.urgent ? (
                <a className="button primary call-btn" href={`tel:${c.patient_mobile}`}>
                  📞 Call Patient {c.severity_priority === false ? '(Review)' : '(Urgent)'}
                </a>
              ) : null}
            </div>
          </div>
        </div>

        <div className="modal-footer-disclaimer">
          {isHw ? `${t.disclaimerLine1} ${t.disclaimerLine2} ${t.disclaimerLine3}` : 'Screening support tool. Not a diagnosis. The doctor makes the final decision.'}
        </div>
      </div>
      {showWalkthrough && (
        <WalkthroughRecorder
          caseRecord={record}
          initialEye={eye}
          onClose={() => setShowWalkthrough(false)}
          onSaved={() => setHasWalkthrough(true)}
        />
      )}
    </dialog>
  );
}
