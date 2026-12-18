import { ScoreDetails } from './ScoreDetails';
import { labels, sides } from './EyeCapture';
import { LoadingImage, type LoadingImageStatus } from './LoadingImage';
import { LogoLoader } from './LogoLoader';
import { Link } from 'react-router-dom';
import { useCallback, useEffect, useState } from 'react';
import { api, type Case } from '../api';
import { GRADE_LABELS, GRADE_COLORS, formatDate, statusBadge, urgencyBadge, confLabel } from '../dash-utils';
import { SavedCarePlan } from './SavedCarePlan';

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

export default function CaseResultCard({
  c: record, role, onClose, onPdf, photoUrl, heatmapUrl, originalPhotoUrl, onReview, onForward, onTransfer, onCancelTransfer, onCaseUpdated,
}: Props) {
  const [chosen, choose] = useState(record.primary_eye);
  const eye = chosen && record.eyes?.[chosen] ? chosen : record.primary_eye;
  const c = eye && record.eyes?.[eye]
    ? {...record, ...record.eyes[eye], urgent: record.urgent, doctor_grade: record.eye_grades?.[eye]}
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
  const [showHeatmap, setShowHeatmap] = useState(false);
  const [invitationStatus, setInvitationStatus] = useState(c.invitation_status);
  const [retryBusy, setRetryBusy] = useState(false);
  const [retryError, setRetryError] = useState('');
  const [gradcamBaseStatus, setGradcamBaseStatus] = useState<LoadingImageStatus>('loading');
  const [gradcamOverlayStatus, setGradcamOverlayStatus] = useState<LoadingImageStatus>('loading');
  const grade = c.doctor_grade ?? c.ai_grade ?? 0;
  const gradeColor = GRADE_COLORS[grade] ?? '#888';
  const hasRealModelOutput = c.model_mode === 'trained' && (c.explanation_type === 'gradcam' || c.explanation_type === 'retina_bounded_gradcam' || c.explanation_type === 'retina_bounded_gradcam_v2');
  const hasTieredGradcam = c.explanation_type === 'retina_bounded_gradcam_v2';
  const gradcamReady = gradcamBaseStatus === 'ready' && gradcamOverlayStatus === 'ready';
  const gradcamLoading = gradcamBaseStatus === 'loading' || gradcamOverlayStatus === 'loading';
  const updateGradcamBaseStatus = useCallback((status: LoadingImageStatus) => setGradcamBaseStatus(status), []);
  const updateGradcamOverlayStatus = useCallback((status: LoadingImageStatus) => setGradcamOverlayStatus(status), []);

  useEffect(() => {
    setGradcamBaseStatus('loading');
    setGradcamOverlayStatus('loading');
  }, [c.id, photoUrl, heatmapUrl]);
  useEffect(() => setInvitationStatus(c.invitation_status), [c.invitation_status]);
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
      setEmailError(err instanceof Error ? err.message : 'Could not update email');
    } finally {
      setEmailBusy(false);
    }
  };

  return (
    <div className="modal-overlay" onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal-card" role="dialog" aria-modal="true" aria-label="Case detail">
        <div className="modal-header">
          <div>
            <h2 className="modal-title">{c.patient_name}</h2>
            <div className="modal-meta">
              {c.patient_place} · Age {c.patient_age} · {formatDate(c.submitted_at)}
            </div>
          </div>
          <div className="modal-header-right">
            {c.urgent && c.severity_priority === false ? <span className="badge badge-urgent">Priority review</span> : urgencyBadge(c.urgent)}
            {statusBadge(c.status)}
            {c.forwarded_at ? (
              <span className="badge badge-forwarded">
                {(c.forward_count ?? 1) > 1 ? `Forwarded ${c.forward_count} times` : 'Forwarded'}
              </span>
            ) : null}
            {c.transferred_at ? (
              <span className="badge badge-forwarded">
                Transferred from {c.transferred_from_doctor_name || 'doctor'}
              </span>
            ) : null}
            {c.simulated ? <span className="badge badge-sim">SIMULATED</span> : null}
            <button className="modal-close" onClick={onClose} aria-label="Close">✕</button>
          </div>
        </div>

        <p className="dash-alert">{hasRealModelOutput
          ? `AI SCREENING OUTPUT · ${c.model_version ?? 'Model version unavailable'} · Requires doctor review; not a diagnosis.`
          : 'LEGACY PLACEHOLDER OUTPUT. These values are not clinical predictions.'}</p>
        {eye && <section aria-label="Select retinal image">
          <div className="image-choice-actions">{sides.map(side => {
            const scan = record.eyes?.[side];
            return scan && <button key={side} type="button" aria-pressed={side === eye}
              className={side === eye ? 'button primary' : 'button'} onClick={() => choose(side)}>
              {labels[side]} · AI {scan.ai_grade}{scan.uncertainty?.flagged ? ' · Uncertain' : scan.urgent ? ' · Priority' : ''}
              {record.eye_grades?.[side] != null && ' · Doctor ' + record.eye_grades[side]}
            </button>;
          })}</div>
          {record.missing_eye_reason && <p>Single eye only. {record.missing_eye_reason}</p>}
          {record.laterality_override && <p>Operator’s label check — {record.laterality_override}</p>}
        </section>}
        <div className="modal-body">
          <div className="modal-images">
            {c.simulated ? <p>SIMULATED routing case. No photo was acquired and no image quality checks were run.</p> : <>
              <div className="modal-img-wrap"><LoadingImage key={photoUrl} src={photoUrl} alt="Retinal photo selected for model inference" className="modal-img" /><p>{c.image_enhanced ? `Enhanced image used for inference · ${c.enhancement_version ?? 'version unavailable'}` : 'Original image used for inference'}</p></div>
              {c.image_enhanced && originalPhotoUrl && <div className="modal-img-wrap"><LoadingImage key={originalPhotoUrl} src={originalPhotoUrl} alt="Immutable original retinal photograph" className="modal-img" /><p>Immutable original · retained for audit</p></div>}
              {(role === 'health_worker' || showHeatmap) && <div className="modal-img-wrap">{hasRealModelOutput ? <>
                <div className={`gradcam-stack${gradcamReady ? ' gradcam-ready' : ''}`} aria-busy={gradcamLoading}>
                  <LoadingImage key={`${photoUrl}-overlay-base`} src={photoUrl} alt="Retinal photograph" className="modal-img gradcam-base" showLoader={false} onStatusChange={updateGradcamBaseStatus} />
                  <div className={`gradcam-overlay-content${gradcamReady || gradcamOverlayStatus === 'error' ? ' visible' : ''}`}>
                    <LoadingImage key={`${heatmapUrl}-overlay`} src={heatmapUrl} alt="Colour-coded Grad-CAM regions showing supporting, high and highest model influence" className="modal-img gradcam-layer" showLoader={false} onStatusChange={updateGradcamOverlayStatus} />
                  </div>
                  {gradcamLoading && <div className="gradcam-composite-loader"><LogoLoader label="Preparing AI attention view…" /></div>}
                  {gradcamReady && (hasTieredGradcam ? <div className="gradcam-key" aria-label="Grad-CAM relative influence legend">
                      <span><i className="gradcam-swatch highest" aria-hidden="true" />Highest</span>
                      <span><i className="gradcam-swatch high" aria-hidden="true" />High</span>
                      <span><i className="gradcam-swatch supporting" aria-hidden="true" />Supporting</span>
                    </div> : <div className="gradcam-key gradcam-key-legacy"><span><i className="gradcam-swatch legacy" aria-hidden="true" />Strongest influence</span></div>)}
                </div>
                <p className="gradcam-caption"><strong>Predicted-grade attention</strong> · {hasTieredGradcam ? 'Colours show relative influence' : 'Outline shows strongest influence'}; not disease severity or lesion boundaries.</p>
                <div className="gradcam-review-guide">
                  <strong>Validation guide</strong>
                  <span>Check that attention stays inside the retina and overlaps clinically plausible visible findings. Compare the prediction with the original image and doctor assessment.</span>
                </div>
              </> : <><LoadingImage key={heatmapUrl} src={heatmapUrl} alt="Legacy placeholder heatmap illustration" className="modal-img" /><p>Legacy illustration · Not disease evidence</p></>}</div>}
              {role === 'doctor' && <Link className="button primary" to={`/doctor/cases/${c.id}/retina${eye ? '?eye=' + eye : ''}`}>Open full-page retinal view ↗</Link>}
              {role === 'doctor' && <button className="button" onClick={() => setShowHeatmap(!showHeatmap)}>{showHeatmap ? 'Hide' : 'Show'} {hasRealModelOutput ? 'Grad-CAM overlay' : 'legacy illustration'}</button>}
            </>}
          </div>

          {/* AI Result */}
          <div className="modal-result">
            <div className={`result-grade-block grade-result-${c.ai_grade ?? 'unknown'}`} style={{ borderColor: gradeColor }}>
              <span className="grade-prediction-kicker">{hasRealModelOutput ? 'MODEL-PREDICTED SCREENING GRADE' : 'PLACEHOLDER GRADE'}</span>
              <span className="result-grade-num" style={{ color: gradeColor }}>Grade {c.ai_grade ?? '—'}</span>
              <span className="result-grade-label">{GRADE_LABELS[c.ai_grade ?? 0] ?? '—'}</span>
              {c.ai_confidence !== undefined && (
                <span className="result-conf">{hasRealModelOutput ? `Model confidence${c.model_calibrated ? ' (adjusted)' : ' (uncalibrated)'}` : 'Dummy confidence'}: {confLabel(c.ai_confidence)}</span>
              )}
              <ScoreDetails score={c} />
              <span className="result-conf">Lesion-aware grading: {c.lesion_aware_grading ? `active (${c.lesion_model_version})` : 'not active; Grad-CAM does not calculate the grade'}</span>
            </div>

            {c.doctor_grade !== undefined && c.doctor_grade !== null && (
              <div className="result-doctor-grade">
                <span className="micro">Doctor decision</span>
                <strong style={{ color: GRADE_COLORS[c.doctor_grade] }}>
                  Grade {c.doctor_grade} — {GRADE_LABELS[c.doctor_grade]}
                </strong>
              </div>
            )}

            {/* Patient info */}
            {role === 'doctor' && c.status !== 'Pending' && <SavedCarePlan c={c} />}
            <dl className="modal-dl">
              <div><dt>Mobile</dt><dd>
                {role === 'doctor'
                  ? <a href={`tel:${c.patient_mobile}`} className="call-link">📞 {c.patient_mobile}</a>
                  : c.patient_mobile}
              </dd></div>
              {role === 'health_worker' && (
                <div className="patient-email-row">
                  <dt>Patient email</dt>
                  <dd>
                    {!editingEmail ? (
                      <>
                        <span>{c.patient_email ? maskEmail(c.patient_email) : 'Not set'}</span>
                        <span className={`badge ${notificationsOn ? 'badge-notify-on' : 'badge-notify-off'}`}>
                          {notificationsOn ? 'Notifications on' : 'Off'}
                        </span>
                        <button type="button" className="button" onClick={() => setEditingEmail(true)}>
                          {c.patient_email ? 'Edit' : 'Add email'}
                        </button>
                        {c.patient_email && (
                          <button type="button" className="button" disabled={emailBusy} onClick={() => savePatientEmail(true)}>
                            Remove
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
                            Patient agrees to receive updates about this screening by email
                          </label>
                        ) : null}
                        <div className="patient-email-edit-actions">
                          <button
                            type="button"
                            className="button primary"
                            disabled={emailBusy || (Boolean(emailDraft.trim()) && !emailConsentDraft)}
                            onClick={() => savePatientEmail(false)}
                          >
                            {emailBusy ? 'Saving…' : 'Save'}
                          </button>
                          <button type="button" className="button" disabled={emailBusy} onClick={() => setEditingEmail(false)}>
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}
                    {emailError && <p className="dash-error" role="alert">{emailError}</p>}
                  </dd>
                </div>
              )}
              {c.diabetes_duration ? <div><dt>Diabetes Duration</dt><dd>{c.diabetes_duration} yrs</dd></div> : null}
              <div><dt>Assigned Doctor</dt><dd>{c.doctor_name} ({c.doctor_place})</dd></div>
              {c.forwarded_at && (
                <div className="modal-forwarded-note">
                  <dt>Forwarded</dt>
                  <dd>
                    {(c.forward_count ?? 1) > 1
                      ? `Forwarded ${c.forward_count} times. Latest by health worker`
                      : 'Forwarded by health worker'}
                    {c.forwarded_by_name ? ` (${c.forwarded_by_name})` : ''}
                    {c.forward_reason ? ` — ${c.forward_reason}` : ''}
                  </dd>
                </div>
              )}
              {c.transferred_at && (
                <div className="modal-forwarded-note">
                  <dt>Transferred</dt>
                  <dd>
                    Transferred from {c.transferred_from_doctor_name || 'another doctor'}
                    {c.transfer_reason_type ? ` · ${c.transfer_reason_type.replaceAll('_', ' ')}` : ''}
                    {c.transfer_note ? ` — ${c.transfer_note}` : ''}
                  </dd>
                </div>
              )}
              {c.routing_note && <div className="modal-routing"><dt>Routing</dt><dd>{c.routing_note}</dd></div>}
              {c.routing_distance_km != null && <div><dt>Assignment distance</dt><dd>{c.routing_distance_km.toFixed(1)} km from patient coordinates</dd></div>}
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
                <span className="micro">Case history · forwards, transfers & emails</span>
                <ol>
                  {c.events
                    .filter((event) => TIMELINE_EVENTS.has(event.event_type))
                    .map((event, index) => (
                      <li key={`${event.event_type}-${event.created_at}-${index}`}>
                        <strong>
                          {event.event_type === 'email_notification'
                            ? (event.detail || 'Email update')
                            : event.event_type.replaceAll('_', ' ')}
                        </strong>
                        <span>{formatDate(event.created_at)}</span>
                        {event.event_type !== 'email_notification' && event.detail && <p>{event.detail}</p>}
                      </li>
                    ))}
                </ol>
              </div>
            )}

            {/* QC Info */}
            {!c.simulated && c.qc_blur != null && (
              <details className="qc-details">
                <summary>Image quality info</summary>
                <dl className="modal-dl">
                  <div><dt>Blur score</dt><dd>{c.qc_blur?.toFixed(1)}</dd></div>
                  <div><dt>Brightness</dt><dd>{c.qc_brightness?.toFixed(1)}</dd></div>
                  <div><dt>Circle coverage</dt><dd>{((c.qc_circle ?? 0) * 100).toFixed(1)}%</dd></div>
                  {c.qc_message && <div><dt>Message</dt><dd>{c.qc_message}</dd></div>}
                </dl>
              </details>
            )}

            {/* Doctor note */}
            {c.doctor_note && (role !== 'doctor' || !c.care_plan) && (
              <div className="modal-note">
                <span className="micro">Clinical Note</span>
                <p>{c.doctor_note}</p>
              </div>
            )}
            {c.referral_note && (role !== 'doctor' || !c.care_plan) && (
              <div className="modal-note">
                <span className="micro">Referral Note</span>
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
                {(invitationStatus === 'failed' || invitationStatus === 'delivery_not_configured' || invitationStatus === 'sent') &&
                  <button className="button" type="button" disabled={retryBusy} onClick={async () => {
                    setRetryBusy(true); setRetryError('');
                    try { const result = await api.doc.retryInvitation(c.id); setInvitationStatus(result.delivery_status as Case['invitation_status']); }
                    catch (err) { setRetryError(err instanceof Error ? err.message : 'Retry failed'); }
                    finally { setRetryBusy(false); }
                  }}>{retryBusy ? 'Sending…' : invitationStatus === 'sent' ? 'Replace expired invitation' : 'Retry invitation'}</button>}
                {retryError && <p role="alert">{retryError}</p>}
              </div>
            )}

            {/* Actions */}
            <div className="modal-actions">
              {onPdf && (
                <button className="button" onClick={onPdf}>
                  Download PDF Report ↓
                </button>
              )}
              {role === 'health_worker' && onForward && c.status === 'Pending' && (
                <button className="button primary" onClick={onForward}>
                  Forward case ↗
                </button>
              )}
              {role === 'doctor' && onTransfer && c.status === 'Pending' && !c.open_transfer_request && (
                <button className="button" onClick={onTransfer}>
                  Transfer to doctor ↗
                </button>
              )}
              {role === 'doctor' && onReview && c.status === 'Pending' && (
                <button className="button primary" onClick={onReview}>
                  Review Case ↗
                </button>
              )}
              {role === 'doctor' && onReview && c.status !== 'Pending' && (
                <button className="button" onClick={onReview}>Update review and care plan</button>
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
          Screening support tool. Not a diagnosis. The doctor makes the final decision.
        </div>
      </div>
    </div>
  );
}
