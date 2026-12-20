import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { I18nContext, type I18nValue } from "./context";
import { detectLanguage, findLanguage, LANGUAGES, type LanguageCode } from "./languages";

const STORAGE_KEY = "karigar-saathi.language";

function readStoredLanguage(): LanguageCode | null {
  try {
    return findLanguage(window.localStorage.getItem(STORAGE_KEY))?.code ?? null;
  } catch {
    return null;
  }
}

function storeLanguage(code: LanguageCode): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, code);
  } catch {
    return;
  }
}

function initialLanguage(): LanguageCode {
  const fromUrl = findLanguage(new URLSearchParams(window.location.search).get("lang"))?.code;
  return fromUrl ?? readStoredLanguage() ?? detectLanguage(navigator.languages ?? [navigator.language]);
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [code, setCode] = useState<LanguageCode>(initialLanguage);
  const language = findLanguage(code) ?? LANGUAGES[0];

  useEffect(() => {
    document.documentElement.lang = language.code;
    document.documentElement.dir = language.dir;
    document.title = `${language.messages.common.appName} · GST`;
  }, [language]);

  const setLanguage = useCallback((next: LanguageCode) => {
    setCode(next);
    storeLanguage(next);
  }, []);

  const value = useMemo<I18nValue>(
    () => ({ language, t: language.messages, setLanguage }),
    [language, setLanguage],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}
