import { createContext } from "react";
import type { Language, LanguageCode } from "./languages";
import type { Messages } from "./locales/en";

export interface I18nValue {
  language: Language;
  t: Messages;
  setLanguage: (code: LanguageCode) => void;
}

export const I18nContext = createContext<I18nValue | null>(null);
