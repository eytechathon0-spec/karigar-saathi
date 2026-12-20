from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from app.domain.decision import GSTDecision
from app.domain.facts import FactSheet
from app.engine import evaluate_gst_pathway
from app.engine.rulebook import Rulebook
from app.schemas.gst import ObservationInput, RulebookSummary, RuleSummary, UnresolvedCaseSummary


def build_fact_sheet(observations: Iterable[ObservationInput]) -> FactSheet:
    sheet = FactSheet()
    for item in observations:
        sheet.observe(
            item.fact,
            item.value,
            source_type=item.source_type,
            original_statement=item.original_statement,
            source_reference=item.source_reference,
            confidence=item.confidence,
            candidates=item.candidates or None,
            declared_unknown=item.declared_unknown,
        )
    return sheet


def evaluate_observations(
    observations: Iterable[ObservationInput],
    rulebook: Rulebook,
    as_of: date | None = None,
) -> GSTDecision:
    return evaluate_gst_pathway(build_fact_sheet(observations), as_of=as_of, rulebook=rulebook)


def summarize_rulebook(rulebook: Rulebook) -> RulebookSummary:
    return RulebookSummary(
        version=rulebook.version,
        declared_versions=rulebook.declared_versions,
        rules=[
            RuleSummary(
                id=rule.id,
                name=rule.name,
                kind=rule.kind,
                target=rule.target,
                priority=rule.priority,
                status=rule.status,
                ca_verification_required=rule.ca_verification_required,
                threshold=rule.threshold,
                effective_from=rule.effective_from,
                effective_to=rule.effective_to,
                source_file=rule.source_file,
                citation=rule.citation,
            )
            for rule in sorted(rulebook.rules, key=lambda r: (r.source_file, r.priority, r.id))
        ],
        unresolved_cases=[
            UnresolvedCaseSummary(
                id=case.id,
                title=case.title,
                description=case.description,
                questions_for_ca=case.questions_for_ca,
            )
            for case in rulebook.cases.values()
        ],
    )
