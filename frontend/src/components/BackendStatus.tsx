import { useEffect, useState } from "react";
import { fetchHealth, type HealthResponse } from "../lib/api";

type State =
  | { kind: "loading" }
  | { kind: "ready"; health: HealthResponse }
  | { kind: "error"; message: string };

export function BackendStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((health) => setState({ kind: "ready", health }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message = error instanceof Error ? error.message : "Unknown error";
        setState({ kind: "error", message });
      });
    return () => controller.abort();
  }, []);

  if (state.kind === "loading") {
    return (
      <p className="text-navy-700" aria-live="polite">
        Checking the assessment service…
      </p>
    );
  }

  if (state.kind === "error") {
    return (
      <div role="alert" className="rounded-xl border border-danger-700/30 bg-white p-4 text-danger-700">
        <p className="font-semibold">Assessment service is not reachable.</p>
        <p className="text-sm">Start the backend with uvicorn and refresh this page. ({state.message})</p>
      </div>
    );
  }

  const { health } = state;
  return (
    <dl className="grid grid-cols-2 gap-3 rounded-xl border border-navy-100 bg-white p-4 text-sm sm:grid-cols-4">
      <div>
        <dt className="text-navy-700">Service</dt>
        <dd className={health.status === "ok" ? "font-semibold text-success-700" : "font-semibold text-warning-700"}>
          {health.status === "ok" ? "Online" : "Degraded"}
        </dd>
      </div>
      <div>
        <dt className="text-navy-700">Rules loaded</dt>
        <dd className="font-semibold">{health.rules_loaded}</dd>
      </div>
      <div>
        <dt className="text-navy-700">Ruleset version</dt>
        <dd className="font-mono font-semibold">{health.ruleset_version}</dd>
      </div>
      <div>
        <dt className="text-navy-700">Database</dt>
        <dd className="font-semibold">{health.database === "ok" ? "Connected" : "Unavailable"}</dd>
      </div>
    </dl>
  );
}
