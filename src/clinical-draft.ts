import type { PatientCareContext } from './api';

// Case responses may include metadata that the write endpoints reject.
export function careContextPayload(context: PatientCareContext): PatientCareContext {
  const payload: PatientCareContext = {};
  for (const key of ['dietary_pattern', 'food_allergies', 'food_preferences', 'avoided_foods',
    'current_medications', 'clinician_confirmed_diagnosis', 'recent_vitals'] as const) {
    const value = context[key];
    if (value == null || (key === 'avoided_foods' && Array.isArray(value) && !value.length)) continue;
    Object.assign(payload, {[key]: value});
  }
  return payload;
}

export function careRequestError(err: unknown, fallback: string) {
  const message = err instanceof Error ? err.message : fallback;
  return message.includes('Invalid patient care context')
    ? 'The server rejected the patient details. Restart the backend with the latest code, then try again. Keep the food restrictions in place.'
    : message;
}

/** Only fields accepted by the existing doctor-authored plan API enter the form. */
export const DRAFT_SECTIONS = [
  ['nutrition_guidance', 'What to eat and drink'],
  ['activity_restrictions', 'Exercises to avoid'],
  ['glucose_instructions', 'Checking your blood sugar'],
  ['precautions', 'Before you start'],
  ['clinical_findings', 'Your eye screening result'],
] as const;

export function applyClinicalDraft<T extends Record<string, string>>(current: T, plan: Record<string, unknown>) {
  const fields = clinicalDraftFields(plan);
  // Applying a new suggestion resets clearance but keeps clinician-entered orders.
  for (const key of ['follow_up_date', 'follow_up_interval', 'prescription', 'medication_schedule', 'referral_instructions']) {
    if (current[key]?.trim()) fields[key] = current[key];
  }
  return {...current, ...fields};
}

const TEXT_FIELDS = ['clinical_findings', 'follow_up_date', 'follow_up_interval',
  'referral_instructions', 'activity_clearance', 'activity_restrictions',
  'glucose_instructions', 'nutrition_guidance', 'precautions', 'prescription',
  'medication_schedule'] as const;

export function clinicalDraftFields(plan: Record<string, unknown>): Record<string, string> {
  const fields: Record<string, string> = {};
  for (const key of TEXT_FIELDS) fields[key] = typeof plan[key] === 'string' ? plan[key] : '';
  fields.approved_activities = Array.isArray(plan.approved_activities)
    ? plan.approved_activities.filter((value): value is string => typeof value === 'string').join(', ') : '';
  fields.step_goal = typeof plan.step_goal === 'number' ? String(plan.step_goal) : '';
  return fields;
}
