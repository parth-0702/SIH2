/** Types and helpers for policy-driven exercise suggestions (doctor review). */

export type ExerciseSuggestionStatus =
  | 'Suggested'
  | 'Use caution'
  | 'Not recommended'
  | 'Needs clinician decision';

export type ExerciseDoctorAction = 'approve' | 'exclude' | 'override' | '';

export interface CitationExcerpt {
  id: string;
  excerpt: string;
}

export interface ExerciseSuggestion {
  exercise_id: string;
  name: string;
  title: string;
  category: string;
  intensity: string;
  app_trackable: boolean;
  status: ExerciseSuggestionStatus;
  reasons: string[];
  gating_flags: string[];
  citations: string[];
  citation_excerpts?: CitationExcerpt[];
  evidence_label: string;
  evidence_backed: boolean;
  evidence_specific?: boolean;
  rationale: string;
  policy_version: string;
}

export interface ExerciseSuggestionsBlock {
  suggestions: ExerciseSuggestion[];
  restricted_activities?: ExerciseSuggestion[];
  shared_gating_flags?: string[];
  policy_version: string;
  reviewed_by: string | null;
  header: string;
  unsigned: boolean;
  generated_at: string;
  draft_only: boolean;
  max_primary?: number;
}

export interface ExerciseRowDecision {
  action: ExerciseDoctorAction;
  reason: string;
  confirmed: boolean;
  frequencyNotes: string;
  overridden: boolean;
}

export const OVERRIDE_AUDIT_ONLY_NOTICE =
  'Recorded in the audit log only. This activity will NOT be sent to the patient.';

export const OVERRIDE_BADGE_LABEL = 'Overridden - not sent to patient';

export function emptyDecision(): ExerciseRowDecision {
  return { action: '', reason: '', confirmed: false, frequencyNotes: '', overridden: false };
}

export function suggestionBadgeClass(status: ExerciseSuggestionStatus): string {
  if (status === 'Not recommended') return 'badge badge-urgent';
  if (status === 'Needs clinician decision') return 'badge badge-pending';
  if (status === 'Use caution') return 'badge badge-busy';
  return 'badge badge-reviewed';
}

export function canApproveDirectly(status: ExerciseSuggestionStatus): boolean {
  return status === 'Suggested' || status === 'Use caution';
}

export function requiresOverride(status: ExerciseSuggestionStatus): boolean {
  return status === 'Not recommended' || status === 'Needs clinician decision';
}

/** Client-side gate mirroring server rules (server always re-validates). */
export function validateOverride(decision: ExerciseRowDecision, status: ExerciseSuggestionStatus): string {
  if (decision.action !== 'override') return '';
  if (!requiresOverride(status)) return 'Override is only valid for Not recommended or Needs clinician decision items';
  if (decision.reason.trim().length < 12) return 'Override requires a typed reason (at least 12 characters)';
  if (!decision.confirmed) return 'Override requires explicit confirmation';
  return '';
}

export function buildExerciseApprovalsPayload(
  suggestions: ExerciseSuggestion[],
  decisions: Record<string, ExerciseRowDecision>,
  restricted: ExerciseSuggestion[] = [],
): Array<{
  exercise_id: string;
  action: 'approve' | 'exclude' | 'override';
  reason?: string;
  confirmed?: boolean;
}> {
  const out: Array<{
    exercise_id: string;
    action: 'approve' | 'exclude' | 'override';
    reason?: string;
    confirmed?: boolean;
  }> = [];
  const all = [...suggestions, ...restricted];
  const seen = new Set<string>();
  for (const item of all) {
    if (seen.has(item.exercise_id)) continue;
    seen.add(item.exercise_id);
    const decision = decisions[item.exercise_id] ?? emptyDecision();
    if (!decision.action) continue;
    if (decision.action === 'approve' && item.status === 'Not recommended') continue;
    if (decision.action === 'override') {
      out.push({
        exercise_id: item.exercise_id,
        action: 'override',
        reason: decision.reason.trim(),
        confirmed: decision.confirmed,
      });
      continue;
    }
    out.push({ exercise_id: item.exercise_id, action: decision.action });
  }
  return out;
}

export function approvedNamesFromDecisions(
  suggestions: ExerciseSuggestion[],
  decisions: Record<string, ExerciseRowDecision>,
  restricted: ExerciseSuggestion[] = [],
): string[] {
  const names: string[] = [];
  const seen = new Set<string>();
  for (const item of [...suggestions, ...restricted]) {
    if (seen.has(item.exercise_id)) continue;
    seen.add(item.exercise_id);
    const decision = decisions[item.exercise_id] ?? emptyDecision();
    if (item.status === 'Not recommended') continue;
    if (decision.action === 'approve' || decision.action === 'override') {
      names.push(item.name);
    }
  }
  return names;
}

/** Deduplicate by exercise_id and cap primary list (mirrors backend partition). */
export function uniquePrimarySuggestions(
  suggestions: ExerciseSuggestion[],
  max = 3,
): ExerciseSuggestion[] {
  const seen = new Set<string>();
  const out: ExerciseSuggestion[] = [];
  for (const item of suggestions) {
    if (item.status === 'Not recommended') continue;
    if (seen.has(item.exercise_id)) continue;
    seen.add(item.exercise_id);
    out.push(item);
    if (out.length >= max) break;
  }
  return out;
}
