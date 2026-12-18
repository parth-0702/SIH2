import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { LANG_META, TRANSLATIONS, type Lang, type Translations } from './translations';

const LANG_STORAGE_KEY = 'netra_lang';

function readInitialLang(): Lang {
  try {
    const saved = localStorage.getItem(LANG_STORAGE_KEY);
    if (saved === 'en' || saved === 'te' || saved === 'hi') return saved;
  } catch {
    // ignore storage errors
  }
  return 'en';
}

interface I18nContextValue {
  lang: Lang;
  bcp47: string;
  dateLocale: string;
  t: Translations;
  setLang: (next: Lang) => void;
  gradeLabel: (grade?: number | null) => string;
  statusLabel: (status: string) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(readInitialLang);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try {
      localStorage.setItem(LANG_STORAGE_KEY, next);
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    const t = TRANSLATIONS[lang];
    document.title = t.appTitle;
  }, [lang]);

  const value = useMemo<I18nContextValue>(() => {
    const t = TRANSLATIONS[lang];
    const meta = LANG_META[lang];
    return {
      lang,
      bcp47: meta.bcp47,
      dateLocale: meta.dateLocale,
      t,
      setLang,
      gradeLabel: (grade?: number | null) => {
        if (grade == null) return '—';
        return t.grades[grade] ?? String(grade);
      },
      statusLabel: (status: string) => {
        if (status === 'Pending') return t.statusPending;
        if (status === 'Reviewed') return t.statusReviewed;
        if (status === 'Referred') return t.statusReferred;
        return status;
      },
    };
  }, [lang, setLang]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

const DEFAULT_I18N: I18nContextValue = {
  lang: 'en',
  bcp47: LANG_META.en.bcp47,
  dateLocale: LANG_META.en.dateLocale,
  t: TRANSLATIONS.en,
  setLang: () => {},
  gradeLabel: (grade?: number | null) => (grade == null ? '—' : TRANSLATIONS.en.grades[grade] ?? String(grade)),
  statusLabel: (status: string) => {
    if (status === 'Pending') return TRANSLATIONS.en.statusPending;
    if (status === 'Reviewed') return TRANSLATIONS.en.statusReviewed;
    if (status === 'Referred') return TRANSLATIONS.en.statusReferred;
    return status;
  },
};

export function useI18n(): I18nContextValue {
  return useContext(I18nContext) ?? DEFAULT_I18N;
}
