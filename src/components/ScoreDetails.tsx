import type { ScoreInfo } from '../api';
import { useI18n } from '../i18n/I18nContext';

export function ScoreDetails({ score, compact = false }: { score?: ScoreInfo & { ai_confidence?: number }; compact?: boolean }) {
  const { t } = useI18n();
  const u = score?.uncertainty;
  if (!u) return null;
  return <div className="score-details">
    {u.flagged && <p role="note"><strong>Uncertain prediction. Review independently.</strong>
      {!compact && <><br />{u.reasons.map(r => t.scoreReasons[r] ?? r).join('. ')}.</>}</p>}
    <details>
      <summary>How certain is the model?</summary>
      <p>{score.model_calibrated ? 'IDRiD temperature scaling' : 'Model score'}
        {score.ai_confidence != null && ' · ' + (100 * score.ai_confidence).toFixed(1) + '%'}
        {score.model_calibrated && score.raw_confidence != null && ' (raw ' + (100 * score.raw_confidence).toFixed(1) + '%)'}</p>
      {u.margin != null && <p>Gap between the top grades · {(100 * u.margin).toFixed(1)} percentage points</p>}
      {u.normalized_entropy != null && <p>Normalized entropy · {u.normalized_entropy.toFixed(2)} / 1</p>}
      <p>A smaller gap or higher entropy means more ambiguity. A high score can still be wrong.</p>
    </details>
  </div>;
}
