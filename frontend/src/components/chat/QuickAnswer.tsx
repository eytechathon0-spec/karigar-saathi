import { useI18n } from "../../i18n/useI18n";
import type { FactValue, FactView, QuestionPrompt } from "../../lib/types";
import { ValueInput } from "./ValueInput";

interface QuickAnswerProps {
  question: QuestionPrompt;
  fact: FactView | undefined;
  states: string[];
  disabled: boolean;
  onAnswer: (value: FactValue, unknown: boolean) => void;
}

export function QuickAnswer({ question, fact, states, disabled, onAnswer }: QuickAnswerProps) {
  const { t } = useI18n();
  const conflict = question.reason === "conflict";
  const observations = conflict ? (fact?.conflicting ?? []) : [];
  const candidates = conflict ? observations.map((o) => o.value) : question.candidates;
  const labels = conflict
    ? observations.map((o) => (o.source_type === "document" ? t.chat.fromDocument : t.chat.fromConversation))
    : undefined;

  return (
    <section
      aria-label={t.chat.quickTitle}
      className="rounded-2xl border border-brass-500/40 bg-brass-50/70 p-3"
    >
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-brass-700">{t.chat.quickTitle}</p>
      <ValueInput
        key={`${question.fact}-${question.reason}`}
        fact={question.fact}
        kind={question.kind}
        choices={question.choices}
        states={states}
        candidates={candidates}
        candidateLabels={labels}
        suggestion={question.suggestion}
        disabled={disabled}
        allowUnknown={!conflict}
        onSubmit={(value) => onAnswer(value, false)}
        onUnknown={() => onAnswer(null, true)}
      />
    </section>
  );
}
