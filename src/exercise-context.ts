import type { ExerciseAssessment } from './api';

export const EXERCISE_FACTORS = [
  {key: 'baseline_activity', label: 'Baseline activity', options: [['sedentary', 'Sedentary'], ['light', 'Light activity'], ['active', 'Regularly active']]},
  {key: 'mobility', label: 'Mobility', options: [['independent', 'Assessed: independent'], ['reduced', 'Reduced mobility']]},
  {key: 'fall_risk', label: 'Fall risk', options: [['assessed_low', 'Assessed: low risk'], ['high', 'High fall risk']]},
  {key: 'foot_status', label: 'Foot health', options: [['assessed_no_ulcer', 'Assessed: no ulcer or neuropathy'], ['neuropathy', 'Peripheral neuropathy'], ['active_ulcer', 'Active foot ulcer']]},
  {key: 'cardiovascular_status', label: 'Cardiovascular status', options: [['assessed_stable', 'Assessed: stable'], ['unstable', 'Unstable / needs assessment']]},
  {key: 'renal_status', label: 'Kidney status', options: [['assessed_stable', 'Assessed: stable for proposed activity'], ['specialist_review_needed', 'Specialist review needed']]},
  {key: 'blood_pressure_status', label: 'Blood pressure assessment', options: [['assessed_controlled', 'Assessed: controlled'], ['uncontrolled', 'Uncontrolled']]},
  {key: 'hypoglycemia_risk', label: 'Hypoglycemia risk', options: [['assessed_low', 'Assessed: low risk'], ['medication_related', 'Insulin / hypoglycemia-causing medicine'], ['recent_severe', 'Recent severe hypoglycemia']]},
  {key: 'retinal_status', label: 'Retinal activity assessment', options: [['assessed_stable', 'Assessed: stable for proposed low-impact activity'], ['active_symptoms', 'Active visual symptoms'], ['recent_procedure', 'Recent retinal procedure']]},
] as const;

export function initialExerciseAssessment(saved?: ExerciseAssessment): ExerciseAssessment {
  return Object.fromEntries(EXERCISE_FACTORS.map(factor => [factor.key, saved?.[factor.key] ?? 'unknown']));
}

export function toggleExercise(current: string, activity: string, selected: boolean): string {
  const values = current.split(',').map(value => value.trim()).filter(Boolean);
  return (selected ? [...new Set([...values, activity])] : values.filter(value => value.toLowerCase() !== activity.toLowerCase())).join(', ');
}

export function hasUnavailableExerciseSelection(
  selected: string,
  options: Array<{name: string; selectable: boolean}>,
): boolean {
  const eligible = new Set(options.filter(option => option.selectable).map(option => option.name.toLowerCase()));
  return selected.split(',').map(value => value.trim().toLowerCase()).filter(Boolean)
    .some(name => !eligible.has(name));
}

export function clearanceForSelectedActivities(clearance: string, selected: string): string {
  return selected.trim() || !['limited', 'approved'].includes(clearance) ? clearance : 'none';
}
