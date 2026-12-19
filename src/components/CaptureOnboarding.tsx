import { useEffect, useRef, useState } from 'react';
import { useI18n } from '../i18n/I18nContext';
import { LanguageSwitcher } from './AccessibilityBar';

export const captureGuideSeenKey = 'netra_capture_guide_seen';

export function CaptureOnboarding({ onClose, onStart }: { onClose: () => void; onStart: () => void }) {
  const { t } = useI18n();
  const [step, setStep] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const current = t.onboardingSteps[step];
  const last = step === t.onboardingSteps.length - 1;

  useEffect(() => {
    const modal = dialog.current;
    modal?.showModal();
    return () => modal?.close();
  }, []);

  return (
    <dialog ref={dialog} className="capture-dialog r5-onboarding-card" aria-label={t.onboardingAria}
      onCancel={event => { event.preventDefault(); onClose(); }}>
      <LanguageSwitcher />
      <div aria-live="polite">
        <p className="r5-step-pill">{t.onboardingStepCounter(step + 1, t.onboardingSteps.length)}</p>
        <h2>{current.title}</h2>
        <p>{current.body}</p>
        <p className="r5-onboarding-tip">{current.tip}</p>
      </div>
      <div className="r5-onboarding-actions">
        <button type="button" className="button" onClick={onClose}>{t.onboardingSkip}</button>
        {step > 0 && <button type="button" className="button" onClick={() => setStep(step - 1)}>{t.onboardingBack}</button>}
        <button type="button" className="button primary" onClick={last ? onStart : () => setStep(step + 1)}>
          {last ? t.onboardingFinish : t.onboardingNext}
        </button>
      </div>
    </dialog>
  );
}
