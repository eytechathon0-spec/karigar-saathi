import { format } from "../../i18n/languages";
import { useI18n } from "../../i18n/useI18n";
import { formatDate } from "../../lib/format";
import type { Citation, DecisionStatus, GSTDecision, RequirementResult, Verdict } from "../../lib/types";

const STATUS_STYLE: Record<DecisionStatus, string> = {
  DETERMINED: "bg-success-700 text-white",
  INCOMPLETE: "bg-warning-700 text-white",
  HUMAN_REVIEW: "bg-danger-700 text-white",
};

const VERDICT_STYLE: Record<Verdict, string> = {
  APPLICABLE: "bg-success-50 text-success-700 ring-success-700/30",
  CONDITIONAL: "bg-brass-50 text-brass-700 ring-brass-700/30",
  NOT_APPLICABLE: "bg-navy-50 text-navy-700 ring-navy-700/20",
  UNRESOLVED: "bg-warning-50 text-warning-700 ring-warning-700/30",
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
          className="rounded-lg bg-cream-100 px-2.5 py-1.5 text-start text-xs text-navy-800"
        >
          <a
            href={citation.source_url}
            target="_blank"
            rel="noreferrer noopener"
            className="font-semibold text-navy-800 underline decoration-brass-500 underline-offset-2 hover:text-navy-700"
          >
            {citation.notification}
          </a>
          <span> · {citation.clause}</span>
          <span className="mt-0.5 flex flex-wrap gap-x-2 text-navy-700">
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
    <div className="rounded-2xl border border-navy-100 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {showTitle ? (
          <p lang="en" dir="ltr" className="font-semibold text-navy-900">
            {result.title}
          </p>
        ) : (
          <p className="font-semibold text-navy-900">{t.decision.why}</p>
        )}
        <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${VERDICT_STYLE[result.verdict]}`}>
          {t.decision.verdicts[result.verdict]}
        </span>
      </div>
      <p lang="en" dir="ltr" className="mt-1.5 text-start text-sm text-navy-800">
        {result.explanation}
      </p>
      {result.conditions.length ? (
        <div className="mt-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-navy-700">{t.decision.conditions}</p>
          <ul lang="en" dir="ltr" className="mt-1 list-disc space-y-0.5 ps-5 text-start text-sm text-navy-800">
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

  return (
    <section aria-labelledby="decision-title" className="overflow-hidden rounded-3xl bg-white shadow-sm ring-1 ring-navy-100">
      <div className={`px-4 py-3 ${STATUS_STYLE[decision.status]}`}>
        <p id="decision-title" className="text-xs font-semibold uppercase tracking-wider opacity-90">
          {t.decision.title} · {t.decision.statuses[decision.status]}
        </p>
        {headline ? <p className="mt-1 text-xl font-bold leading-tight">{headline}</p> : null}
        <p className="mt-1 text-sm opacity-95">{t.decision.statusHelp[decision.status]}</p>
        {decision.status === "INCOMPLETE" && decision.possible_pathways.length ? (
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {decision.possible_pathways.map((pathway) => (
              <li key={pathway} className="rounded-full bg-white/20 px-2.5 py-0.5 text-sm font-semibold">
                {t.decision.pathways[pathway]}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
      <div className="space-y-3 p-4">
        {decision.status !== "INCOMPLETE" ? <ResultBlock result={decision.registration} showTitle={false} /> : null}
        {decision.escalation_reasons.length ? (
          <div className="rounded-2xl bg-danger-50 p-3 ring-1 ring-danger-700/20">
            <p className="font-semibold text-danger-700">{t.decision.escalations}</p>
            <ul lang="en" dir="ltr" className="mt-1 list-disc space-y-0.5 ps-5 text-start text-sm text-navy-800">
              {decision.escalation_reasons.map((reason) => (
                <li key={`${reason.code}-${reason.message}`}>{reason.message}</li>
              ))}
            </ul>
          </div>
        ) : null}
        {decision.unresolved_cases.map((item) => (
          <div key={item.id} className="rounded-2xl bg-warning-50 p-3 ring-1 ring-warning-700/20">
            <p lang="en" dir="ltr" className="text-start font-semibold text-warning-700">
              {item.title}
            </p>
            <p lang="en" dir="ltr" className="mt-1 text-start text-sm text-navy-800">
              {item.description}
            </p>
            <p className="mt-2 text-xs font-semibold uppercase tracking-wide text-navy-700">{t.decision.questionsForCa}</p>
            <ol lang="en" dir="ltr" className="mt-1 list-decimal space-y-0.5 ps-5 text-start text-sm text-navy-800">
              {item.questions_for_ca.map((question) => (
                <li key={question}>{question}</li>
              ))}
            </ol>
          </div>
        ))}
        {requirements.length ? (
          <div>
            <h3 className="mb-2 font-bold text-navy-900">{t.decision.requirements}</h3>
            <div className="space-y-2">
              {requirements.map((result) => (
                <ResultBlock key={result.id} result={result} showTitle />
              ))}
            </div>
          </div>
        ) : null}
        {options.length && decision.status !== "INCOMPLETE" ? (
          <div>
            <h3 className="mb-2 font-bold text-navy-900">{t.decision.options}</h3>
            <div className="space-y-2">
              {options.map((result) => (
                <ResultBlock key={result.id} result={result} showTitle />
              ))}
            </div>
          </div>
        ) : null}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-navy-100 pt-3">
          <p className="text-xs text-navy-700">
            {format(t.decision.ruleset, {
              version: decision.ruleset_version.slice(0, 12),
              date: formatDate(decision.as_of, language.code),
            })}
          </p>
          <button
            type="button"
            onClick={() => window.print()}
            className="rounded-lg px-2.5 py-1.5 text-sm font-semibold text-navy-800 hover:bg-navy-50 print:hidden"
          >
            {t.decision.print}
          </button>
        </div>
        <p className="text-xs text-navy-700">{t.decision.englishNote}</p>
      </div>
    </section>
  );
}
