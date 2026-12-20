import type { ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { useAuth } from "../../auth/useAuth";
import { useI18n } from "../../i18n/useI18n";
import { BellIcon, UserIcon } from "../icons";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { ThemeToggle } from "./ThemeToggle";

const navClass = ({ isActive }: { isActive: boolean }) =>
  `relative px-3 py-2 text-[0.95rem] font-medium transition-colors after:absolute after:inset-x-3 after:-bottom-px after:h-0.5 after:rounded-full ${
    isActive ? "text-white after:bg-brass-300" : "text-ink-100/80 hover:text-white after:bg-transparent"
  }`;

export function AppHeader({ actions }: { actions?: ReactNode }) {
  const { t } = useI18n();
  const { status, user, unread } = useAuth();
  return (
    <header className="keep-dark border-b border-brass-500/30 bg-ink-900 text-paper-50 print:border-0 print:bg-surface print:text-ink-900">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <Link to="/" className="flex items-center gap-3 rounded-lg">
          <img src="/favicon.svg" alt="" className="h-9 w-9" />
          <div>
            <p className="text-[1.2rem] font-bold leading-none tracking-[-0.01em]">{t.common.appName}</p>
            <p className="mt-1 hidden text-xs text-ink-100/70 sm:block print:text-ink-700">{t.common.tagline}</p>
          </div>
        </Link>
        <nav className="flex flex-wrap items-center gap-1 print:hidden" aria-label={t.common.appName}>
          <NavLink to="/assess" className={navClass}>
            {t.nav.assess}
          </NavLink>
          {status === "signedIn" ? (
            <NavLink to="/account" className={navClass}>
              <span className="flex items-center gap-1.5">
                <UserIcon className="h-4 w-4" />
                <span className="max-w-28 truncate">{user?.name ?? t.nav.account}</span>
              </span>
            </NavLink>
          ) : (
            <NavLink to="/signin" className={navClass}>
              {t.nav.signIn}
            </NavLink>
          )}
          {status === "signedIn" ? (
            <Link
              to="/account#alerts"
              aria-label={`${t.nav.alerts}${unread ? ` (${unread})` : ""}`}
              className="relative rounded-lg p-2 text-ink-100/80 hover:text-white"
            >
              <BellIcon />
              {unread > 0 ? (
                <span className="absolute -end-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-danger-700 px-1 text-[11px] font-bold text-white ring-2 ring-ink-800">
                  {unread > 9 ? "9+" : unread}
                </span>
              ) : null}
            </Link>
          ) : null}
          {actions}
          <ThemeToggle />
          <LanguageSwitcher />
        </nav>
      </div>
    </header>
  );
}
