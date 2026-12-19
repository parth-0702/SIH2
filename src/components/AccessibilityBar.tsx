import { useEffect, useState } from 'react';
import { useI18n } from '../i18n/I18nContext';
import { LANG_META, type Lang } from '../i18n/translations';

const LANG_ORDER: Lang[] = ['en', 'te', 'hi'];

export function LanguageSwitcher({ compact = false }: { compact?: boolean }) {
  const { lang, setLang, t } = useI18n();
  return (
    <div className={`r5-lang-switch${compact ? ' is-compact' : ''}`} role="group" aria-label={t.languageLabel}>
      {LANG_ORDER.map(code => {
        const active = lang === code;
        return (
          <button
            key={code}
            type="button"
            className={`r5-lang-btn${active ? ' active' : ''}`}
            aria-pressed={active}
            lang={code}
            onClick={() => setLang(code)}
          >
            {LANG_META[code].nativeName}
          </button>
        );
      })}
    </div>
  );
}

export function AccessibilityBar({ onReplayGuide }: { onReplayGuide?: () => void }) {
  const { t } = useI18n();
  const [online, setOnline] = useState<boolean>(() => (typeof navigator === 'undefined' ? true : navigator.onLine));

  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener('online', on);
    window.addEventListener('offline', off);
    return () => {
      window.removeEventListener('online', on);
      window.removeEventListener('offline', off);
    };
  }, []);

  return (
    <div className="r5-a11y-bar" role="region" aria-label={t.languageLabel}>
      <div className="r5-a11y-left">
        <LanguageSwitcher />
      </div>
      <div className="r5-a11y-right">
        {onReplayGuide && <button type="button" className="r5-tool-btn" onClick={onReplayGuide}>
          {t.a11yOnboardingHeading}
        </button>}
        <span className={`r5-net-pill ${online ? 'is-online' : 'is-offline'}`} role="status">
          <span className="r5-net-dot" aria-hidden="true" />
          {online ? t.onlineStatus : t.offlineStatus}
        </span>
      </div>
    </div>
  );
}
