import type { ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { useAuth } from "../../auth/useAuth";
import { useI18n } from "../../i18n/useI18n";
import { BellIcon, UserIcon } from "../icons";
import { LanguageSwitcher } from "./LanguageSwitcher";

const navClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 text-sm font-semibold transition ${
    isActive ? "bg-white/15 text-white" : "text-brass-100 hover:bg-white/10 hover:text-white"
  }`;

export function AppHeader({ actions }: { actions?: ReactNode }) {
  const { t } = useI18n();
  const { status, user, unread } = useAuth();
  return (
    <header className="bg-linear-to-r from-navy-900 via-navy-800 to-navy-700 text-cream-50 print:bg-none print:text-navy-900">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        <Link to="/" className="flex items-center gap-3 rounded-lg">
          <img src="/favicon.svg" alt="" className="h-10 w-10 drop-shadow" />
          <div>
            <p className="text-xl font-bold leading-tight">{t.common.appName}</p>
            <p className="hidden text-xs text-brass-100 sm:block print:text-navy-700">{t.common.tagline}</p>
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
              className="relative rounded-lg p-2 text-brass-100 hover:bg-white/10 hover:text-white"
            >
              <BellIcon />
              {unread > 0 ? (
                <span className="absolute -end-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-danger-700 px-1 text-[11px] font-bold text-white ring-2 ring-navy-800">
                  {unread > 9 ? "9+" : unread}
                </span>
              ) : null}
            </Link>
          ) : null}
          {actions}
          <LanguageSwitcher />
        </nav>
      </div>
    </header>
  );
}
