import { useEffect, useState } from "react";
import { useI18n } from "../i18n/useI18n";
import { fetchHealth } from "../lib/api";
import type { HealthResponse } from "../lib/types";

type State = { kind: "loading" } | { kind: "ready"; health: HealthResponse } | { kind: "error"; message: string };

export function BackendStatus() {
  const { t } = useI18n();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((health) => setState({ kind: "ready", health }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({ kind: "error", message: error instanceof Error ? error.message : "error" });
      });
    return () => controller.abort();
  }, []);

  if (state.kind === "loading") {
    return (
      <p className="text-ink-700" aria-live="polite">
        {t.status.checking}
      </p>
    );
  }

  if (state.kind === "error") {
    return (
      <div role="alert" className="rounded-xl border border-danger-700/30 bg-surface p-4 text-danger-700">
        <p className="font-semibold">{t.status.unreachable}</p>
        <p className="text-sm">
          {t.status.unreachableHelp} ({state.message})
        </p>
      </div>
    );
  }

  const { health } = state;
  return (
    <dl className="grid grid-cols-2 gap-3 rounded-xl border border-ink-100 bg-surface p-4 text-sm sm:grid-cols-4">
      <div>
        <dt className="text-ink-700">{t.status.service}</dt>
        <dd className={health.status === "ok" ? "font-semibold text-success-700" : "font-semibold text-warning-700"}>
          {health.status === "ok" ? t.status.online : t.status.degraded}
        </dd>
      </div>
      <div>
        <dt className="text-ink-700">{t.status.rules}</dt>
        <dd className="font-semibold">{health.rules_loaded}</dd>
      </div>
      <div>
        <dt className="text-ink-700">{t.status.ruleset}</dt>
        <dd className="truncate font-semibold tabular-nums" title={health.ruleset_version}>
          {health.ruleset_version.slice(0, 12)}
        </dd>
      </div>
      <div>
        <dt className="text-ink-700">{t.status.database}</dt>
        <dd className="font-semibold">{health.database === "ok" ? t.status.connected : t.status.unavailable}</dd>
      </div>
    </dl>
  );
}
