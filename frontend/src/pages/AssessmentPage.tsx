import { useState } from "react";
import { ChatPanel } from "../components/chat/ChatPanel";
import { DecisionCard } from "../components/decision/DecisionCard";
import { SavePanel } from "../components/decision/SavePanel";
import { DemoPanel } from "../components/demo/DemoPanel";
import { FactPanel } from "../components/facts/FactPanel";
import { AppShell } from "../components/layout/AppShell";
import { storeSession, useAssessment } from "../hooks/useAssessment";
import { useStates } from "../hooks/useCatalog";
import { useSpeechStatus } from "../hooks/useSpeechStatus";
import { useLlmAvailable } from "../hooks/useUnderstanding";
import { useI18n } from "../i18n/useI18n";

type Tab = "chat" | "facts" | "result";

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

  const tabs: { id: Tab; label: string }[] = [
    { id: "chat", label: t.panel.chat },
    { id: "result", label: t.panel.result },
    { id: "facts", label: t.panel.facts },
  ];

  const newButton = (
    <button
      type="button"
      onClick={() => {
        setTab("chat");
        storeSession(null);
        void start();
      }}
      disabled={locked}
      className="min-h-10 rounded-xl bg-brass-700 px-3 text-sm font-semibold text-white hover:bg-brass-500 disabled:opacity-50"
    >
      {t.common.newAssessment}
    </button>
  );

  return (
    <AppShell actions={newButton}>
      {startError && !session ? (
        <main className="mx-auto w-full max-w-xl px-4 py-10">
          <div role="alert" className="rounded-2xl border border-danger-700/30 bg-white p-6 text-center">
            <p className="font-semibold text-danger-700">{t.status.unreachable}</p>
            <p className="mt-1 text-sm text-navy-700">{t.status.unreachableHelp}</p>
            <button
              type="button"
              onClick={() => void start()}
              className="mt-4 rounded-xl bg-navy-800 px-5 py-2.5 font-semibold text-cream-50"
            >
              {t.common.retry}
            </button>
          </div>
        </main>
      ) : (
        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-4 px-3 py-4 sm:px-4 lg:grid lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:items-start">
          <nav className="flex gap-1 rounded-2xl bg-navy-100 p-1 lg:hidden print:hidden" aria-label={t.panel.result}>
            {tabs.map((item) => (
              <button
                key={item.id}
                type="button"
                aria-pressed={tab === item.id}
                onClick={() => setTab(item.id)}
                className={`min-h-11 flex-1 rounded-xl text-sm font-semibold transition ${
                  tab === item.id ? "bg-white text-navy-900 shadow-sm" : "text-navy-700"
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>
          <div
            className={`${tab === "chat" ? "flex" : "hidden"} h-[calc(100dvh-13rem)] min-h-[28rem] flex-col lg:sticky lg:top-4 lg:flex lg:h-[calc(100dvh-10rem)] print:hidden`}
          >
            <ChatPanel
              assessment={assessment}
              states={states}
              llmAvailable={llmAvailable}
              speechStatus={speech.status}
              onVoiceUnavailable={speech.markUnavailable}
            />
          </div>
          <div className="flex flex-col gap-4">
            {session ? (
              <>
                <div className={`${tab === "result" ? "flex" : "hidden"} flex-col gap-3 lg:flex print:flex`}>
                  <SavePanel session={session} disabled={locked} />
                  <DecisionCard decision={session.decision} />
                </div>
                <div className={`${tab === "result" ? "block" : "hidden"} lg:block print:hidden`}>
                  <DemoPanel assessment={assessment} onRunning={setDemoRunning} />
                </div>
                <div className={`${tab === "facts" ? "block" : "hidden"} lg:block print:block`}>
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
              </>
            ) : (
              <p className="text-navy-700">{t.common.loading}</p>
            )}
          </div>
        </main>
      )}
    </AppShell>
  );
}
