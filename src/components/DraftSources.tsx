import type { AiDraftOption, SavedCarePlan } from '../api';

type SourceRecord = Pick<AiDraftOption, 'sources' | 'field_citations'> | NonNullable<SavedCarePlan['suggestion']>;

export function draftOrigin(mode?: string, model?: string | null) {
  if (mode === 'guideline_only') return 'Netra-Screen guideline template';
  if (mode === 'gemini_patient_specific') return model ? `Gemini AI draft (${model})` : 'Gemini AI draft';
  return 'Saved draft';
}

export function DraftSources({field, record, mode, edited = false}: {
  field: string; record: SourceRecord; mode?: string; edited?: boolean;
}) {
  if (!mode) return null;
  const ids = record.field_citations?.[field] ?? [];
  const sources = (record.sources ?? []).filter(source => ids.includes(source.id));
  const origins: Record<string, string> = {
    clinical_findings: 'retinal model result and doctor grade, when recorded',
    activity_restrictions: 'Netra-Screen activity safety policy for this case’s safety grade',
    glucose_instructions: 'the case record, including any missing glucose results and medication details',
    precautions: 'the status of the safety checks in this case',
    nutrition_guidance: 'the guidelines below and any recorded food preferences or allergies',
  };
  if (!origins[field]) return null;
  return <div className="draft-sources">
    <strong>{edited ? 'Doctor edited this section. Original draft based on' : 'Based on'}</strong>{' '}
    {origins[field]}
    {mode === 'gemini_patient_specific' && field !== 'clinical_findings' && ' · Gemini-assisted wording'}
    {sources.map(source => <div key={source.id}>
      {/^https:\/\//i.test(source.url)
        ? <a href={source.url} target="_blank" rel="noreferrer">{source.title} ↗</a>
        : <strong>{source.title}</strong>}
      {source.section && ` · ${source.section}`}
    </div>)}
  </div>;
}
