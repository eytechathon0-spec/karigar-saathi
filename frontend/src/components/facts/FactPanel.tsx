import { useState } from "react";
import { format } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";
import { formatValue } from "../../lib/format";
import type { FactName, FactStatus, FactValue, FactView, SessionView } from "../../lib/types";
import { ValueInput } from "../chat/ValueInput";

const STATUS_STYLE: Record<FactStatus, string> = {
  confirmed: "bg-success-50 text-success-700 ring-success-700/30",
  pending: "bg-navy-50 text-navy-700 ring-navy-700/20",
  uncertain: "bg-warning-50 text-warning-700 ring-warning-700/30",
  conflicting: "bg-danger-50 text-danger-700 ring-danger-700/30",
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

  return (
    <li className={`py-2.5 ${muted ? "opacity-60" : ""}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm text-navy-700">{t.facts[fact.name]}</p>
          <p className="break-words font-semibold text-navy-900">{display}</p>
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className={`rounded-full px-2 py-0.5 font-semibold ring-1 ${STATUS_STYLE[fact.status]}`}>
              {t.factStatus[fact.status]}
            </span>
            {fact.source_type ? (
              <span className="rounded-full bg-white px-2 py-0.5 text-navy-700 ring-1 ring-navy-100">
                {t.sources[fact.source_type]}
              </span>
            ) : null}
            {muted ? <span className="text-navy-700">{t.panel.notNeeded}</span> : null}
          </div>
          {fact.original_statement && fact.status !== "pending" ? (
            <p className="mt-1 line-clamp-2 text-xs italic text-navy-700">“{fact.original_statement}”</p>
          ) : null}
        </div>
        <button
          type="button"
          onClick={() => setEditing((value) => !value)}
          disabled={disabled}
          aria-expanded={editing}
          className="shrink-0 rounded-lg px-2.5 py-1.5 text-sm font-semibold text-navy-800 underline-offset-2 hover:bg-navy-50 hover:underline disabled:opacity-40"
        >
          {editing ? t.common.cancel : t.common.edit}
        </button>
      </div>
      {editing ? (
        <div className="mt-2 rounded-xl bg-cream-100 p-2.5">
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
  const facts = session.facts;
  const known = session.facts.filter((f) => f.status === "confirmed").length;

  return (
    <section aria-labelledby="facts-title" className="rounded-3xl bg-white p-4 shadow-sm ring-1 ring-navy-100">
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="facts-title" className="text-lg font-bold text-navy-900">
          {t.panel.facts}
        </h2>
        <span className="text-sm font-semibold text-navy-700">
          {known}/{session.facts.length}
        </span>
      </div>
      <p className="mt-0.5 text-sm text-navy-700">{t.panel.factsHelp}</p>
      <ul className="mt-2 divide-y divide-navy-100">
        {facts.map((fact) => (
          <FactRow
            key={fact.name}
            fact={fact}
            states={states}
            disabled={disabled}
            notNeeded={notNeeded.has(fact.name)}
            onEdit={(value) => onEdit(fact.name, value)}
          />
        ))}
      </ul>
    </section>
  );
}
