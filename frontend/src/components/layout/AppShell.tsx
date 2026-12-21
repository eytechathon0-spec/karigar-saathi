import type { ReactNode } from "react";
import { useI18n } from "../../i18n/useI18n";
import { DraftBanner } from "../DraftBanner";
import { AppHeader } from "./AppHeader";

export function AppShell({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="flex min-h-dvh flex-col">
      <DraftBanner />
      <AppHeader actions={actions} />
      <div className="anim-page flex flex-1 flex-col">{children}</div>
      <footer className="border-t border-ink-100 print:hidden">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-5 text-xs text-ink-700 sm:px-6">
          <p>{t.footer.disclaimer}</p>
          <p className="font-semibold">{t.common.appName} · EY Techathon 7.0</p>
        </div>
      </footer>
    </div>
  );
}
