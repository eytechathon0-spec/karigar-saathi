import { useState } from "react";
import { ApplicationPanel } from "../components/application/ApplicationPanel";
import { ChatPanel } from "../components/chat/ChatPanel";
import { DecisionCard } from "../components/decision/DecisionCard";
import { SavePanel } from "../components/decision/SavePanel";
import { DemoPanel } from "../components/demo/DemoPanel";
import { DocumentsPanel } from "../components/documents/DocumentsPanel";
import { FactPanel } from "../components/facts/FactPanel";
import { AppShell } from "../components/layout/AppShell";
import { storeSession, useAssessment } from "../hooks/useAssessment";
import { useStates } from "../hooks/useCatalog";
import { useSpeechStatus } from "../hooks/useSpeechStatus";
import { useLlmAvailable } from "../hooks/useUnderstanding";
import { useI18n } from "../i18n/useI18n";

type Tab = "chat" | "facts" | "result" | "documents" | "application";

export function AssessmentPage() {
  const { t } = useI18n();
  const assessment = useAssessment();
  const states = useStates();
  const speech = useSpeechStatus();
  const llmAvailable = useLlmAvailable();
  const [tab, setTab] = useState<Tab>("chat");
  const [demoRunning, setDemoRunning] = useState(false);
  const { session, busy, startError, start, edit } = assessment;
  const locked = busy || demoRunning;

  const applicationOpen = session?.application_available === true;
  const tabs: { id: Tab; label: string }[] = [
    { id: "chat", label: t.panel.chat },
    { id: "result", label: t.panel.result },
    ...(applicationOpen ? [{ id: "application" as Tab, label: t.application.tab }] : []),
    { id: "documents", label: t.docs.tab },
    { id: "facts", label: t.panel.facts },
  ];
  const activeTab: Tab = tab === "application" && !applicationOpen ? "result" : tab;
  const openApplication = () => {
    setTab("application");
    window.setTimeout(() => {
      document.getElementById("application")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 60);
  };

  const newButton = (
    <button
      type="button"
      onClick={() => {
        setTab("chat");
        storeSession(null);
        void start();
      }}
      disabled={locked}
      className="ms-1 min-h-9 rounded-lg bg-brass-300 px-3.5 text-sm font-semibold text-ink-900 transition-colors hover:bg-brass-100 disabled:opacity-50"
    >
      {t.common.newAssessment}
    </button>
  );

  return (
    <AppShell actions={newButton}>
      {startError && !session ? (
        <main className="mx-auto w-full max-w-xl px-4 py-10">
          <div role="alert" className="rounded-2xl border border-danger-700/30 bg-surface p-6 text-center">
            <p className="font-semibold text-danger-700">{t.status.unreachable}</p>
            <p className="mt-1 text-sm text-ink-700">{t.status.unreachableHelp}</p>
            <button
              type="button"
              onClick={() => void start()}
              className="mt-4 rounded-xl bg-ink-800 px-5 py-2.5 font-semibold text-paper-50"
            >
              {t.common.retry}
            </button>
          </div>
        </main>
      ) : (
        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-4 px-3 py-4 sm:px-6 lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-start lg:gap-6 lg:py-6">
          <nav className="sticky top-0 z-10 -mx-3 flex gap-1 bg-paper-50/95 px-3 py-1.5 backdrop-blur lg:hidden print:hidden" aria-label={t.panel.result}>
            {tabs.map((item) => (
              <button
                key={item.id}
                type="button"
                aria-pressed={activeTab === item.id}
                onClick={() => setTab(item.id)}
                className={`min-h-10 flex-1 rounded-lg text-sm font-semibold transition-colors ${
                  activeTab === item.id ? "bg-ink-900 text-paper-50" : "text-ink-700 hover:bg-ink-50"
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>
          <div
            data-reveal="start"
            className={`${activeTab === "chat" ? "flex" : "hidden"} h-[calc(100dvh-11rem)] min-h-[28rem] flex-col lg:sticky lg:top-6 lg:flex lg:h-[calc(100dvh-8.5rem)] lg:max-h-[56rem] print:hidden`}
          >
            <ChatPanel
              assessment={assessment}
              states={states}
              llmAvailable={llmAvailable}
              speechStatus={speech.status}
              onVoiceUnavailable={speech.markUnavailable}
              onOpenApplication={openApplication}
            />
          </div>
          <div className="flex flex-col gap-4">
            {session ? (
              <>
                <div data-reveal="end" data-step="1" className={`${activeTab === "result" ? "flex" : "hidden"} flex-col gap-3 lg:flex print:flex`}>
                  <DecisionCard decision={session.decision} />
                  <SavePanel session={session} disabled={locked} />
                </div>
                {applicationOpen ? (
                  <div data-reveal="end" data-step="2" className={`${activeTab === "application" ? "block" : "hidden"} lg:block print:hidden`}>
                    <ApplicationPanel session={session} states={states} disabled={locked} serverVoice={speech.status} />
                  </div>
                ) : null}
                <div data-reveal="end" data-step="2" className={`${activeTab === "documents" ? "block" : "hidden"} lg:block print:hidden`}>
                  <DocumentsPanel session={session} assessment={assessment} disabled={locked} />
                </div>
                <div data-reveal="end" data-step="3" className={`${activeTab === "facts" ? "block" : "hidden"} lg:block print:block`}>
                  <FactPanel
                    session={session}
                    states={states}
                    disabled={locked}
                    onEdit={(fact, value) => {
                      const kind = session.facts.find((f) => f.name === fact)?.kind ?? "text";
                      void edit(fact, kind, value);
                    }}
                  />
                </div>
                <div data-reveal="end" data-step="4" className={`${activeTab === "result" ? "block" : "hidden"} lg:block print:hidden`}>
                  <DemoPanel assessment={assessment} onRunning={setDemoRunning} />
                </div>
              </>
            ) : (
              <p className="text-ink-700">{t.common.loading}</p>
            )}
          </div>
        </main>
      )}
    </AppShell>
  );
}
