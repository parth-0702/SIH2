import { useEffect, useState, type FormEvent } from 'react';
import { api, type Case } from '../api';
import { GRADE_LABELS } from '../dash-utils';
import { LogoLoader } from './LogoLoader';
import { applyTemplateDefaults, templatePlanDefaults } from '../template-prefill';

interface Props {
  c: Case;
  onClose: () => void;
  onDone: (updated: Case) => void;
  onTransfer?: () => void;
  onCancelTransfer?: () => void | Promise<void>;
}

export default function DoctorReviewPanel({ c, onClose, onDone, onTransfer, onCancelTransfer }: Props) {
  const [cancelling, setCancelling] = useState(false);
  const hasRealModelOutput = c.model_mode === 'trained';
  const [action, setAction] = useState<'review' | 'refer'>(c.status === 'Referred' ? 'refer' : 'review');
  const [doctorGrade, setDoctorGrade] = useState<number | ''>(c.doctor_grade ?? '');
  const [note, setNote] = useState(c.doctor_note ?? '');
  const [referralNote, setReferralNote] = useState(c.referral_note ?? '');
  const [plan, setPlan] = useState({ clinical_findings: '', follow_up_date: '', follow_up_interval: '',
    referral_instructions: '', activity_clearance: '', activity_restrictions: '', glucose_instructions: '',
    nutrition_guidance: '', precautions: '', prescription: '', medication_schedule: '',
    approved_activities: '', step_goal: '',
    ...Object.fromEntries(Object.entries(c.care_plan?.plan ?? {}).filter(([key]) => key !== 'config').map(([key, value]) =>
      [key, Array.isArray(value) ? value.join(', ') : String(value ?? '')])) });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [touched, setTouched] = useState<Set<string>>(new Set());
  const [templateFields, setTemplateFields] = useState<Set<string>>(new Set());
  const [templateNotice, setTemplateNotice] = useState('');
  const [configDraft, setConfigDraft] = useState(c.care_plan?.plan?.config ? JSON.stringify(c.care_plan.plan.config, null, 2) : '');
  const [treatmentType, setTreatmentType] = useState('unspecified');
  const [literacySupport, setLiteracySupport] = useState(false);
  const [treatmentTouched, setTreatmentTouched] = useState(false);
  const [literacyTouched, setLiteracyTouched] = useState(false);
  const [suggestions, setSuggestions] = useState<Awaited<ReturnType<typeof api.doc.carePlanOptions>> | null>(null);
  const [selectedOption, setSelectedOption] = useState('');
  const [approved, setApproved] = useState(false);

  useEffect(() => {
    let active = true;
    api.doc.carePlanOptions(c.id).then(value => { if (active) setSuggestions(value); })
      .catch(() => { if (active) setSuggestions(null); });
    return () => { active = false; };
  }, [c.id]);

  useEffect(() => {
    if (doctorGrade === '') return;
    let cancelled = false;
    api.doc.templatePreview(doctorGrade).then(({template, notice}) => {
      if (cancelled) return;
      const defaults = templatePlanDefaults(template);
      setPlan(current => applyTemplateDefaults(current, defaults, touched, Boolean(c.care_plan)));
      setTemplateFields(new Set(Object.keys(defaults).filter(key => defaults[key] !== '' && !touched.has(key) && !c.care_plan)));
      setTemplateNotice(notice ?? '');
      if (!touched.has('config') && !c.care_plan && template?.config) setConfigDraft(JSON.stringify(template.config, null, 2));
    }).catch(() => { if (!cancelled) setTemplateNotice('Template unavailable. Review and enter the plan manually.'); });
    return () => { cancelled = true; };
  }, [doctorGrade]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    if (selectedOption && !approved) { setError('Review every field and approve the selected draft before saving.'); return; }
    if (action === 'refer' && !referralNote.trim()) {
      setError('Referral note is required when referring a case.'); return;
    }
    setBusy(true);
    try {
      const config = configDraft.trim() ? JSON.parse(configDraft) as Record<string, unknown> : undefined;
      const { step_goal, approved_activities, ...planFields } = plan;
      const updated = await api.doc.review(c.id, {
        action,
        doctor_grade: doctorGrade === '' ? undefined : doctorGrade,
        doctor_note: note,
        referral_note: referralNote,
        care_plan: { ...planFields, approved_activities: approved_activities.split(',').map(x => x.trim()).filter(Boolean),
          ...(step_goal ? { step_goal: Number(step_goal) } : {}), ...(config ? {config} : {}) },
        ...(selectedOption ? {suggestion_option_id: selectedOption, approve_care_plan: approved} : {}),
      });
      if (updated.patient_id && (treatmentTouched || literacyTouched)) {
        await api.doc.setPatientProfile(updated.patient_id, {
          ...(treatmentTouched ? {treatment_type: treatmentType} : {}),
          ...(literacyTouched ? {literacy_support: literacySupport} : {}),
        });
      }
      onDone(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Review failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-overlay" onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      {busy && <LogoLoader fullscreen label="Saving the clinical review…" />}
      <div className="modal-card review-modal" role="dialog" aria-modal="true">
        <div className="modal-header">
          <div>
            <h2 className="modal-title">Review: {c.patient_name}</h2>
            <p className="modal-meta">{hasRealModelOutput ? 'AI screening grade' : 'Placeholder grade'}: {c.ai_grade} — {GRADE_LABELS[c.ai_grade ?? 0]} · {hasRealModelOutput ? 'Uncalibrated model' : 'Dummy'} confidence: {((c.ai_confidence ?? 0) * 100).toFixed(1)}%</p>
          </div>
          <button className="modal-close" onClick={onClose} aria-label="Close">✕</button>
        </div>

        <form className="review-form" onSubmit={handleSubmit} >
          {/* Grade */}
          <label className="dash-label">
            Doctor grade (independently assess, then confirm or override)
            <select required value={doctorGrade} onChange={e => setDoctorGrade(e.target.value === '' ? '' : Number(e.target.value))}>
              <option value="">Select your grade</option>
              {[0,1,2,3,4].map(g => (
                <option key={g} value={g}>Grade {g} — {GRADE_LABELS[g]}</option>
              ))}
            </select>
          </label>
          {templateNotice && <p className="dash-alert" role="note">{templateNotice}</p>}

          {/* Clinical note */}
          <label className="dash-label">
            Clinical Note
            <textarea rows={4} value={note} onChange={e => setNote(e.target.value)}
              placeholder="Observations, recommendations, follow-up instructions…" />
          </label>

          {/* Action */}
          <fieldset className="action-fieldset">
            <legend>Decision</legend>
            <div className="action-radio-group">
              <label className={`action-radio ${action === 'review' ? 'action-radio-selected' : ''}`}>
                <input type="radio" name="action" value="review" checked={action === 'review'}
                  onChange={() => setAction('review')} />
                <span>✓ Mark as Reviewed</span>
              </label>
              <label className={`action-radio ${action === 'refer' ? 'action-radio-selected action-radio-refer' : ''}`}>
                <input type="radio" name="action" value="refer" checked={action === 'refer'}
                  onChange={() => setAction('refer')} />
                <span>↗ Refer Patient</span>
              </label>
            </div>
          </fieldset>

          {action === 'refer' && (
            <label className="dash-label">
              Referral Note *
              <textarea rows={3} value={referralNote} onChange={e => setReferralNote(e.target.value)}
                placeholder="Where to refer, reason, urgency level…" required />
            </label>
          )}

          <fieldset className="action-fieldset">
            <legend>Patient care plan (doctor authored; leave unused fields blank)</legend>
            <div className="care-options" aria-label="Care-plan draft options">
              <strong>Assisted drafts · clinician review required</strong>
              <p>These are educational starting points. No exercise clearance, step target, glucose target or prescription is inferred from the retinal grade.</p>
              {suggestions?.options.map(option => <div className="care-option" key={option.id}>
                <label><input type="radio" name="care-option" checked={selectedOption === option.id}
                  onChange={() => { setSelectedOption(option.id); setApproved(false);
                    setPlan(current => ({...current, ...Object.fromEntries(Object.entries(option.plan).map(([key, value]) =>
                      [key, Array.isArray(value) ? value.join(', ') : String(value ?? '')]))})); }} /> {option.title}</label>
                <p>{option.safety_status}. Missing: {option.missing_information.length ? option.missing_information.join(', ').replaceAll('_', ' ') : 'none recorded'}</p>
                <small>Available context: {Object.keys(option.available_context).length ? Object.entries(option.available_context)
                  .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${Array.isArray(value) ? JSON.stringify(value) : String(value)}`).join('; ') : 'none recorded'}</small>
                <small>Sources: {option.sources.map(source => <span key={source.id}><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> ({source.version_date}) · </span>)}</small>
              </div>)}
              {suggestions && <small>Collection {suggestions.collection_version}; review due {suggestions.review_due}.</small>}
            </div>
            {([
              ['clinical_findings', 'Clinical findings'], ['follow_up_date', 'Follow-up date (YYYY-MM-DD)'],
              ['follow_up_interval', 'Follow-up interval'], ['referral_instructions', 'Referral instructions'],
              ['activity_restrictions', 'Activity restrictions'], ['approved_activities', 'Approved activities (comma separated)'],
              ['step_goal', 'Patient-specific step goal'], ['glucose_instructions', 'Glucose monitoring instructions'],
              ['nutrition_guidance', 'Nutrition guidance'], ['precautions', 'Precautions'],
              ['prescription', 'Entered prescription'], ['medication_schedule', 'Medication reminder schedule'],
            ] as const).map(([key, label]) => <label className="dash-label" key={key}>{label} {templateFields.has(key) && <small>Template suggestion</small>}
              <input type={key === 'step_goal' ? 'number' : key === 'follow_up_date' ? 'date' : 'text'} value={plan[key]}
                onChange={e => { setApproved(false); setTouched(x => new Set(x).add(key)); setTemplateFields(x => { const next = new Set(x); next.delete(key); return next; }); setPlan(p => ({ ...p, [key]: e.target.value })); }} />
            </label>)}
            <label className="dash-label">Activity clearance
              <select value={plan.activity_clearance} onChange={e => { setApproved(false); setPlan(p => ({ ...p, activity_clearance: e.target.value })); }}>
                <option value="">Not assessed</option><option value="none">No exercise clearance</option>
                <option value="limited">Limited activity</option><option value="approved">Approved as specified</option>
              </select>
            </label>
          </fieldset>
          {selectedOption && <label className="dash-label"><input type="checkbox" checked={approved}
            onChange={e => setApproved(e.target.checked)} /> I reviewed and approve this edited care plan for the patient</label>}
          <label className="dash-label">Patient treatment type
            <select value={treatmentType} onChange={e => { setTreatmentTouched(true); setTreatmentType(e.target.value); }}>
              <option value="unspecified">Unspecified</option><option value="insulin">Insulin</option>
              <option value="oral">Oral medicine</option><option value="diet_only">Diet only</option>
            </select>
          </label>
          <label className="dash-label"><input type="checkbox" checked={literacySupport}
            onChange={e => { setLiteracyTouched(true); setLiteracySupport(e.target.checked); }} /> Show icon-led summaries in the patient app</label>
          <label className="dash-label">Patient app settings for this care plan (review before saving)
            <textarea rows={7} value={configDraft} onChange={e => { setApproved(false); setTouched(x => new Set(x).add('config')); setConfigDraft(e.target.value); }} />
          </label>

          {/* Call patient */}
          {c.urgent && (
            <a href={`tel:${c.patient_mobile}`} className="call-btn-large">
              📞 Call Patient (URGENT): {c.patient_mobile}
            </a>
          )}

          {c.status === 'Pending' && c.open_transfer_request?.status === 'pending' && (
            <div className="transfer-pending-banner" role="status">
              <span>Transfer pending to {c.open_transfer_request.to_doctor_name}</span>
              {onCancelTransfer && (
                <button
                  type="button"
                  className="button"
                  disabled={busy || cancelling}
                  onClick={async () => {
                    setCancelling(true);
                    try { await onCancelTransfer(); }
                    catch (err) { setError(err instanceof Error ? err.message : 'Cancel failed'); }
                    finally { setCancelling(false); }
                  }}
                >
                  {cancelling ? 'Cancelling…' : 'Cancel transfer'}
                </button>
              )}
            </div>
          )}

          {error && <p className="dash-error" role="alert">{error}</p>}

          <div className="modal-actions">
            <button type="button" className="button" onClick={onClose} disabled={busy}>Cancel</button>
            {c.status === 'Pending' && onTransfer && !c.open_transfer_request && (
              <button type="button" className="button" onClick={onTransfer} disabled={busy}>
                Transfer to doctor ↗
              </button>
            )}
            <button type="submit" className="button primary" id="doc-submit-review" disabled={busy}>
              {busy ? 'Saving…' : action === 'refer' ? 'Save & Refer ↗' : 'Save Review ✓'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
