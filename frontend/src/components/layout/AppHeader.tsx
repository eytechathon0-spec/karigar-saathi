import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useI18n } from "../../i18n/useI18n";
import { LanguageSwitcher } from "./LanguageSwitcher";

export function AppHeader({ actions }: { actions?: ReactNode }) {
  const { t } = useI18n();
  return (
    <header className="bg-navy-800 text-cream-50 print:bg-white print:text-navy-900">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        <Link to="/" className="flex items-center gap-3 rounded-lg">
          <img src="/favicon.svg" alt="" className="h-10 w-10" />
          <div>
            <p className="text-xl font-bold leading-tight">{t.common.appName}</p>
            <p className="text-xs text-brass-100 print:text-navy-700">{t.common.tagline}</p>
          </div>
        </Link>
        <div className="flex items-center gap-3 print:hidden">
          {actions}
          <LanguageSwitcher />
        </div>
      </div>
    </header>
  );
}
