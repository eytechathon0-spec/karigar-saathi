import { useId } from "react";
import { LANGUAGES, type LanguageCode } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";

export function LanguageSwitcher() {
  const { language, setLanguage, t } = useI18n();
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="text-sm text-brass-100">
        <svg viewBox="0 0 24 24" aria-hidden="true" className="me-1 inline h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="12" cy="12" r="9" />
          <path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" />
        </svg>
        <span className="sr-only sm:not-sr-only">{t.common.language}</span>
      </label>
      <select
        id={id}
        value={language.code}
        onChange={(event) => setLanguage(event.target.value as LanguageCode)}
        className="min-h-10 rounded-xl border border-brass-500/60 bg-navy-900 px-2 text-sm font-semibold text-cream-50 focus:border-brass-500"
      >
        {LANGUAGES.map((option) => (
          <option key={option.code} value={option.code} lang={option.code} dir={option.dir}>
            {option.nativeName}
            {option.nativeName !== option.englishName ? ` · ${option.englishName}` : ""}
          </option>
        ))}
      </select>
    </div>
  );
}
