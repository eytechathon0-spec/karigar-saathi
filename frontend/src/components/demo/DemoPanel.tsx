import { useState } from "react";
import type { Assessment } from "../../hooks/useAssessment";
import { useI18n } from "../../i18n/useI18n";
import { DEMO_SCENARIOS, type DemoScenario } from "./scenarios";

const STEP_DELAY_MS = 900;

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

interface DemoPanelProps {
  assessment: Assessment;
  onRunning?: (running: boolean) => void;
}

export function DemoPanel({ assessment, onRunning }: DemoPanelProps) {
  const { t } = useI18n();
  const [running, setRunning] = useState<string | null>(null);

  const play = async (scenario: DemoScenario) => {
    setRunning(scenario.id);
    onRunning?.(true);
    try {
      const fresh = await assessment.start();
      if (!fresh) return;
      for (const step of scenario.steps) {
        await wait(STEP_DELAY_MS);
        let ok: boolean;
        if (step.type === "say") {
          ok = await assessment.say(step.text, "typed", "hi-Latn");
        } else if (step.type === "answer") {
          ok = await assessment.answer(step.fact, step.kind, step.value);
        } else {
          ok = await assessment.observe(
            {
              fact: step.fact,
              value: step.value,
              source_type: "document",
              source_reference: `${t.demo.label}: ${t.demo.documentNote}`,
              original_statement: step.statement,
              confidence: 0.95,
            },
            step.kind,
            t.demo.documentNote,
          );
        }
        if (!ok) break;
      }
    } finally {
      setRunning(null);
      onRunning?.(false);
    }
  };

  return (
    <section aria-labelledby="demo-title" className="rounded-3xl border-2 border-dashed border-brass-500/60 bg-brass-50/60 p-4">
      <div className="flex items-center gap-2">
        <h2 id="demo-title" className="text-lg font-bold text-navy-900">
          {t.demo.title}
        </h2>
        <span className="rounded-md bg-brass-700 px-2 py-0.5 text-[11px] font-bold tracking-wider text-white">
          {t.demo.label}
        </span>
      </div>
      <p className="mt-1 text-sm text-navy-700">{t.demo.description}</p>
      <ul className="mt-3 grid gap-2 sm:grid-cols-2">
        {DEMO_SCENARIOS.map((scenario) => {
          const copy = t.demo.scenarios[scenario.id];
          const active = running === scenario.id;
          return (
            <li key={scenario.id}>
              <button
                type="button"
                disabled={running !== null || assessment.busy}
                onClick={() => void play(scenario)}
                className="flex h-full w-full flex-col items-start gap-1 rounded-2xl bg-white p-3 text-start shadow-sm ring-1 ring-navy-100 transition hover:ring-brass-500 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <span className="font-semibold text-navy-900">{copy.title}</span>
                <span className="text-sm text-navy-700">{copy.summary}</span>
                <span className="mt-1 text-sm font-semibold text-brass-700">{active ? t.demo.running : `▶ ${t.demo.run}`}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
