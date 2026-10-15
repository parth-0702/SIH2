import { Fragment, useEffect, useRef, useState, type FormEvent } from 'react';
import { api, type Case, type AiDraftResponse, type AiDraftOption } from '../api';
import { GRADE_LABELS } from '../dash-utils';
import { LogoLoader } from './LogoLoader';
import { applyTemplateDefaults, templatePlanDefaults } from '../template-prefill';
import { clinicalDraftFields } from '../clinical-draft';
import { ClinicalDraftDialog } from './ClinicalDraftDialog';
import { ExerciseRecommendations } from './ExerciseRecommendations';
import { initialExerciseAssessment, toggleExercise } from '../exercise-context';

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
  const [suggestions, setSuggestions] = useState<AiDraftResponse | null>(null);
  const [generating, setGenerating] = useState(false);
  const [draftError, setDraftError] = useState('');
  const [showDrafts, setShowDrafts] = useState(false);
  const [selectedDraftId, setSelectedDraftId] = useState('');
  const [draftStale, setDraftStale] = useState(false);
  const [selectedOption, setSelectedOption] = useState('');
  const [approved, setApproved] = useState(false);
  const [exerciseAssessment, setExerciseAssessment] = useState(() => initialExerciseAssessment(c.exercise_context));
  const touchedRef = useRef(touched);
  touchedRef.current = touched;
  const draftRequest = useRef(0);

  useEffect(() => {
    return () => { draftRequest.current++; };
  }, [c.id]);

  const generateDraft = async () => {
    const requestId = ++draftRequest.current;
    setGenerating(true); setDraftError('');
    try {
      const value = await api.doc.generateAiDraft(c.id, {
        ...(doctorGrade === '' ? {} : {doctor_grade: doctorGrade}), doctor_note: note.trim(), exercise_context: exerciseAssessment,
      });
      if (requestId !== draftRequest.current) return;
      setSuggestions(value); setShowDrafts(true);
    } catch (err) {
      if (requestId === draftRequest.current) setDraftError(err instanceof Error ? err.message : 'Draft generation failed. Retry or enter the plan manually.');
    } finally {
      if (requestId === draftRequest.current) setGenerating(false);
    }
  };

  const applyDraft = (option: AiDraftOption) => {
    if (!suggestions) return;
    const fields = clinicalDraftFields(option.plan);
    setPlan(current => ({...current, ...fields}));
    setTouched(current => new Set([...current, ...Object.keys(fields), 'config']));
    setTemplateFields(new Set());
    setSelectedOption(option.id); setSelectedDraftId(suggestions.draft_id);
    setApproved(false); setDraftStale(false); setShowDrafts(false);
  };

  useEffect(() => {
    if (doctorGrade === '') return;
    let cancelled = false;
    api.doc.templatePreview(doctorGrade).then(({template, notice}) => {
      if (cancelled) return;
      const defaults = templatePlanDefaults(template);
      setPlan(current => applyTemplateDefaults(current, defaults, touchedRef.current, Boolean(c.care_plan)));
      setTemplateFields(new Set(Object.keys(defaults).filter(key => defaults[key] !== '' && !touchedRef.current.has(key) && !c.care_plan)));
      setTemplateNotice(notice ?? '');
      if (!touchedRef.current.has('config') && !c.care_plan && template?.config) setConfigDraft(JSON.stringify(template.config, null, 2));
    }).catch(() => { if (!cancelled) setTemplateNotice('Template unavailable. Review and enter the plan manually.'); });
    return () => { cancelled = true; };
  }, [doctorGrade]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    if (generating) return;
    if (selectedOption && draftStale) { setError('Clinical context changed. Generate and apply a new draft before saving.'); return; }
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
        exercise_context: exerciseAssessment,
        care_plan: { ...planFields, approved_activities: approved_activities.split(',').map(x => x.trim()).filter(Boolean),
          ...(step_goal ? { step_goal: Number(step_goal) } : {}), ...(config ? {config} : {}) },
        ...(selectedOption ? {suggestion_option_id: selectedOption, suggestion_draft_id: selectedDraftId, approve_care_plan: approved} : {}),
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
            <select required disabled={generating} value={doctorGrade} onChange={e => { setDoctorGrade(e.target.value === '' ? '' : Number(e.target.value)); setApproved(false); setDraftStale(true); setPlan(current => ({...current, approved_activities: '', activity_clearance: 'none'})); }}>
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
            <textarea aria-label="Clinical Note" rows={4} disabled={generating} value={note} onChange={e => { setNote(e.target.value); setApproved(false); setDraftStale(true); }}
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
              <strong>Clinical guideline drafts</strong>
              <p>Compare cited options, apply one to this form, and edit before approval. Exercise clearance, step targets and prescriptions require clinical assessment.</p>
              <button type="button" className="button primary" disabled={generating || busy} onClick={generateDraft}>
                {generating ? 'Retrieving clinical evidence…' : 'Draft with Clinical RAG'}
              </button>
              {generating && <p role="status">Preparing guideline-backed options. This can take up to a minute.</p>}
              {draftError && <p className="dash-error" role="alert">{draftError}</p>}
              {selectedOption && <p role="status">Applied: {suggestions?.options.find(option => option.id === selectedOption)?.title}. Review all populated fields before approval.</p>}
              {selectedOption && draftStale && <p className="dash-error">Grade or clinical notes changed. Generate and apply a new draft.</p>}
              {selectedOption && <button type="button" className="button" onClick={() => {setSelectedOption(''); setSelectedDraftId(''); setApproved(false);}}>Continue as a doctor-authored plan</button>}
            </div>
            {([
              ['clinical_findings', 'Clinical findings'], ['follow_up_date', 'Follow-up date (YYYY-MM-DD)'],
              ['follow_up_interval', 'Follow-up interval'], ['referral_instructions', 'Referral instructions'],
              ['activity_restrictions', 'Activity restrictions'], ['approved_activities', 'Approved activities (comma separated)'],
              ['step_goal', 'Patient-specific step goal'], ['glucose_instructions', 'Glucose monitoring instructions'],
              ['nutrition_guidance', 'Nutrition guidance'], ['precautions', 'Precautions'],
              ['prescription', 'Entered prescription'], ['medication_schedule', 'Medication reminder schedule'],
            ] as const).map(([key, label]) => <Fragment key={key}><label className="dash-label">{label} {templateFields.has(key) && <small>Template suggestion</small>}
              {(['follow_up_date', 'follow_up_interval', 'step_goal', 'approved_activities'] as string[]).includes(key)
                ? <input aria-label={label} type={key === 'step_goal' ? 'number' : key === 'follow_up_date' ? 'date' : 'text'} value={plan[key]}
                    onChange={e => { setApproved(false); setTouched(x => new Set(x).add(key)); setTemplateFields(x => { const next = new Set(x); next.delete(key); return next; }); setPlan(p => ({ ...p, [key]: e.target.value })); }} />
                : <textarea aria-label={label} rows={3} value={plan[key]}
                    onChange={e => { setApproved(false); setTouched(x => new Set(x).add(key)); setTemplateFields(x => { const next = new Set(x); next.delete(key); return next; }); setPlan(p => ({ ...p, [key]: e.target.value })); }} />}
            </label>{key === 'activity_restrictions' && <ExerciseRecommendations caseId={c.id} grade={doctorGrade}
              assessment={exerciseAssessment} selected={plan.approved_activities} disabled={generating || busy}
              onAssessment={value => {setExerciseAssessment(value); setApproved(false); setDraftStale(true);
                setPlan(current => ({...current, approved_activities: '', activity_clearance: 'none'}));}}
              onSelect={(name, selected) => {setApproved(false); setTouched(current => new Set(current).add('approved_activities'));
                setPlan(current => ({...current, approved_activities: toggleExercise(current.approved_activities, name, selected)}));}} />}</Fragment>)}
            <label className="dash-label">Activity clearance
              <select aria-label="Activity clearance" value={plan.activity_clearance} onChange={e => { setApproved(false); setPlan(p => ({ ...p, activity_clearance: e.target.value })); }}>
                <option value="">Not assessed</option><option value="none">No exercise clearance</option>
                <option value="limited">Limited activity</option><option value="approved">Approved as specified</option>
              </select>
            </label>
          </fieldset>
          {selectedOption && <label className="dash-label care-plan-approval"><input type="checkbox" checked={approved}
            onChange={e => setApproved(e.target.checked)} /> I reviewed and approve this edited care plan for the patient</label>}
          <label className="dash-label">Patient treatment type
            <select value={treatmentType} onChange={e => { setTreatmentTouched(true); setTreatmentType(e.target.value); }}>
              <option value="unspecified">Unspecified</option><option value="insulin">Insulin</option>
              <option value="oral">Oral medicine</option><option value="diet_only">Diet only</option>
            </select>
          </label>
          <label className="dash-label care-plan-approval"><input type="checkbox" checked={literacySupport}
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
            <button type="submit" className="button primary" id="doc-submit-review" disabled={busy || generating || Boolean(selectedOption && draftStale)}>
              {busy ? 'Saving…' : action === 'refer' ? 'Save & Refer ↗' : 'Save Review ✓'}
            </button>
          </div>
        </form>
      </div>
      {showDrafts && suggestions && <ClinicalDraftDialog draft={suggestions} onApply={applyDraft} onClose={() => setShowDrafts(false)} />}
    </div>
  );
}
