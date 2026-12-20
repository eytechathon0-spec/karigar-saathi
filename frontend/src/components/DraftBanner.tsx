import { useI18n } from "../i18n/useI18n";
import { en } from "../i18n/locales/en";

export function DraftBanner() {
  const { t, language } = useI18n();
  return (
    <div
      role="note"
      className="border-b border-brass-500/40 bg-brass-100 px-4 py-2 text-center text-sm font-semibold text-brass-700"
    >
      {t.common.draftBanner}
      {language.code !== "en" ? (
        <span lang="en" dir="ltr" className="block text-xs font-medium opacity-80">
          {en.common.draftBanner}
        </span>
      ) : null}
    </div>
  );
}
