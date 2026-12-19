/** Only fields accepted by the existing doctor-authored plan API enter the form. */
export const DRAFT_SECTIONS = [
  ['clinical_findings', 'Clinical findings'],
  ['nutrition_guidance', 'Nutrition guidance'],
  ['glucose_instructions', 'Glucose monitoring instructions'],
  ['precautions', 'Precautions'],
  ['activity_restrictions', 'Activity restrictions'],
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
