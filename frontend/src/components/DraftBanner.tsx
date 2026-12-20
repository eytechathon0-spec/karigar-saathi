import { useI18n } from "../i18n/useI18n";
import { en } from "../i18n/locales/en";

export function DraftBanner() {
  const { t, language } = useI18n();
  return (
    <div
      role="note"
      className="bg-brass-100 px-4 py-1.5 text-center text-[0.8rem] font-semibold text-brass-900"
    >
      <span className="me-2 inline-block h-1.5 w-1.5 translate-y-[-1px] rounded-full bg-brass-700 align-middle" aria-hidden="true" />
      {t.common.draftBanner}
      {language.code !== "en" ? (
        <span lang="en" dir="ltr" className="ms-2 font-medium text-brass-900/70">
          {en.common.draftBanner}
        </span>
      ) : null}
    </div>
  );
}
