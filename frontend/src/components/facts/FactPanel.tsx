import { useState } from "react";
import { format } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";
import { formatValue } from "../../lib/format";
import type { FactName, FactStatus, FactValue, FactView, SessionView } from "../../lib/types";
import { ValueInput } from "../chat/ValueInput";

const STATUS_DOT: Record<FactStatus, string> = {
  confirmed: "bg-success-700",
  pending: "bg-ink-100 ring-1 ring-ink-700/30",
  uncertain: "bg-warning-700",
  conflicting: "bg-danger-700",
};

const STATUS_TEXT: Record<FactStatus, string> = {
  confirmed: "text-success-700",
  pending: "text-ink-700",
  uncertain: "text-warning-700",
  conflicting: "text-danger-700",
};

interface FactPanelProps {
  session: SessionView;
  states: string[];
  disabled: boolean;
  onEdit: (fact: FactName, value: FactValue) => void;
}

function FactRow({
  fact,
  states,
  disabled,
  notNeeded,
  onEdit,
}: {
  fact: FactView;
  states: string[];
  disabled: boolean;
  notNeeded: boolean;
  onEdit: (value: FactValue) => void;
}) {
  const { t } = useI18n();
  const [editing, setEditing] = useState(false);
  const muted = fact.status === "pending" && notNeeded;

  let display: string;
  if (fact.status === "conflicting") {
    display = fact.conflicting.map((o) => formatValue(fact.kind, o.value, t)).join(" ≠ ");
  } else if (fact.declared_unknown) {
    display = t.panel.declaredUnknown;
  } else if (fact.status === "uncertain" && fact.candidates.length) {
    display = format(t.panel.candidates, {
      values: fact.candidates.map((c) => formatValue(fact.kind, c, t)).join(", "),
    });
  } else {
    display = formatValue(fact.kind, fact.value, t);
  }

  const pending = fact.status === "pending";
  return (
    <li className={`anim-from-start py-3 ${muted ? "opacity-60" : ""}`}>
      <div className="flex items-start gap-3">
        <span className={`mt-2 h-2 w-2 shrink-0 rounded-full ${STATUS_DOT[fact.status]}`} aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <p className="text-sm text-ink-700">{t.facts[fact.name]}</p>
            {!pending ? (
              <p className="text-xs text-ink-700">
                <span className={`font-semibold ${STATUS_TEXT[fact.status]}`}>{t.factStatus[fact.status]}</span>
                {fact.source_type ? <span> · {t.sources[fact.source_type]}</span> : null}
              </p>
            ) : muted ? (
              <p className="text-xs text-ink-700">{t.panel.notNeeded}</p>
            ) : null}
          </div>
          {!pending ? <p className="break-words text-[1.05rem] font-semibold leading-snug text-ink-900">{display}</p> : null}
          {fact.original_statement && !pending ? (
            <p className="mt-1 line-clamp-2 border-s-2 border-ink-100 ps-2 text-xs text-ink-700">{fact.original_statement}</p>
          ) : null}
        </div>
        <button
          type="button"
          onClick={() => setEditing((value) => !value)}
          disabled={disabled}
          aria-expanded={editing}
          className="shrink-0 rounded-md px-2 py-1 text-sm font-semibold text-ink-800 underline decoration-ink-100 underline-offset-4 hover:decoration-brass-500 disabled:opacity-40"
        >
          {editing ? t.common.cancel : pending ? t.common.add : t.common.edit}
        </button>
      </div>
      {editing ? (
        <div className="mt-2 ms-5 rounded-xl bg-paper-50 p-3 ring-1 ring-ink-100">
          <ValueInput
            fact={fact.name}
            kind={fact.kind}
            choices={fact.choices}
            states={states}
            initial={fact.value}
            candidates={fact.status === "conflicting" ? fact.conflicting.map((o) => o.value) : fact.candidates}
            candidateLabels={
              fact.status === "conflicting"
                ? fact.conflicting.map((o) => (o.source_type === "document" ? t.chat.fromDocument : t.chat.fromConversation))
                : undefined
            }
            disabled={disabled}
            onSubmit={(value) => {
              setEditing(false);
              onEdit(value);
            }}
          />
        </div>
      ) : null}
    </li>
  );
}

export function FactPanel({ session, states, disabled, onEdit }: FactPanelProps) {
  const { t } = useI18n();
  const notNeeded = new Set(session.decision.not_needed_for_pathway);
  const given = session.facts.filter((f) => f.status !== "pending");
  const open = session.facts.filter((f) => f.status === "pending");
  const known = session.facts.filter((f) => f.status === "confirmed").length;
  const row = (fact: FactView) => (
    <FactRow
      key={fact.name}
      fact={fact}
      states={states}
      disabled={disabled}
      notNeeded={notNeeded.has(fact.name)}
      onEdit={(value) => onEdit(fact.name, value)}
    />
  );

  return (
    <section aria-labelledby="facts-title" className="rounded-2xl bg-surface px-5 py-4 ring-1 ring-ink-100">
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="facts-title" className="text-lg font-bold text-ink-900">
          {t.panel.facts}
        </h2>
        <span className="text-sm font-semibold tabular-nums text-ink-700">
          {known}/{session.facts.length}
        </span>
      </div>
      <p className="mt-0.5 text-sm text-ink-700">{t.panel.factsHelp}</p>
      {given.length ? <ul className="mt-1 divide-y divide-ink-100">{given.map(row)}</ul> : null}
      {open.length ? (
        <details className="group mt-2 border-t border-ink-100 pt-2">
          <summary className="flex min-h-10 cursor-pointer list-none items-center justify-between rounded-md text-sm font-semibold text-ink-800">
            <span>{format(t.panel.notAskedCount, { count: open.length })}</span>
            <span aria-hidden="true" className="text-ink-700 transition-transform group-open:rotate-180">
              ▾
            </span>
          </summary>
          <ul className="divide-y divide-ink-100">{open.map(row)}</ul>
        </details>
      ) : null}
    </section>
  );
}
