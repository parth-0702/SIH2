import { useEffect, useState } from 'react';
import { api, type ExerciseAssessment, type ExerciseRecommendations as RecommendationData } from '../api';
import { EXERCISE_FACTORS } from '../exercise-context';

export function ExerciseRecommendations({caseId, grade, assessment, selected, disabled, onAssessment, onSelect}: {
  caseId: string; grade: number | ''; assessment: ExerciseAssessment; selected: string; disabled: boolean;
  onAssessment: (value: ExerciseAssessment) => void; onSelect: (name: string, selected: boolean) => void;
}) {
  const [data, setData] = useState<RecommendationData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true); setError('');
    api.doc.exerciseOptions(caseId, {...(grade === '' ? {} : {doctor_grade: grade}), exercise_context: assessment})
      .then(result => {if (active) setData(result);})
      .catch(err => {if (active) setError(err instanceof Error ? err.message : 'Exercise list unavailable.');})
      .finally(() => {if (active) setLoading(false);});
    return () => {active = false;};
  }, [caseId, grade, assessment, retry]);
  const chosen = new Set(selected.split(',').map(value => value.trim().toLowerCase()));
  return <section className="exercise-recommendations" aria-label="Patient-specific exercise candidates">
    <div className="exercise-heading"><div><strong>Exercise candidates for this patient</strong>
      <p>Age: {data?.age ?? 'not recorded'} · Safety grade: {data?.effective_grade ?? 'not recorded'}</p></div>
      <span className="exercise-review-badge">Doctor assessment required</span></div>
    <p>Age, grade and the assessments below shape this list. Selected activities populate the form; activity clearance and final approval remain separate.</p>
    <details className="exercise-factors" open={Boolean(data?.missing_information.length)}>
      <summary>Clinical factors · {data?.missing_information.length ?? 0} not yet assessed</summary>
      <p>Changing a factor clears exercise selections and clearance for reassessment.</p>
      <div className="exercise-factor-grid">{EXERCISE_FACTORS.map(factor => <label className="dash-label" key={factor.key}>
        <span>{factor.label}</span>
        <select aria-label={factor.label} disabled={disabled} value={assessment[factor.key] ?? 'unknown'}
          onChange={event => onAssessment({...assessment, [factor.key]: event.target.value})}>
          <option value="unknown">Not yet assessed</option>
          {factor.options.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
        </select>
      </label>)}</div>
    </details>
    {loading && <p role="status">Updating exercise candidates…</p>}
    {error && <div role="alert"><p>{error}</p><button type="button" className="button" onClick={() => setRetry(value => value + 1)}>Retry exercise list</button></div>}
    {!loading && !error && data && <>
      {data.hold_reasons.map(reason => <p className="exercise-hold" key={reason}>{reason}</p>)}
      {data.warnings.map(warning => <p className="exercise-warning" key={warning}>{warning}</p>)}
      {data.missing_information.length > 0 && <p className="exercise-warning">Complete the recorded assessments to enable selection. Missing information is not treated as normal.</p>}
      <div className="exercise-candidate-grid">{data.options.map(option => <article key={option.id} className={`exercise-candidate ${option.status}`}>
        <label className="care-plan-approval">
          <input type="checkbox" aria-label={`Select ${option.title}`} checked={chosen.has(option.name.toLowerCase())}
            disabled={disabled || !option.selectable} onChange={event => onSelect(option.name, event.target.checked)} />
          <span><strong>{option.title}</strong><small>{option.category} · {option.status === 'candidate' ? 'Available for doctor selection' : option.status === 'withheld' ? 'Withheld for reassessment' : 'Assessment needed'}</small></span>
        </label>
        {option.reasons.map(reason => <p key={reason}>{reason}</p>)}
        {option.barriers.map(reason => <p className="exercise-hold" key={reason}>{reason}</p>)}
      </article>)}</div>
      <small className="exercise-source-links">Guideline background: {data.sources.map(source => <a key={source.id} href={source.url} target="_blank" rel="noreferrer">{source.title}</a>)}
        Candidate matching is a conservative Netra-Screen rule set; no duration, repetitions or step goal is assigned.</small>
    </>}
  </section>;
}
