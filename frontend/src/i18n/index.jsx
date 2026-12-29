import React, { createContext, useContext, useState, useCallback, useEffect } from 'react';
import en from './en';
import ms from './ms';

const STORAGE_KEY = 'civicpulse_lang';
const DICTIONARIES = { en, ms };

const I18nContext = createContext(null);

function resolvePath(obj, path) {
  return path.split('.').reduce((acc, part) => (acc && acc[part] !== undefined ? acc[part] : undefined), obj);
}

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(() => {
    try {
      return localStorage.getItem(STORAGE_KEY) === 'ms' ? 'ms' : 'en';
    } catch {
      return 'en';
    }
  });

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((next) => {
    const language = next === 'ms' ? 'ms' : 'en';
    setLangState(language);
    try {
      localStorage.setItem(STORAGE_KEY, language);
    } catch {
      // Keep the selection for the current session when storage is unavailable.
    }
  }, []);

  const t = useCallback(
    (key, vars) => {
      const localized = resolvePath(DICTIONARIES[lang], key);
      const val = localized === undefined ? resolvePath(en, key) : localized;
      if (typeof val !== 'string') {
        return val !== undefined ? val : key;
      }
      if (!vars) return val;
      return Object.entries(vars).reduce(
        (str, [k, v]) => str.replaceAll(`{${k}}`, String(v ?? '')),
        val
      );
    },
    [lang]
  );

  const formatCode = useCallback((group, value) => {
    if (!value) return t('common.notAvailable');
    const key = `${group}.${value}`;
    const label = t(key);
    return label === key ? String(value).replaceAll('_', ' ') : label;
  }, [t]);
  const formatCategory = useCallback((value) => value ? formatCode('categories', value) : lang === 'ms' ? 'Perlu semakan' : 'Needs review', [formatCode, lang]);
  const formatStatus = useCallback((value) => formatCode('statuses', value), [formatCode]);
  const formatAiStatus = useCallback((value) => formatCode('ai.statuses', value), [formatCode]);
  const formatRegion = useCallback((reg) => {
    const key = String(reg || '').toLowerCase();
    if (key === 'island' || key === 'mainland') return t(`regions.${key}`);
    return t('regions.unknown');
  }, [t]);
  const formatPriority = useCallback((lvl) => {
    const key = String(lvl || '').toLowerCase();
    return ['low', 'medium', 'high', 'critical', 'unanalysed', 'outdated'].includes(key)
      ? t(`priorities.${key}`)
      : lvl || t('priorities.unanalysed');
  }, [t]);

  return (
    <I18nContext.Provider
      value={{
        lang,
        setLang,
        t,
        formatCategory,
        formatStatus,
        formatAiStatus,
        formatRegion,
        formatPriority,
      }}
    >
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error('useI18n must be used within I18nProvider');
  return ctx;
}
