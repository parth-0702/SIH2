import type { ScoreInfo } from '../api';

const reasons: Record<string, string> = {
  very_low_score: 'Very low model confidence',
  low_score: 'Low model confidence',
  low_raw_score: 'Low confidence before scaling',
  close_grades: 'Two grades scored similarly',
  diffuse_probabilities: 'Scores spread across several grades',
};

export function ScoreDetails({score}: {score?: ScoreInfo & {ai_confidence?: number}}) {
  const u = score?.uncertainty;
  if (!u) return null;
  return <div className="score-details">
    {u.flagged && <p role="note"><strong>Uncertain prediction. Review independently.</strong>
      <br />{u.reasons.map(r => reasons[r] ?? r).join('. ')}.</p>}
    <details>
      <summary>How certain is the model?</summary>
      <p>{score.model_calibrated ? 'IDRiD temperature scaling' : 'Uncalibrated model'}
        {score.ai_confidence != null && ' · ' + (100 * score.ai_confidence).toFixed(1) + '%'}
        {score.model_calibrated && score.raw_confidence != null && ' (raw ' + (100 * score.raw_confidence).toFixed(1) + '%)'}</p>
      {u.margin != null && <p>Gap between the top grades · {(100 * u.margin).toFixed(1)} percentage points</p>}
      {u.normalized_entropy != null && <p>Normalized entropy · {u.normalized_entropy.toFixed(2)} / 1</p>}
      <p>A smaller gap or higher entropy means more ambiguity. A high score can still be wrong. Clinical calibration is unverified.</p>
    </details>
  </div>;
}
