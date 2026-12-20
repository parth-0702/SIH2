import { LoadingImage } from './LoadingImage';
import { ScoreDetails } from './ScoreDetails';
import { labels, sides } from './EyeCapture';
import type { Eye, EyeGrades } from '../api';
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { api, type Case, type AiDraftResponse, type AiDraftOption, type PatientCareContext } from '../api';
import { GRADE_LABELS } from '../dash-utils';
import { LogoLoader } from './LogoLoader';
import { applyClinicalDraft, careContextPayload, careRequestError, clinicalDraftFields, DRAFT_SECTIONS } from '../clinical-draft';
import { DraftSources } from './DraftSources';
import { ClinicalDraftDialog } from './ClinicalDraftDialog';
import { ActivityChecks, ExerciseRecommendations } from './ExerciseRecommendations';
import { ExerciseSuggestionsTable } from './ExerciseSuggestionsTable';
import { clearanceForSelectedActivities, initialExerciseAssessment, toggleExercise } from '../exercise-context';
import {
  type ExerciseRowDecision,
  buildExerciseApprovalsPayload,
  emptyDecision,
  validateOverride,
} from '../exercise-suggestions';
import {
  FEATURE_KEYS, FEATURE_LABELS, GLUCOSE_CONTEXTS, HIDDEN_TAB_OPTIONS,
  configToForm, formToConfig, type ConfigFormState,
} from '../care-plan-config';
import { isReviewSaveDisabled, reviewSaveDisabledReason } from '../review-save-reason';
import measurementFields from '../../shared/review-measurements.json';
import { deleteWorkspaceDraft, loadReviewDraft, saveReviewDraft } from '../offline-capture';
import { draftMessage, queueDraftOperation, useDraftAutosave, useDraftRestore } from '../workspace-draft';

const PATIENT_FIELDS = [
  ['clinical_findings', 'Eye screening result'],
  ['nutrition_guidance', 'Food and drink'],
  ['glucose_instructions', 'Blood sugar checks'],
  ['activity_restrictions', 'Exercises to avoid'],
  ['precautions', 'Before you start'],
] as const satisfies ReadonlyArray<readonly [(typeof DRAFT_SECTIONS)[number][0], string]>;

const TREATMENT_LABELS: Record<string, string> = {
  unspecified: 'Unspecified',
  insulin: 'Insulin',
  oral: 'Oral medicine',
  diet_only: 'Diet only',
};

function parseConfigDraft(text: string): { config: Record<string, unknown> | null; error: string } {
  const trimmed = text.trim();
  if (!trimmed) return { config: null, error: '' };
  try {
    const parsed = JSON.parse(trimmed) as unknown;
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return { config: null, error: 'Configuration must be a JSON object' };
    }
    return { config: parsed as Record<string, unknown>, error: '' };
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Invalid JSON';
    const match = message.match(/position\s+(\d+)/i);
    return { config: null, error: match ? `Invalid JSON near character ${match[1]}: ${message}` : message };
  }
}

interface Props {
  c: Case;
  owner: number;
  onClose: () => void;
  onDone: (updated: Case, message?: string) => void;
  onTransfer?: () => void;
  onCancelTransfer?: () => void | Promise<void>;
}

type ReviewDraft = {
  caseUpdatedAt: Case['updated_at'];
  action: 'review' | 'refer';
  singleGrade: number | '';
  eyeGrades: EyeGrades;
  note: string;
  referralNote: string;
  plan: Record<string, string>;
  touched: string[];
  configForm: ConfigFormState;
  configDraft: string;
  configJsonMode: boolean;
  treatmentType: string;
  literacySupport: boolean;
  treatmentTouched: boolean;
  literacyTouched: boolean;
  suggestions: AiDraftResponse | null;
  localOnly: boolean;
  selectedDraftId: string;
  draftStale: boolean;
  selectedOption: string;
  exerciseAssessment: ReturnType<typeof initialExerciseAssessment>;
  careContext: PatientCareContext;
  careLists: {food_allergies: string; food_preferences: string; current_medications: string};
  exerciseDecisions: Record<string, ExerciseRowDecision>;
};

const restoreReview = (key: string) => loadReviewDraft<ReviewDraft>(key);

export default function DoctorReviewPanel(props: Props) {
  const draftKey = `doctor:${props.owner}:review:${props.c.id}`;
  const stored = useDraftRestore(draftKey, restoreReview);
  if (!stored) return <LogoLoader fullscreen label="Restoring review draft…" />;
  const current = stored.data?.caseUpdatedAt === props.c.updated_at;
  return <ReviewForm key={draftKey} {...props} draftKey={draftKey} draft={current ? stored.data : null}
    restoreError={stored.error} caseChanged={Boolean(stored.data && !current)} />;
}

function ReviewForm({ c, onClose, onDone, onTransfer, onCancelTransfer, draftKey, draft, restoreError, caseChanged }:
  Props & {draftKey: string; draft: ReviewDraft | null; restoreError: boolean; caseChanged: boolean}) {
  const [cancelling, setCancelling] = useState(false);
  const [action, setAction] = useState<'review' | 'refer'>(draft?.action ?? (c.status === 'Referred' ? 'refer' : 'review'));
  const [singleGrade, setSingleGrade] = useState<number | ''>(draft?.singleGrade ?? c.doctor_grade ?? '');
  const [eyeGrades, setEyeGrades] = useState<EyeGrades>(draft?.eyeGrades ?? c.eye_grades ?? {});
  const captured = sides.filter(side => c.eyes?.[side]);
  const doctorGrade = !captured.length ? singleGrade : captured.every(side => eyeGrades[side] != null)
    ? Math.max(...captured.map(side => eyeGrades[side]!)) : '';
  function changeGrade(value: string, side?: Eye) {
    if (side) setEyeGrades(prev => ({...prev, [side]: value === '' ? undefined : Number(value)}));
    else setSingleGrade(value === '' ? '' : Number(value));
    setApproved(false); setDraftStale(true); setExerciseDecisions({});
    setPlan(current => ({...current, approved_activities: '', activity_clearance: 'none', step_goal: ''}));
  }
  const [note, setNote] = useState(draft?.note ?? c.doctor_note ?? '');
  const [referralNote, setReferralNote] = useState(draft?.referralNote ?? c.referral_note ?? '');
  const [plan, setPlan] = useState(() => {
    const initial = { clinical_findings: '', follow_up_date: '', follow_up_interval: '',
    referral_instructions: '', activity_clearance: '', activity_restrictions: '', glucose_instructions: '',
    nutrition_guidance: '', precautions: '', prescription: '', medication_schedule: '',
    approved_activities: '', step_goal: '',
    ...Object.fromEntries(Object.entries(c.care_plan?.plan ?? {}).filter(([key]) => key !== 'config').map(([key, value]) =>
      [key, Array.isArray(value) ? value.join(', ') : String(value ?? '')])) };
    return {...initial, activity_clearance: clearanceForSelectedActivities(initial.activity_clearance, initial.approved_activities) || 'none', ...draft?.plan};
  });
  const [carePlanFieldsOpen, setCarePlanFieldsOpen] = useState(() =>
    ['clinical_findings', 'nutrition_guidance', 'glucose_instructions', 'precautions', 'activity_restrictions']
      .some(key => Boolean(String(draft?.plan[key] ?? (c.care_plan?.plan as Record<string, unknown> | undefined)?.[key] ?? '').trim())));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [touched, setTouched] = useState(() => new Set(draft?.touched));
  const [templateFields, setTemplateFields] = useState<Set<string>>(new Set());
  const [templateNotice, setTemplateNotice] = useState('');
  const initialConfig = c.care_plan?.plan?.config && typeof c.care_plan.plan.config === 'object'
    ? c.care_plan.plan.config as Record<string, unknown>
    : { schema_version: 1 };
  const [configForm, setConfigForm] = useState<ConfigFormState>(() => draft?.configForm ?? configToForm(initialConfig));
  const [configDraft, setConfigDraft] = useState(() => draft?.configDraft ?? JSON.stringify(initialConfig, null, 2));
  const [configJsonOpen, setConfigJsonOpen] = useState(draft?.configJsonMode ?? false);
  const [configJsonMode, setConfigJsonMode] = useState(draft?.configJsonMode ?? false);
  const [treatmentType, setTreatmentType] = useState(draft?.treatmentType ?? 'unspecified');
  const [literacySupport, setLiteracySupport] = useState(draft?.literacySupport ?? false);
  const [treatmentTouched, setTreatmentTouched] = useState(draft?.treatmentTouched ?? false);
  const [literacyTouched, setLiteracyTouched] = useState(draft?.literacyTouched ?? false);
  const [suggestions, setSuggestions] = useState<AiDraftResponse | null>(draft?.suggestions ?? null);
  const [localOnly, setLocalOnly] = useState(draft?.localOnly ?? false);
  const [generating, setGenerating] = useState(false);
  const [preview, setPreview] = useState<AiDraftResponse | null>(null);
  const [aiPreview, setAiPreview] = useState<AiDraftResponse | null>(null);
  const [aiStatus, setAiStatus] = useState('');
  const [draftError, setDraftError] = useState('');

  const [selectedDraftId, setSelectedDraftId] = useState(draft?.selectedDraftId ?? '');
  const [draftStale, setDraftStale] = useState(draft?.draftStale ?? false);
  const [selectedOption, setSelectedOption] = useState(draft?.selectedOption ?? '');
  const [approved, setApproved] = useState(false);
  const [exerciseAssessment, setExerciseAssessment] = useState(() => draft?.exerciseAssessment ?? initialExerciseAssessment(c.exercise_context));
  const [careContext, setCareContext] = useState<PatientCareContext>(draft?.careContext ?? c.care_context ?? {});
  const careDetails = useRef<HTMLDetailsElement>(null);
  const measurementErrors = Object.entries(measurementFields).flatMap(([key, {label, min, max}]) => {
    const value: unknown = careContext.recent_vitals?.[key];
    if (value == null || value === '') return [];
    if (typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max) return [];
    return [{key, message: `${label} must be a number from ${min} to ${max}. Leave it blank if unrecorded.`}];
  });
  const validateMeasurements = () => {
    const first = measurementErrors[0];
    const details = careDetails.current;
    if (!first || !details) return !first;
    details.open = true;
    details.querySelector<HTMLInputElement>(`input[name="${first.key}"]`)?.focus();
    return false;
  };
  // Saved entries already appear as chips. Only keep unfinished input here.
  const [careLists, setCareLists] = useState({food_allergies: '', food_preferences: '', avoided_foods: '', current_medications: '', ...draft?.careLists});
  const updateCareContext = (next: PatientCareContext) => {
    setCareContext(next); setApproved(false); setDraftStale(true);
  };
  const [exerciseDecisions, setExerciseDecisions] = useState<Record<string, ExerciseRowDecision>>(draft?.exerciseDecisions ?? {});
  const reviewSaved = useRef(false);
  const snapshot: ReviewDraft = {
    caseUpdatedAt: c.updated_at, action, singleGrade, eyeGrades, note, referralNote, plan, touched: [...touched],
    configForm, configDraft, configJsonMode, treatmentType, literacySupport, treatmentTouched, literacyTouched,
    suggestions, localOnly, selectedDraftId, draftStale, selectedOption, exerciseAssessment, careContext,
    careLists, exerciseDecisions,
  };
  const draftStatus = useDraftAutosave(reviewSaved.current ? null : draftKey, JSON.stringify(snapshot), saveReviewDraft);
  const [exerciseSelectionNotice, setExerciseSelectionNotice] = useState('');
  const touchedRef = useRef(touched);
  touchedRef.current = touched;

  const setExerciseDecision = (exerciseId: string, next: ExerciseRowDecision) => {
    setExerciseDecisions(current => ({...current, [exerciseId]: next}));
    setApproved(false);
  };
  const draftRequest = useRef<AbortController | null>(null);

  const closePreview = () => {
    draftRequest.current?.abort();
    setPreview(null);
    setAiPreview(null);
    setAiStatus('');
  };
  useEffect(() => {
    closePreview();
    setGenerating(false);
    return () => draftRequest.current?.abort();
  }, [c.id]);

  const generateDraft = async (guidelinesOnly = false) => {
    if (!validateMeasurements()) return;
    closePreview();
    const controller = new AbortController();
    draftRequest.current = controller;
    const {signal} = controller;
    const context = {
      ...(doctorGrade === '' ? {} : {doctor_grade: doctorGrade}), doctor_note: note.trim(),
      exercise_context: exerciseAssessment, care_context: careContextPayload(careContext),
    };
    setGenerating(true);
    setDraftError('');
    try {
      // Fetch local evidence first, even on a single-worker backend.
      const local = await api.doc.generateAiDraft(c.id, context, true, signal);
      if (signal.aborted) return;
      setPreview(local);
    } catch (err) {
      if (!signal.aborted) setDraftError(careRequestError(err, 'Could not load guideline evidence.'));
      return;
    } finally {
      if (!signal.aborted) setGenerating(false);
    }
    if (guidelinesOnly || signal.aborted) return;
    setAiStatus('AI personalization is running. You can review the local draft now.');
    try {
      const ai = await api.doc.generateAiDraft(c.id, context, false, signal);
      if (signal.aborted) return;
      setAiPreview(ai);
      setAiStatus('AI personalization is ready.');
    } catch {
      if (!signal.aborted) setAiStatus('No verified AI draft is available. You can still edit this local draft.');
    }
  };

  const applyDraft = (option: AiDraftOption) => {
    if (!preview) return;
    setSuggestions(preview);
    setExerciseDecisions({});
    const fields = clinicalDraftFields(option.plan);
    setPlan(current => applyClinicalDraft(current, option.plan));
    setTouched(current => new Set([...current, ...Object.keys(fields), 'config']));
    setTemplateFields(new Set());
    setSelectedOption(option.id); setSelectedDraftId(preview.draft_id);
    setCarePlanFieldsOpen(true);

    setApproved(false); setDraftStale(false); closePreview();
  };

  useEffect(() => {
    if (doctorGrade === '') return;
    let cancelled = false;
    api.doc.templatePreview(doctorGrade).then(({template, notice}) => {
      if (cancelled) return;
      // Templates may configure app layout/features, never fill patient care advice.
      // Diet/exercise narratives must come from the personalized generator or doctor.
      setTemplateFields(new Set());
      setTemplateNotice(notice?.startsWith('No clinically validated care-plan template') ? '' : notice || '');
      if (!touchedRef.current.has('config') && !c.care_plan && template?.config) {
        const next = template.config as Record<string, unknown>;
        setConfigForm(configToForm(next));
        setConfigDraft(JSON.stringify(next, null, 2));
      }
    }).catch(() => { if (!cancelled) setTemplateNotice('Template unavailable. Review and enter the plan manually.'); });
    return () => { cancelled = true; };
  }, [doctorGrade]);

  const configParse = useMemo(() => parseConfigDraft(configDraft), [configDraft]);
  const saveGate = { busy, generating, selectedOption, draftStale, approved };
  const saveDisabled = isReviewSaveDisabled(saveGate);
  const saveDisabledReason = reviewSaveDisabledReason(saveGate);
  const enabledFeatures = FEATURE_KEYS.filter(key => configForm.features[key]);

  const updateConfigForm = (next: ConfigFormState) => {
    setConfigForm(next);
    setApproved(false);
    setTouched(x => new Set(x).add('config'));
    if (!configJsonMode) setConfigDraft(JSON.stringify(formToConfig(next), null, 2));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setExerciseSelectionNotice('');
    if (generating) return;
    if (!validateMeasurements()) return;
    if (selectedOption && draftStale) { setError('Clinical context changed. Generate and apply a new draft before saving.'); return; }
    if (selectedOption && !approved) { setError('Review every field and approve the selected draft before saving.'); return; }
    if (action === 'refer' && !referralNote.trim()) {
      setError('Referral note is required when referring a case.'); return;
    }
    if (configJsonMode && configDraft.trim() && configParse.error) {
      setError(`Fix patient app settings JSON before saving. ${configParse.error}`);
      return;
    }
    if (plan.approved_activities.trim() && !['limited', 'approved'].includes(plan.activity_clearance)) {
      setExerciseSelectionNotice('Approve the selected activities, approve with limits, or clear the selection.');
      document.getElementById('review-activity-section')?.scrollIntoView({behavior: 'smooth', block: 'start'});
      return;
    }
    if (!plan.approved_activities.trim() && ['limited', 'approved'].includes(plan.activity_clearance)) {
      setExerciseSelectionNotice('Select an available activity or choose No exercise clearance.');
      document.getElementById('review-activity-section')?.scrollIntoView({behavior: 'smooth', block: 'start'});
      return;
    }
    const suggestionBlock = suggestions?.exercise_suggestions;
    if (suggestionBlock) {
      const allItems = [
        ...suggestionBlock.suggestions,
        ...(suggestionBlock.restricted_activities ?? []),
      ];
      const seenIds = new Set<string>();
      for (const item of allItems) {
        if (seenIds.has(item.exercise_id)) continue;
        seenIds.add(item.exercise_id);
        const decision = exerciseDecisions[item.exercise_id] ?? emptyDecision();
        const overrideError = validateOverride(decision, item.status);
        if (overrideError) {
          setError(`${item.title}: ${overrideError}`);
          return;
        }
        if (decision.action === 'approve' && item.status === 'Not recommended') {
          setError(`${item.title}: Not recommended items cannot be approved without an override.`);
          return;
        }
      }
    }
    setBusy(true);
    try {
      const config = configJsonMode
        ? (configDraft.trim() ? configParse.config ?? undefined : undefined)
        : formToConfig(configForm);
      const { step_goal, approved_activities, ...planFields } = plan;
      const exerciseApprovals = suggestionBlock
        ? buildExerciseApprovalsPayload(
          suggestionBlock.suggestions,
          exerciseDecisions,
          suggestionBlock.restricted_activities ?? [],
        )
        : undefined;
      const updated = await api.doc.review(c.id, {
        action,
        doctor_grade: doctorGrade === '' ? undefined : doctorGrade,
        ...(captured.length ? {eye_grades: eyeGrades} : {}),
        doctor_note: note,
        referral_note: referralNote,
        exercise_context: exerciseAssessment,
        care_context: careContextPayload(careContext),
        care_plan: { ...planFields, approved_activities: approved_activities.split(',').map(x => x.trim()).filter(Boolean),
          ...(step_goal ? { step_goal: Number(step_goal) } : {}), ...(config ? {config} : {}) },
        ...(selectedOption ? {suggestion_option_id: selectedOption, suggestion_draft_id: selectedDraftId, approve_care_plan: approved} : {}),
        ...(exerciseApprovals && exerciseApprovals.length ? {exercise_approvals: exerciseApprovals} : {}),
      });
      reviewSaved.current = true;
      await queueDraftOperation(draftKey, () => deleteWorkspaceDraft(draftKey)).catch(() => {});
      if (updated.patient_id && (treatmentTouched || literacyTouched)) {
        try {
          await api.doc.setPatientProfile(updated.patient_id, {
            ...(treatmentTouched ? {treatment_type: treatmentType} : {}),
            ...(literacyTouched ? {literacy_support: literacySupport} : {}),
          });
        } catch {
          onDone(updated, 'The review was saved. The patient profile settings could not be updated.');
          return;
        }
      }
      onDone(updated);
    } catch (err) {
      const message = careRequestError(err, 'Review failed');
      if (message.includes('Exercise selection requires')) {
        setExerciseSelectionNotice('Activity was not saved. Complete the clinical factors, then select an available exercise and set clearance.');
        document.getElementById('review-activity-section')?.scrollIntoView({behavior: 'smooth', block: 'start'});
      } else {
        setError(message);
      }
    } finally {
      setBusy(false);
    }
  };

  const appliedOption = suggestions?.options.find(option => option.id === selectedOption);
  const fieldHelp: Record<string, string> = {
    nutrition_guidance: 'Give a meal or drink example and a swap. If a review is pending, explain what to keep eating.',
    activity_restrictions: 'List movements to avoid. Approve activities separately below.',
    glucose_instructions: 'Explain when to check blood sugar and what to record.',
    precautions: 'Explain when to wait or contact the care team.',
    clinical_findings: 'Explain the eye result in everyday words.',
  };
  const renderPlanField = (key: keyof typeof plan, label: string) => (
    <div key={key}>
    <label className="dash-label" key={key}>{label} {templateFields.has(key) && <small>Template suggestion</small>}
      {fieldHelp[key] && <small className="field-help">{fieldHelp[key]}</small>}
      {(['follow_up_date', 'follow_up_interval', 'step_goal'] as string[]).includes(key)
        ? <input aria-label={label} type={key === 'step_goal' ? 'number' : key === 'follow_up_date' ? 'date' : 'text'} value={plan[key]}
            onChange={e => { setApproved(false); setTouched(x => new Set(x).add(key)); setTemplateFields(x => { const next = new Set(x); next.delete(key); return next; }); setPlan(p => ({ ...p, [key]: e.target.value })); }} />
        : <textarea aria-label={label} rows={Math.max(3, Math.min(10, Math.ceil(plan[key].length / 65) + 1))} value={plan[key]}
            onChange={e => { setApproved(false); setTouched(x => new Set(x).add(key)); setTemplateFields(x => { const next = new Set(x); next.delete(key); return next; }); setPlan(p => ({ ...p, [key]: e.target.value })); }} />}
    </label>
    </div>
  );

  return (
    <div className="modal-overlay" onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      {busy && <LogoLoader fullscreen label="Saving the clinical review…" />}
      <div className="modal-card review-modal" role="dialog" aria-modal="true">
        <div className="modal-header">
          <div>
            <h2 className="modal-title">Review {c.patient_name}</h2>
            <p className="modal-meta">Screening: Grade {c.ai_grade} — {GRADE_LABELS[c.ai_grade ?? 0]}. Confirm the grade yourself before saving.</p>
          </div>
          <button className="modal-close" onClick={onClose} aria-label="Close">✕</button>
        </div>

        <form className="review-form" onSubmit={handleSubmit} >
          <p className="dash-note" role="status">{draftMessage(draftStatus, Boolean(draft), restoreError) ||
            (caseChanged ? 'The saved case changed since this draft was written. Review the current details before editing.' : '')}</p>
          <h3 className="review-step-title"><span>1</span> Review the eye screening</h3>
          {!captured.length && <ScoreDetails score={c} />}
          {c.missing_eye_reason && <p>Only one eye captured. {c.missing_eye_reason}</p>}
          {c.laterality_override && <p>Operator’s label check — {c.laterality_override}</p>}
          <div className="eye-grid eye-review">
            {(captured.length ? captured : [undefined]).map(side => (
              <div className="eye-slot" key={side ?? 'legacy'}>
                {side && <>
                  <strong>{labels[side]} · AI grade {c.eyes?.[side]?.ai_grade}</strong>
                  <ScoreDetails score={c.eyes?.[side]} compact />
                  <LoadingImage src={api.doc.imageUrl(c.id, 'photo') + '&eye=' + side} alt={labels[side]} />
                </>}
                <label className="dash-label">
                  {side ? labels[side] + ' grade' : 'Your retinal grade'}
                  <select required disabled={generating} value={side ? eyeGrades[side] ?? '' : doctorGrade}
                    onChange={e => changeGrade(e.target.value, side)}>
                    <option value="">Select your grade</option>
                    {[0,1,2,3,4].map(g => <option key={g} value={g}>Grade {g} — {GRADE_LABELS[g]}</option>)}
                  </select>
                </label>
              </div>
            ))}
          </div>
          {captured.length === 2 && <p>Overall grade for the care plan (higher of both eyes) — {doctorGrade === '' ? 'Grade both eyes first' : doctorGrade}</p>}
          {templateNotice && <p className="review-note">{templateNotice}</p>}

          {/* Clinical note */}
          <label className="dash-label">
            Clinical note
            <textarea aria-label="Clinical Note" rows={4} disabled={generating} value={note} onChange={e => { setNote(e.target.value); setApproved(false); setDraftStale(true); }}
              placeholder="Observations, recommendations, follow-up instructions…" />
          </label>

          <details className="review-collapsible" ref={careDetails}>
            <summary>Patient details for a more specific draft <small>Optional · only enter known facts</small>
              {measurementErrors.length > 0 && <small className="dash-error"> · Check measurements</small>}
            </summary>
          <fieldset className="action-fieldset" disabled={generating || busy}>
            <legend>Known clinical details</legend>
            <p>Age {c.patient_age} and retinal grades are included automatically. Do not enter names or contact details.</p>
            <label className="dash-label">Confirmed diagnosis
              <input maxLength={200} value={careContext.clinician_confirmed_diagnosis ?? ''} onChange={e => updateCareContext({...careContext, clinician_confirmed_diagnosis: e.target.value})} />
            </label>
            <label className="dash-label">Usual diet
              <select aria-label="Usual diet" value={careContext.dietary_pattern ?? 'unknown'} onChange={e => updateCareContext({...careContext, dietary_pattern: e.target.value as PatientCareContext['dietary_pattern']})}>
                <option value="unknown">Not recorded</option><option value="vegetarian">Vegetarian</option><option value="vegan">Vegan</option><option value="mixed">Mixed diet</option>
              </select>
            </label>
            <p className="review-helper">Record allergies separately. Allergies and avoided foods take priority over likes.</p>
            {(['food_allergies', 'food_preferences', 'avoided_foods', 'current_medications'] as const).map(key => {
              const items = careContext[key] ?? [];
              const addItems = (raw: string) => {
                const incoming = raw.split(',').map(v => v.trim()).filter(Boolean);
                if (!incoming.length) return;
                const next = [...items, ...incoming].filter((v, i, all) =>
                  all.findIndex(x => x.toLowerCase() === v.toLowerCase()) === i).slice(0, 20);
                if (key !== 'current_medications') {
                  const exclusions = [...(careContext.food_allergies ?? []), ...(careContext.avoided_foods ?? []),
                    ...(key === 'food_preferences' ? [] : next)].map(x => x.toLowerCase());
                  const likes = key === 'food_preferences' ? next : careContext.food_preferences ?? [];
                  updateCareContext({...careContext, [key]: next, food_preferences: likes.filter(v => !exclusions.includes(v.toLowerCase()))});
                  return;
                }
                updateCareContext({...careContext, [key]: next});
              };
              const suggestionsForKey = {
                food_allergies: ['Peanuts', 'Dairy', 'Gluten', 'Shellfish'],
                food_preferences: ['Millets', 'Green leafy vegetables', 'Dal'],
                avoided_foods: ['Sugary drinks', 'Fried foods'],
                current_medications: ['Metformin', 'Insulin', 'Glimepiride', 'Statins'],
              }[key];
              const label = {
                food_allergies: 'Food allergies (for safety)',
                food_preferences: 'Foods the patient likes',
                avoided_foods: 'Foods the patient avoids by choice',
                current_medications: 'Current medicines',
              }[key];
              return (
                <div className="dash-label" key={key}>
                  <span>{label}</span>
                  {items.length > 0 && (
                    <div className="care-chip-list">
                      {items.map(item => (
                        <span className="care-chip" key={item}>
                          {item}
                          <button type="button" aria-label={`Remove ${item}`} onClick={() => {
                            updateCareContext({...careContext, [key]: items.filter(x => x !== item)});
                          }}>×</button>
                        </span>
                      ))}
                    </div>
                  )}
                  <input
                    maxLength={200}
                    aria-label={label}
                    placeholder="Type and press Enter…"
                    value={careLists[key]}
                    onChange={e => {
                      const val = e.target.value;
                      if (val.includes(',')) {
                        const parts = val.split(',');
                        const tail = parts.pop() ?? '';
                        addItems(parts.join(','));
                        setCareLists(current => ({...current, [key]: tail}));
                      } else {
                        setCareLists(current => ({...current, [key]: val}));
                      }
                    }}
                    onKeyDown={e => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        addItems(careLists[key]);
                        setCareLists(current => ({...current, [key]: ''}));
                      }
                    }}
                    onBlur={() => {
                      if (careLists[key].trim()) {
                        addItems(careLists[key]);
                        setCareLists(current => ({...current, [key]: ''}));
                      }
                    }}
                  />
                  <div className="care-suggest-row">
                    {suggestionsForKey.filter(s => !items.some(x => x.toLowerCase() === s.toLowerCase())).map(s => (
                      <button key={s} type="button" className="care-suggest-btn" onClick={() => addItems(s)}>+ {s}</button>
                    ))}
                  </div>
                </div>
              );
            })}
            {Object.entries(measurementFields).map(([key, {label, min, max}]) => {
              const fieldError = measurementErrors.find(entry => entry.key === key)?.message;
              return <label className="dash-label" key={key}>{label} — clinician recorded
              <input type="number" min={min} max={max} step="any" name={key} aria-invalid={Boolean(fieldError)}
                onInvalid={() => { if (careDetails.current) careDetails.current.open = true; }}
                aria-describedby={fieldError ? `review-${key}-error` : undefined}
                value={careContext.recent_vitals?.[key] ?? ''} onChange={e => {
                const vitals = {...careContext.recent_vitals};
                if (e.target.value === '') delete vitals[key]; else vitals[key] = Number(e.target.value);
                updateCareContext({...careContext, recent_vitals: vitals});
              }} />
              {fieldError && <span className="dash-error" id={`review-${key}-error`}>{fieldError}</span>}
            </label>;
            })}
          </fieldset>
          </details>

          {/* Action */}
          <fieldset className="action-fieldset">
            <legend>What will you do?</legend>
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

          <ActivityChecks assessment={exerciseAssessment} disabled={busy || generating}
              onAssessment={value => {setExerciseAssessment(value); setApproved(false); setDraftStale(true);
                setExerciseDecisions({});
                setExerciseSelectionNotice('');
                setPlan(current => ({...current, approved_activities: '', activity_clearance: 'none', step_goal: ''}));}}
          />
          <h3 className="review-step-title"><span>2</span> Plan for the patient</h3>
          <fieldset className="action-fieldset">
            <legend>Care plan</legend>
            <div className="care-options" aria-label="Care-plan draft options">
              <button type="button" className="button primary" disabled={generating || busy} onClick={() => generateDraft(localOnly)}>
                {generating ? 'Preparing your draft…' : 'Generate draft'}
              </button>
              <label className="care-plan-approval"><input type="checkbox" checked={localOnly} disabled={busy || generating}
                onChange={event => setLocalOnly(event.target.checked)} /> Use guidelines only</label>
              {draftError && <p className="dash-error" role="alert">{draftError}</p>}
              {selectedOption && !draftStale && <p role="status">{suggestions?.generation_mode === 'guideline_only' ? 'Guideline draft' : 'AI draft'} added. Check the text before approving it.</p>}
              {selectedOption && draftStale && <p className="dash-error">Case details changed. Generate and apply a new draft.</p>}
              {selectedOption && <button type="button" className="button" onClick={() => {setSelectedOption(''); setSelectedDraftId(''); setApproved(false);}}>Use as my own plan</button>}
            </div>
            <details className="review-collapsible review-patient-plan" open={carePlanFieldsOpen}
              onToggle={e => setCarePlanFieldsOpen((e.target as HTMLDetailsElement).open)}>
              <summary>What the patient will read</summary>
              <div className="plan-edit-grid">{PATIENT_FIELDS.map(([key, label]) => renderPlanField(key, label))}</div>
              {appliedOption && suggestions && !draftStale && <details className="plan-references">
                <summary>Draft sources</summary>
                {PATIENT_FIELDS.map(([key, label]) => <div key={key}><b>{label}</b>
                  <DraftSources field={key} record={appliedOption} mode={suggestions.generation_mode} edited={plan[key] !== appliedOption.plan[key]} /></div>)}
              </details>}
            </details>
          </fieldset>

          <h3 className="review-step-title"><span>3</span> Exercise decision</h3>
          <fieldset className="action-fieldset" id="review-activity-section">
            <legend>What can the patient do?</legend>

            {exerciseSelectionNotice && <p className="exercise-warning" role="status">{exerciseSelectionNotice}</p>}
            <ExerciseRecommendations caseId={c.id} grade={doctorGrade}
              assessment={exerciseAssessment} selected={plan.approved_activities} disabled={generating || busy}
              onReviewChecks={() => {
                const checks = document.querySelector<HTMLDetailsElement>('#activity-checks');
                if (!checks) return;
                checks.open = true;
                checks.querySelector('summary')?.focus({preventScroll:true});
                checks.scrollIntoView({block:'start'});
              }}
              onSelect={(name, selected) => {setApproved(false); setTouched(current => new Set(current).add('approved_activities'));
                setExerciseSelectionNotice('');
                setPlan(current => {
                  const activities = toggleExercise(current.approved_activities, name, selected);
                  return {...current, approved_activities: activities,
                    activity_clearance: 'none', step_goal: activities ? current.step_goal : ''};
                });}}
              onInvalidSelection={() => {setApproved(false);
                setExerciseDecisions({});
                setExerciseSelectionNotice('Previous activity choices were removed because the current assessment does not permit them.');
                setPlan(current => ({...current, approved_activities: '', activity_clearance: 'none', step_goal: ''}));}} />
            {plan.approved_activities.trim() && <div className="activity-decision">
              <label className="dash-label">Selected: {plan.approved_activities}
                <select aria-label="Activity clearance" value={plan.activity_clearance} onChange={event => {
                  const decision = event.target.value;
                  setApproved(false);
                  setExerciseSelectionNotice('');
                  if (decision === 'clear') {
                    setExerciseDecisions({});
                    setPlan(current => ({...current, approved_activities: '', activity_clearance: 'none', step_goal: ''}));
                  } else {
                    setPlan(current => ({...current, activity_clearance: decision}));
                  }
                }}>
                  <option value="none" disabled>How should the patient proceed?</option>
                  <option value="approved">Approve the selected activities</option>
                  <option value="limited">Approve with limits</option>
                  <option value="clear">Clear selection and withhold exercise</option>
                </select>
              </label>
              {plan.activity_clearance === 'limited' && <p>Record the limits in Exercises to avoid.</p>}
            </div>}
            {((plan.approved_activities.trim() && plan.activity_clearance !== 'none') || plan.step_goal) && (
            <details className="review-collapsible">
              <summary>Set a step goal <small>Only after individual assessment</small></summary>
              {renderPlanField('step_goal', 'Patient-specific step goal')}
            </details>)}
            {/* Only render when draft dialog is closed — native <dialog> was intercepting Override clicks. */}
            {!preview && suggestions?.exercise_suggestions ? (
              <details className="review-collapsible">
                <summary>Advanced safety review <small>Optional exclusions and overrides</small></summary>
                <p className="review-helper">These decisions are recorded for review. Only activities selected in the patient-specific list above can reach the patient.</p>
              <ExerciseSuggestionsTable
                block={suggestions.exercise_suggestions}
                sources={suggestions.options.flatMap(option => option.sources)
                  .filter((source, index, list) => list.findIndex(item => item.id === source.id) === index)}
                evidenceTableId="review-exercise-evidence"
                decisions={exerciseDecisions}
                onDecision={setExerciseDecision}
                disabled={generating || busy}
              />
              </details>
            ) : null}
          </fieldset>
          {selectedOption && <label className="dash-label care-plan-approval"><input type="checkbox" checked={approved}
            onChange={e => setApproved(e.target.checked)} /> I reviewed and approve this edited care plan for the patient</label>}
          <details className="review-collapsible review-app-settings">
            <summary>Patient app settings <small>Optional · features, reminders and display</small></summary>
          <label className="dash-label">Patient treatment type
            <select value={treatmentType} onChange={e => { setTreatmentTouched(true); setTreatmentType(e.target.value); }}>
              <option value="unspecified">Unspecified</option><option value="insulin">Insulin</option>
              <option value="oral">Oral medicine</option><option value="diet_only">Diet only</option>
            </select>
          </label>
          <label className="dash-label care-plan-approval"><input type="checkbox" checked={literacySupport}
            onChange={e => { setLiteracyTouched(true); setLiteracySupport(e.target.checked); }} /> Show icon-led summaries in the patient app</label>

          <fieldset className="action-fieldset care-plan-config-fieldset" disabled={configJsonMode}>
            <legend>Patient app features &amp; reminders</legend>
            <div className="admin-check-grid">
              {FEATURE_KEYS.map(feature => (
                <label key={feature} className="admin-check">
                  <input
                    type="checkbox"
                    checked={configForm.features[feature]}
                    onChange={e => updateConfigForm({
                      ...configForm,
                      features: { ...configForm.features, [feature]: e.target.checked },
                    })}
                  />
                  {FEATURE_LABELS[feature]}
                </label>
              ))}
            </div>
            <div className="admin-editor-grid" style={{ marginTop: 12 }}>
              <label className="dash-label">
                Follow-up interval (days)
                <input type="number" min={1} max={730} value={configForm.followUpIntervalDays}
                  onChange={e => updateConfigForm({ ...configForm, followUpIntervalDays: e.target.value })} />
              </label>
              <label className="dash-label">
                Glucose checks per day
                <input type="number" min={0} max={12} value={configForm.glucosePerDay}
                  onChange={e => updateConfigForm({ ...configForm, glucosePerDay: e.target.value })} />
              </label>
              <label className="dash-label">
                Urgency level
                <select value={configForm.urgencyLevel}
                  onChange={e => updateConfigForm({ ...configForm, urgencyLevel: e.target.value as ConfigFormState['urgencyLevel'] })}>
                  <option value="">Not set</option>
                  <option value="routine">Routine</option>
                  <option value="elevated">Elevated</option>
                  <option value="urgent">Urgent</option>
                </select>
              </label>
              <div className="care-plan-check-field span-2">
                <span className="care-plan-check-legend">Glucose contexts</span>
                <div className="admin-check-grid" role="group" aria-label="Glucose contexts">
                  {GLUCOSE_CONTEXTS.map(ctx => (
                    <label key={ctx} className="admin-check">
                      <input
                        type="checkbox"
                        checked={configForm.glucoseContexts.includes(ctx)}
                        onChange={e => updateConfigForm({
                          ...configForm,
                          glucoseContexts: e.target.checked
                            ? [...configForm.glucoseContexts, ctx]
                            : configForm.glucoseContexts.filter(item => item !== ctx),
                        })}
                      />
                      <span>{ctx}</span>
                    </label>
                  ))}
                </div>
              </div>
              <div className="care-plan-check-field span-2">
                <span className="care-plan-check-legend">Hidden tabs</span>
                <div className="admin-check-grid" role="group" aria-label="Hidden tabs">
                  {HIDDEN_TAB_OPTIONS.map(tab => (
                    <label key={tab} className="admin-check">
                      <input
                        type="checkbox"
                        checked={configForm.hiddenTabs.includes(tab)}
                        onChange={e => updateConfigForm({
                          ...configForm,
                          hiddenTabs: e.target.checked
                            ? [...configForm.hiddenTabs, tab]
                            : configForm.hiddenTabs.filter(item => item !== tab),
                        })}
                      />
                      <span>{tab}</span>
                    </label>
                  ))}
                </div>
              </div>
            </div>
          </fieldset>

          <details
            className="admin-advanced"
            open={configJsonOpen}
            onToggle={e => setConfigJsonOpen((e.target as HTMLDetailsElement).open)}
          >
            <summary>Advanced: edit JSON</summary>
            <p className="queue-subtitle">Raw care-plan config. Keep <code>schema_version</code>. Enabling edit mode disables the labelled controls above.</p>
            <label className="admin-check">
              <input
                type="checkbox"
                checked={configJsonMode}
                onChange={e => {
                  const on = e.target.checked;
                  if (on) setConfigDraft(JSON.stringify(formToConfig(configForm), null, 2));
                  else if (configParse.config) setConfigForm(configToForm(configParse.config));
                  setConfigJsonMode(on);
                }}
              />
              Edit JSON directly
            </label>
            <label className="dash-label">
              Patient app settings JSON
              <textarea
                rows={8}
                value={configDraft}
                readOnly={!configJsonMode}
                aria-invalid={Boolean(configJsonMode && configParse.error)}
                onChange={e => {
                  setApproved(false);
                  setTouched(x => new Set(x).add('config'));
                  setConfigDraft(e.target.value);
                  const parsed = parseConfigDraft(e.target.value);
                  if (parsed.config) setConfigForm(configToForm(parsed.config));
                }}
              />
            </label>
            {configJsonMode && configParse.error ? (
              <span className="field-error" role="alert">{configParse.error}</span>
            ) : (
              <span className="field-hint">schema_version is preserved in form output.</span>
            )}
          </details>

          <section className="care-plan-patient-summary" aria-label="Patient app summary">
            <h3>What the patient will see</h3>
            <dl className="care-plan-patient-summary-grid">
              <div><dt>Treatment type</dt><dd>{TREATMENT_LABELS[treatmentType] ?? treatmentType}</dd></div>
              <div><dt>Icon-led summaries</dt><dd>{literacySupport ? 'On' : 'Off'}</dd></div>
              <div><dt>Enabled features</dt><dd>{enabledFeatures.length ? enabledFeatures.map(k => FEATURE_LABELS[k]).join(', ') : 'None selected'}</dd></div>
              <div><dt>Follow-up interval</dt><dd>{configForm.followUpIntervalDays ? `${configForm.followUpIntervalDays} days` : 'Not set'}</dd></div>
              <div><dt>Urgency</dt><dd>{configForm.urgencyLevel || 'Not set'}</dd></div>
            </dl>
          </section>
          </details>

          {/* Call patient — use Boolean so urgent:0 does not render a stray "0" */}
          {c.urgent ? (
            <a href={`tel:${c.patient_mobile}`} className="call-btn-large">
              📞 Call Patient {c.severity_priority === false ? '(Review)' : '(Urgent)'} {c.patient_mobile}
            </a>
          ) : null}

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
            {c.status === 'Pending' && onTransfer && !c.open_transfer_request ? (
              <button type="button" className="button" onClick={onTransfer} disabled={busy}>
                Transfer to doctor ↗
              </button>
            ) : null}
            <button type="submit" className="button primary" id="doc-submit-review" disabled={saveDisabled}>
              {busy ? 'Saving…' : action === 'refer' ? 'Save & Refer ↗' : 'Save Review ✓'}
            </button>
            {saveDisabled && saveDisabledReason ? (
              <p className="field-hint care-plan-save-reason" role="status">{saveDisabledReason}</p>
            ) : null}
          </div>
        </form>
      </div>
      {preview && (
        <ClinicalDraftDialog
          draft={preview}
          aiStatus={aiStatus}
          onViewAI={aiPreview ? () => {
            setPreview(aiPreview);
            setAiPreview(null);
            setAiStatus('');
          } : undefined}
          onApply={applyDraft}
          onClose={closePreview}
        />
      )}
    </div>
  );
}
