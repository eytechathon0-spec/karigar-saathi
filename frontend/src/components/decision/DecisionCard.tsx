import { format } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";
import { formatDate } from "../../lib/format";
import type { Citation, DecisionStatus, GSTDecision, RequirementResult, Verdict } from "../../lib/types";

const SEAL_STYLE: Record<DecisionStatus, string> = {
  DETERMINED: "bg-ink-900 text-paper-50",
  INCOMPLETE: "bg-white/45 text-brass-900 ring-1 ring-brass-900/25",
  HUMAN_REVIEW: "bg-danger-700 text-white",
};

const VERDICT_STYLE: Record<Verdict, string> = {
  APPLICABLE: "bg-success-50 text-success-700",
  CONDITIONAL: "bg-brass-50 text-brass-700",
  NOT_APPLICABLE: "bg-ink-50 text-ink-700",
  UNRESOLVED: "bg-warning-50 text-warning-700",
};

function CitationList({ citations }: { citations: Citation[] }) {
  const { t, language } = useI18n();
  if (!citations.length) return null;
  return (
    <ul className="mt-2 space-y-1.5">
      {citations.map((citation) => (
        <li
          key={`${citation.notification}-${citation.clause}`}
          lang="en"
          dir="ltr"
          className="border-s-2 border-brass-300 ps-2.5 text-start text-xs leading-relaxed text-ink-800"
        >
          <a
            href={citation.source_url}
            target="_blank"
            rel="noreferrer noopener"
            className="font-semibold text-ink-800 underline decoration-brass-500 underline-offset-2 hover:text-ink-700"
          >
            {citation.notification}
          </a>
          <span> · {citation.clause}</span>
          <span className="mt-0.5 flex flex-wrap gap-x-2 text-ink-700">
            <span>{format(t.decision.effective, { date: formatDate(citation.effective_date, language.code) })}</span>
            <span className={citation.source_kind === "official" ? "text-success-700" : "text-warning-700"}>
              {citation.source_kind === "official" ? t.decision.official : t.decision.secondary}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function ResultBlock({ result, showTitle }: { result: RequirementResult; showTitle: boolean }) {
  const { t } = useI18n();
  return (
    <div className="py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {showTitle ? (
          <p lang="en" dir="ltr" className="font-semibold text-ink-900">
            {result.title}
          </p>
        ) : (
          <p className="font-semibold text-ink-900">{t.decision.why}</p>
        )}
        <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${VERDICT_STYLE[result.verdict]}`}>
          {t.decision.verdicts[result.verdict]}
        </span>
      </div>
      <p lang="en" dir="ltr" className="mt-1.5 text-start text-sm text-ink-800">
        {result.explanation}
      </p>
      {result.conditions.length ? (
        <div className="mt-2">
          <p className="text-sm font-semibold text-ink-800">{t.decision.conditions}</p>
          <ul lang="en" dir="ltr" className="mt-1 list-disc space-y-0.5 ps-5 text-start text-sm text-ink-800">
            {result.conditions.map((condition) => (
              <li key={condition}>{condition}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {result.ca_verification_required ? (
        <p className="mt-2 inline-block rounded-full bg-warning-50 px-2 py-0.5 text-xs font-semibold text-warning-700 ring-1 ring-warning-700/30">
          {t.decision.caCheck}
        </p>
      ) : null}
      <CitationList citations={result.citations} />
    </div>
  );
}

export function DecisionCard({ decision }: { decision: GSTDecision }) {
  const { t, language } = useI18n();
  const headline =
    decision.status === "DETERMINED" && decision.pathway
      ? t.decision.pathways[decision.pathway]
      : decision.status === "HUMAN_REVIEW"
        ? t.decision.pathways.HUMAN_REVIEW
        : null;
  const requirements = decision.requirements.filter((r) => r.verdict !== "NOT_APPLICABLE");
  const options = decision.options.filter((o) => o.verdict !== "NOT_APPLICABLE");

  const details = [
    decision.status !== "INCOMPLETE" ? <ResultBlock key="registration" result={decision.registration} showTitle={false} /> : null,
    ...requirements.map((result) => <ResultBlock key={result.id} result={result} showTitle />),
    ...(decision.status !== "INCOMPLETE" ? options.map((result) => <ResultBlock key={result.id} result={result} showTitle />) : []),
  ].filter(Boolean);

  return (
    <section aria-labelledby="decision-title" className="flex flex-col gap-3">
      <div key={`${decision.status}-${decision.pathway ?? ""}`} className="plate anim-pop rounded-[22px] px-6 pb-4 pt-6 sm:px-7">
        <span className="plate-sheen" aria-hidden="true" />
        <div className="relative flex flex-wrap items-start justify-between gap-3">
          <p id="decision-title" className="engraved text-sm font-semibold text-brass-900/80">
            {t.decision.title}
          </p>
          <span className={`rounded-full px-3 py-1 text-xs font-bold ${SEAL_STYLE[decision.status]}`}>
            {t.decision.statuses[decision.status]}
          </span>
        </div>
        <p className="engraved relative mt-3 text-[1.7rem] font-bold leading-[1.15] tracking-[-0.01em] text-brass-900 sm:text-[2rem]">
          {headline ?? t.decision.statuses[decision.status]}
        </p>
        <p className="engraved relative mt-2 max-w-prose text-[0.95rem] leading-relaxed text-brass-900/85">
          {t.decision.statusHelp[decision.status]}
        </p>
        {decision.status === "INCOMPLETE" && decision.possible_pathways.length ? (
          <ul className="relative mt-3 flex flex-wrap gap-1.5">
            {decision.possible_pathways.map((pathway) => (
              <li key={pathway} className="rounded-md bg-white/35 px-2.5 py-1 text-sm font-semibold ring-1 ring-brass-900/20">
                {t.decision.pathways[pathway]}
              </li>
            ))}
          </ul>
        ) : null}
        <div className="plate-rule relative mt-5" aria-hidden="true" />
        <div className="relative mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-brass-900/80">
          <p>
            {format(t.decision.ruleset, {
              version: decision.ruleset_version.slice(0, 12),
              date: formatDate(decision.as_of, language.code),
            })}
          </p>
          <button
            type="button"
            onClick={() => window.print()}
            className="rounded-md px-2 py-1 font-semibold text-brass-900 hover:bg-white/30 print:hidden"
          >
            {t.decision.print}
          </button>
        </div>
      </div>
      {decision.escalation_reasons.length ? (
        <div className="rounded-2xl border-s-4 border-danger-700 bg-danger-50 p-4">
          <p className="font-semibold text-danger-700">{t.decision.escalations}</p>
          <ul lang="en" dir="ltr" className="mt-1 list-disc space-y-0.5 ps-5 text-start text-sm text-ink-800">
            {decision.escalation_reasons.map((reason) => (
              <li key={`${reason.code}-${reason.message}`}>{reason.message}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {decision.unresolved_cases.map((item) => (
        <div key={item.id} className="rounded-2xl border-s-4 border-warning-700 bg-warning-50 p-4">
          <p lang="en" dir="ltr" className="text-start font-semibold text-warning-700">
            {item.title}
          </p>
          <p lang="en" dir="ltr" className="mt-1 text-start text-sm text-ink-800">
            {item.description}
          </p>
          <p className="mt-2 text-sm font-semibold text-ink-800">{t.decision.questionsForCa}</p>
          <ol lang="en" dir="ltr" className="mt-1 list-decimal space-y-0.5 ps-5 text-start text-sm text-ink-800">
            {item.questions_for_ca.map((question) => (
              <li key={question}>{question}</li>
            ))}
          </ol>
        </div>
      ))}
      {details.length ? (
        <div className="rounded-2xl bg-surface px-5 py-4 ring-1 ring-ink-100">
          <div className="divide-y divide-ink-100">{details}</div>
          <p className="mt-3 border-t border-ink-100 pt-3 text-xs text-ink-700">{t.decision.englishNote}</p>
        </div>
      ) : null}
    </section>
  );
}
