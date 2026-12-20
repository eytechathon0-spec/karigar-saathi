import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import { storeSession } from "../hooks/useAssessment";
import { ArrowIcon, BellIcon, ShieldIcon } from "../components/icons";
import { AppShell } from "../components/layout/AppShell";
import { format } from "../i18n/languages";
import { useI18n } from "../i18n/useI18n";
import {
  deleteAssessment,
  deleteMe,
  exportMe,
  fetchNotifications,
  fetchScenarios,
  listAssessments,
  markNotificationsRead,
  resumeAssessment,
  simulatePolicy,
} from "../lib/api";
import { formatDate, formatInr } from "../lib/format";
import type {
  AssessmentSummary,
  DecisionStatus,
  NotificationView,
  Pathway,
  ScenarioView,
} from "../lib/types";

const STATUS_PILL: Record<DecisionStatus, string> = {
  DETERMINED: "bg-success-50 text-success-700 ring-success-700/30",
  INCOMPLETE: "bg-warning-50 text-warning-700 ring-warning-700/30",
  HUMAN_REVIEW: "bg-danger-50 text-danger-700 ring-danger-700/30",
};

const card = "rounded-3xl bg-white p-5 shadow-sm ring-1 ring-navy-100";

function usePathwayLabel() {
  const { t } = useI18n();
  return (status: DecisionStatus, pathway: Pathway | null) =>
    status === "DETERMINED" && pathway ? t.decision.pathways[pathway] : t.decision.statuses[status];
}

function AlertCard({ item, onOpen }: { item: NotificationView; onOpen: (id: string) => void }) {
  const { t, language } = useI18n();
  const label = usePathwayLabel();
  const { payload } = item;
  const scenarioTitle = payload.scenario
    ? ((t.dashboard.scenarios as Record<string, string>)[payload.scenario] ?? payload.title)
    : t.dashboard.ruleUpdate;
  return (
    <li className={`rounded-2xl border p-4 ${item.read_at ? "border-navy-100 bg-white" : "border-brass-500 bg-brass-50"}`}>
      <div className="flex flex-wrap items-center gap-2">
        {item.read_at ? null : (
          <span className="rounded-full bg-danger-700 px-2 py-0.5 text-[11px] font-bold text-white">{t.dashboard.new}</span>
        )}
        {item.demo ? (
          <span className="rounded-md bg-brass-700 px-2 py-0.5 text-[11px] font-bold tracking-wide text-white">
            {t.demo.label}
          </span>
        ) : null}
        <span className="text-xs text-navy-700">{formatDate(item.created_at, language.code)}</span>
      </div>
      <p className="mt-2 font-bold text-navy-900">{scenarioTitle}</p>
      <p className="text-sm text-navy-700">{payload.assessment_title}</p>
      <div className="mt-3 grid items-center gap-2 sm:grid-cols-[1fr_auto_1fr]">
        <div className="rounded-xl bg-navy-50 p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-navy-700">{t.dashboard.before}</p>
          <p className="font-semibold text-navy-900">{label(payload.before.status, payload.before.pathway)}</p>
        </div>
        <ArrowIcon className="mx-auto h-5 w-5 text-brass-700" />
        <div className="rounded-xl bg-danger-50 p-3 ring-1 ring-danger-700/20">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-danger-700">
            {format(t.dashboard.after, { date: formatDate(payload.effective_date, language.code) })}
          </p>
          <p className="font-semibold text-navy-900">{label(payload.after.status, payload.after.pathway)}</p>
        </div>
      </div>
      {payload.added_requirements.length ? (
        <p className="mt-2 text-sm text-navy-800">
          <span className="font-semibold">{t.dashboard.addedRequirements}:</span>{" "}
          <span lang="en" dir="ltr">
            {payload.added_requirements.join(", ")}
          </span>
        </p>
      ) : null}
      <p lang="en" dir="ltr" className="mt-2 text-start text-sm text-navy-700">
        {payload.after.explanation}
      </p>
      {item.assessment_id ? (
        <button
          type="button"
          onClick={() => onOpen(item.assessment_id as string)}
          className="mt-3 inline-flex items-center gap-1.5 text-sm font-bold text-navy-800 hover:underline"
        >
          {t.dashboard.open} <ArrowIcon />
        </button>
      ) : null}
    </li>
  );
}

function AssessmentCard({
  item,
  onOpen,
  onDelete,
}: {
  item: AssessmentSummary;
  onOpen: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  const { t, language } = useI18n();
  const label = usePathwayLabel();
  const [confirming, setConfirming] = useState(false);
  const turnover = item.highlights.annual_turnover;
  return (
    <li className="flex flex-col rounded-2xl border border-navy-100 bg-cream-50 p-4">
      <p className="font-bold text-navy-900">{item.title}</p>
      <p className="text-xs text-navy-700">
        {format(t.dashboard.savedOn, { date: formatDate(item.saved_at, language.code) })}
      </p>
      <span className={`mt-2 self-start rounded-full px-2.5 py-1 text-xs font-bold ring-1 ${STATUS_PILL[item.status]}`}>
        {label(item.status, item.pathway)}
      </span>
      <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-navy-800">
        {item.highlights.state ? (
          <div>
            <dt className="sr-only">{t.facts.state}</dt>
            <dd>{String(item.highlights.state)}</dd>
          </div>
        ) : null}
        {typeof turnover === "number" ? (
          <div>
            <dt className="sr-only">{t.facts.annual_turnover}</dt>
            <dd>{formatInr(turnover, t)}</dd>
          </div>
        ) : null}
      </dl>
      <div className="mt-auto flex gap-2 pt-3">
        <button
          type="button"
          onClick={() => onOpen(item.id)}
          className="min-h-10 flex-1 rounded-xl bg-navy-800 px-3 text-sm font-semibold text-cream-50 hover:bg-navy-700"
        >
          {t.dashboard.open}
        </button>
        <button
          type="button"
          onClick={() => (confirming ? onDelete(item.id) : setConfirming(true))}
          onBlur={() => setConfirming(false)}
          className={`min-h-10 rounded-xl px-3 text-sm font-semibold ${
            confirming ? "bg-danger-700 text-white" : "text-danger-700 hover:bg-danger-50"
          }`}
        >
          {confirming ? t.dashboard.confirmDelete : t.dashboard.delete}
        </button>
      </div>
    </li>
  );
}

export function AccountPage() {
  const { t } = useI18n();
  const { status, user, refreshUnread, forget } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [assessments, setAssessments] = useState<AssessmentSummary[] | null>(null);
  const [alerts, setAlerts] = useState<NotificationView[]>([]);
  const [scenarios, setScenarios] = useState<ScenarioView[]>([]);
  const [simulation, setSimulation] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const load = useCallback(async () => {
    const [saved, inbox] = await Promise.all([listAssessments(), fetchNotifications()]);
    setAssessments(saved);
    setAlerts(inbox.items);
  }, []);

  useEffect(() => {
    if (status !== "signedIn") return;
    load().catch(() => setAssessments([]));
    fetchScenarios()
      .then(setScenarios)
      .catch(() => undefined);
  }, [status, load]);

  useEffect(() => {
    if (location.hash === "#alerts") document.getElementById("alerts")?.scrollIntoView({ behavior: "smooth" });
  }, [location.hash, alerts.length]);

  if (status === "loading") {
    return (
      <AppShell>
        <p className="mx-auto max-w-5xl px-4 py-10 text-navy-700">{t.common.loading}</p>
      </AppShell>
    );
  }
  if (status === "signedOut") return <Navigate to="/signin?next=/account" replace />;

  const open = async (id: string) => {
    setBusy(true);
    try {
      const view = await resumeAssessment(id);
      storeSession(view.id);
      navigate("/assess");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: string) => {
    await deleteAssessment(id);
    await load();
  };

  const markAll = async () => {
    await markNotificationsRead();
    await load();
    await refreshUnread();
  };

  const simulate = async (scenario: string) => {
    setBusy(true);
    setSimulation(null);
    try {
      const result = await simulatePolicy(scenario);
      setSimulation(
        result.assessments_checked === 0
          ? t.dashboard.needSaved
          : format(t.dashboard.simulated, {
              checked: result.assessments_checked,
              created: result.notifications_created,
            }),
      );
      await load();
      await refreshUnread();
    } finally {
      setBusy(false);
    }
  };

  const download = async () => {
    const data = await exportMe();
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "karigar-saathi-my-data.json";
    link.click();
    URL.revokeObjectURL(url);
  };

  const removeAccount = async () => {
    if (!confirmDelete) {
      setConfirmDelete(true);
      return;
    }
    await deleteMe();
    storeSession(null);
    forget();
    navigate("/");
  };

  const unread = alerts.filter((a) => !a.read_at).length;

  return (
    <AppShell>
      <main className="mx-auto w-full max-w-6xl flex-1 space-y-6 px-4 py-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h1 className="text-3xl font-bold text-navy-900">{format(t.dashboard.greeting, { name: user?.name ?? "" })}</h1>
          <Link
            to="/assess"
            onClick={() => storeSession(null)}
            className="inline-flex min-h-11 items-center gap-2 rounded-2xl bg-brass-700 px-5 font-bold text-white shadow hover:bg-brass-500"
          >
            {t.dashboard.startNew} <ArrowIcon />
          </Link>
        </div>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <section id="alerts" aria-labelledby="alerts-title" className={card}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="alerts-title" className="flex items-center gap-2 text-xl font-bold text-navy-900">
                <BellIcon className="h-5 w-5 text-brass-700" />
                {t.dashboard.alerts}
                {unread ? (
                  <span className="rounded-full bg-danger-700 px-2 py-0.5 text-xs text-white">{unread}</span>
                ) : null}
              </h2>
              {unread ? (
                <button type="button" onClick={() => void markAll()} className="text-sm font-semibold text-navy-800 hover:underline">
                  {t.dashboard.markAll}
                </button>
              ) : null}
            </div>
            {alerts.length ? (
              <ul className="mt-4 space-y-3">
                {alerts.map((item) => (
                  <AlertCard key={item.id} item={item} onOpen={(id) => void open(id)} />
                ))}
              </ul>
            ) : (
              <p className="mt-4 rounded-2xl bg-cream-100 p-4 text-navy-700">{t.dashboard.noAlerts}</p>
            )}
          </section>

          <div className="space-y-6">
            <section aria-labelledby="simulate-title" className="rounded-3xl border-2 border-dashed border-brass-500/60 bg-brass-50/60 p-5">
              <div className="flex items-center gap-2">
                <h2 id="simulate-title" className="text-lg font-bold text-navy-900">
                  {t.dashboard.simulateTitle}
                </h2>
                <span className="rounded-md bg-brass-700 px-2 py-0.5 text-[11px] font-bold tracking-wide text-white">
                  {t.demo.label}
                </span>
              </div>
              <p className="mt-1 text-sm text-navy-700">{t.dashboard.simulateHelp}</p>
              <ul className="mt-3 space-y-2">
                {scenarios.map((scenario) => (
                  <li key={scenario.id} className="flex items-center justify-between gap-3 rounded-2xl bg-white p-3 ring-1 ring-navy-100">
                    <span className="text-sm font-semibold text-navy-900">
                      {(t.dashboard.scenarios as Record<string, string>)[scenario.id] ?? scenario.title}
                    </span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void simulate(scenario.id)}
                      className="min-h-10 shrink-0 rounded-xl bg-navy-800 px-4 text-sm font-semibold text-cream-50 disabled:opacity-50"
                    >
                      {t.dashboard.simulate}
                    </button>
                  </li>
                ))}
              </ul>
              {simulation ? (
                <p role="status" className="mt-3 text-sm font-semibold text-navy-800">
                  {simulation}
                </p>
              ) : null}
            </section>

            <section aria-labelledby="privacy-title" className={card}>
              <h2 id="privacy-title" className="flex items-center gap-2 text-lg font-bold text-navy-900">
                <ShieldIcon className="h-5 w-5 text-success-700" />
                {t.dashboard.privacy}
              </h2>
              <p className="mt-1 text-sm text-navy-700">{t.dashboard.privacyHelp}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => void download()}
                  className="min-h-10 rounded-xl border border-navy-700/30 px-4 text-sm font-semibold text-navy-800 hover:bg-navy-50"
                >
                  {t.dashboard.export}
                </button>
                <button
                  type="button"
                  onClick={() => void removeAccount()}
                  onBlur={() => setConfirmDelete(false)}
                  className={`min-h-10 rounded-xl px-4 text-sm font-semibold ${
                    confirmDelete ? "bg-danger-700 text-white" : "text-danger-700 hover:bg-danger-50"
                  }`}
                >
                  {confirmDelete ? t.dashboard.confirmDeleteAccount : t.dashboard.deleteAccount}
                </button>
              </div>
            </section>
          </div>
        </div>

        <section aria-labelledby="saved-title" className={card}>
          <h2 id="saved-title" className="text-xl font-bold text-navy-900">
            {t.dashboard.assessments}
          </h2>
          {assessments === null ? (
            <p className="mt-3 text-navy-700">{t.common.loading}</p>
          ) : assessments.length ? (
            <ul className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {assessments.map((item) => (
                <AssessmentCard key={item.id} item={item} onOpen={(id) => void open(id)} onDelete={(id) => void remove(id)} />
              ))}
            </ul>
          ) : (
            <p className="mt-3 rounded-2xl bg-cream-100 p-4 text-navy-700">{t.dashboard.empty}</p>
          )}
        </section>
      </main>
    </AppShell>
  );
}
