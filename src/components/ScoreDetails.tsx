import type { ScoreInfo } from '../api';
import { useI18n } from '../i18n/I18nContext';

export function ScoreDetails({ score }: { score?: ScoreInfo & { ai_confidence?: number } }) {
  const { t } = useI18n();
  const u = score?.uncertainty;
  if (!u) return null;
  return (
    <div className="score-details">
      {u.flagged && (
        <p role="note">
          <strong>{t.scoreUncertainHeading}</strong>
          <br />
          {u.reasons.map(r => t.scoreReasons[r] ?? r).join('. ')}.
        </p>
      )}
      <details>
        <summary>{t.scoreSummaryTitle}</summary>
        <p>
          {score.model_calibrated ? t.scoreCalibrated : t.scoreUncalibrated}
          {score.ai_confidence != null && ' · ' + (100 * score.ai_confidence).toFixed(1) + '%'}
          {score.model_calibrated && score.raw_confidence != null && ` (${t.scoreRawPrefix} ${(100 * score.raw_confidence).toFixed(1)}%)`}
        </p>
        {u.margin != null && <p>{t.scoreGap((100 * u.margin).toFixed(1))}</p>}
        {u.normalized_entropy != null && <p>{t.scoreEntropy(u.normalized_entropy.toFixed(2))}</p>}
        <p>{t.scoreDisclaimer}</p>
      </details>
    </div>
  );
}
