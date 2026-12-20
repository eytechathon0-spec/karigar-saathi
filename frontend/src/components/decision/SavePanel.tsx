import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../auth/useAuth";
import { useI18n } from "../../i18n/useI18n";
import { saveAssessment } from "../../lib/api";
import type { SessionView } from "../../lib/types";
import { BellIcon, CheckIcon } from "../icons";

export function SavePanel({ session, disabled }: { session: SessionView; disabled: boolean }) {
  const { t } = useI18n();
  const { status } = useAuth();
  const [savedVersion, setSavedVersion] = useState<string | null>(null);
  const [state, setState] = useState<"idle" | "saving" | "failed">("idle");
  const hasAnswers = session.turns.length > 0;
  const current = `${session.id}:${session.updated_at}`;

  if (!hasAnswers) return null;

  if (status !== "signedIn") {
    return (
      <Link
        to="/signin?next=/assess&mode=register"
        className="flex items-center gap-3 rounded-xl bg-surface px-4 py-3 text-ink-900 ring-1 ring-ink-100 transition-colors hover:ring-brass-500 print:hidden"
      >
        <BellIcon className="h-5 w-5 shrink-0 text-brass-700" />
        <span className="font-semibold">{t.save.signIn}</span>
      </Link>
    );
  }

  if (savedVersion === current) {
    return (
      <p role="status" className="flex items-center gap-3 rounded-xl bg-success-50 px-4 py-3 font-semibold text-success-700 ring-1 ring-success-700/30 print:hidden">
        <CheckIcon className="h-6 w-6 shrink-0" />
        {t.save.saved}
      </p>
    );
  }

  const save = async () => {
    setState("saving");
    try {
      await saveAssessment(session.id);
      setSavedVersion(current);
      setState("idle");
    } catch {
      setState("failed");
    }
  };

  return (
    <div className="print:hidden">
      <button
        type="button"
        disabled={disabled || state === "saving"}
        onClick={() => void save()}
        className="flex w-full items-center justify-center gap-2 rounded-xl bg-ink-900 px-4 py-3 font-bold text-paper-50 transition-colors hover:bg-ink-800 disabled:opacity-60"
      >
        <BellIcon className="h-5 w-5" />
        {state === "saving" ? t.save.saving : t.save.cta}
      </button>
      {state === "failed" ? <p className="mt-1 text-sm text-danger-700">{t.save.failed}</p> : null}
    </div>
  );
}
