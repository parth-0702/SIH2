/** Presentation helpers for AI/RAG care-plan drafts. Does not change stored plan data. */

export type DraftStatus = 'AI draft' | 'Needs clinician input' | 'Safety policy';

export const DRAFT_FIELD_GROUPS: Array<{ id: string; label: string; keys: string[] }> = [
  { id: 'clinical', label: 'Clinical', keys: ['clinical_findings'] },
  { id: 'activity', label: 'Activity', keys: ['activity_clearance', 'activity_restrictions', 'approved_activities'] },
  { id: 'nutrition', label: 'Nutrition & glucose', keys: ['nutrition_guidance', 'glucose_instructions'] },
  { id: 'medication', label: 'Medication', keys: ['medication_schedule', 'prescription'] },
  { id: 'followup', label: 'Follow-up & safety', keys: ['follow_up_interval', 'referral_instructions', 'precautions'] },
];

const KNOWN_KEYS = new Set(DRAFT_FIELD_GROUPS.flatMap(group => group.keys));

const PLACEHOLDER_STRINGS = new Set([
  '',
  'none',
  'none assigned',
  'not specified',
  'not assessed',
  'not yet confirmed',
  'n/a',
  'na',
  '—',
  '-',
]);

export function humanFieldLabel(key: string): string {
  return key.replaceAll('_', ' ').replace(/\b\w/g, char => char.toUpperCase());
}

export function formatPlanValue(value: unknown): string {
  if (Array.isArray(value)) return value.length ? value.map(String).join(', ') : 'None assigned';
  if (value == null) return 'Not specified';
  if (typeof value === 'string') return value.length ? value : 'Not specified';
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

export function isPlaceholderValue(value: unknown): boolean {
  if (value == null) return true;
  if (Array.isArray(value)) return value.length === 0;
  if (typeof value === 'string') return PLACEHOLDER_STRINGS.has(value.trim().toLowerCase());
  return false;
}

export function isSafetyPolicyText(text: string, policyText?: string): boolean {
  const trimmed = text.trim();
  if (!trimmed) return false;
  if (policyText && trimmed.includes(policyText.trim()) && policyText.trim().length > 20) return true;
  return /Netra-Screen/i.test(trimmed) && /safety policy/i.test(trimmed);
}

export function draftFieldStatus(
  value: unknown,
  options?: { policyText?: string },
): DraftStatus {
  const text = formatPlanValue(value);
  if (isSafetyPolicyText(text, options?.policyText)) return 'Safety policy';
  if (isPlaceholderValue(value) || isPlaceholderValue(text)) return 'Needs clinician input';
  return 'AI draft';
}

export function parseClinicalFindings(
  text: string,
  missingFromOption: string[] = [],
): { findings: string; missing: string[]; usedFallback: boolean } {
  const raw = text.trim();
  const structuredMissing = missingFromOption
    .map(item => item.replaceAll('_', ' ').trim())
    .filter(Boolean);

  if (!raw) {
    return { findings: '', missing: structuredMissing, usedFallback: false };
  }

  const missingMatch = raw.match(/Missing or unverified:\s*(.+?)\.?\s*$/i);
  if (missingMatch) {
    const findings = raw.slice(0, missingMatch.index).trim();
    const fromText = missingMatch[1]
      .split(',')
      .map(part => part.trim())
      .filter(Boolean);
    return {
      findings: findings || raw,
      missing: structuredMissing.length ? structuredMissing : fromText,
      usedFallback: false,
    };
  }

  if (/Clinical context requires clinician verification\.?\s*$/i.test(raw)) {
    return {
      findings: raw.replace(/\s*Clinical context requires clinician verification\.?\s*$/i, '').trim() || raw,
      missing: structuredMissing,
      usedFallback: false,
    };
  }

  // Unexpected shape: keep the full string visible; still surface structured missing chips when present.
  if (structuredMissing.length) {
    return { findings: raw, missing: structuredMissing, usedFallback: false };
  }
  return { findings: raw, missing: [], usedFallback: true };
}

export type DraftRow = {
  key: string;
  label: string;
  groupId: string;
  groupLabel: string;
  value: unknown;
  display: string;
  status: DraftStatus;
  citationIds: string[];
};

export function buildDraftRows(
  plan: Record<string, unknown>,
  fieldCitations: Record<string, string[]> = {},
  policyText?: string,
): DraftRow[] {
  const rows: DraftRow[] = [];
  for (const group of DRAFT_FIELD_GROUPS) {
    for (const key of group.keys) {
      if (!(key in plan)) continue;
      const value = plan[key];
      rows.push({
        key,
        label: humanFieldLabel(key),
        groupId: group.id,
        groupLabel: group.label,
        value,
        display: formatPlanValue(value),
        status: draftFieldStatus(value, { policyText }),
        citationIds: fieldCitations[key] ?? [],
      });
    }
  }
  const extraKeys = Object.keys(plan).filter(key => !KNOWN_KEYS.has(key) && key !== 'config');
  for (const key of extraKeys) {
    const value = plan[key];
    rows.push({
      key,
      label: humanFieldLabel(key),
      groupId: 'other',
      groupLabel: 'Other',
      value,
      display: formatPlanValue(value),
      status: draftFieldStatus(value, { policyText }),
      citationIds: fieldCitations[key] ?? [],
    });
  }
  return rows;
}

export function needsInputCount(rows: DraftRow[]): number {
  return rows.filter(row => row.status === 'Needs clinician input').length;
}

/** Split recommendation text for display without rewriting wording. */
export function splitDisplayParagraphs(text: string): string[] {
  return text
    .split(/\n+/)
    .map(part => part.trim())
    .filter(Boolean);
}
