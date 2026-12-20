import { bn } from "./locales/bn";
import { en, type Messages } from "./locales/en";
import { gu } from "./locales/gu";
import { hi } from "./locales/hi";
import { hinglish } from "./locales/hinglish";
import { mr } from "./locales/mr";
import { ta } from "./locales/ta";
import { te } from "./locales/te";
import { ur } from "./locales/ur";

export type LanguageCode = "en" | "hi" | "hi-Latn" | "ur" | "bn" | "mr" | "gu" | "ta" | "te";

export interface Language {
  code: LanguageCode;
  nativeName: string;
  englishName: string;
  dir: "ltr" | "rtl";
  speech: string;
  messages: Messages;
}

export const LANGUAGES: readonly Language[] = [
  { code: "en", nativeName: "English", englishName: "English", dir: "ltr", speech: "en-IN", messages: en },
  { code: "hi", nativeName: "हिन्दी", englishName: "Hindi", dir: "ltr", speech: "hi-IN", messages: hi },
  { code: "hi-Latn", nativeName: "Hinglish", englishName: "Hinglish", dir: "ltr", speech: "en-IN", messages: hinglish },
  { code: "ur", nativeName: "اردو", englishName: "Urdu", dir: "rtl", speech: "ur-IN", messages: ur },
  { code: "bn", nativeName: "বাংলা", englishName: "Bengali", dir: "ltr", speech: "bn-IN", messages: bn },
  { code: "mr", nativeName: "मराठी", englishName: "Marathi", dir: "ltr", speech: "mr-IN", messages: mr },
  { code: "gu", nativeName: "ગુજરાતી", englishName: "Gujarati", dir: "ltr", speech: "gu-IN", messages: gu },
  { code: "ta", nativeName: "தமிழ்", englishName: "Tamil", dir: "ltr", speech: "ta-IN", messages: ta },
  { code: "te", nativeName: "తెలుగు", englishName: "Telugu", dir: "ltr", speech: "te-IN", messages: te },
];

export const DEFAULT_LANGUAGE: LanguageCode = "hi";

export function findLanguage(code: string | null | undefined): Language | undefined {
  return LANGUAGES.find((language) => language.code === code);
}

export function detectLanguage(preferred: readonly string[]): LanguageCode {
  for (const tag of preferred) {
    const exact = findLanguage(tag);
    if (exact) return exact.code;
    const base = findLanguage(tag.split("-")[0]);
    if (base) return base.code;
  }
  return DEFAULT_LANGUAGE;
}

export function format(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) =>
    Object.prototype.hasOwnProperty.call(values, key) ? String(values[key]) : match,
  );
}
