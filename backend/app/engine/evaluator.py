from __future__ import annotations

import itertools
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.domain.catalog import FACT_CATALOG, FactKind, FactName
from app.domain.decision import (
    NO_SOURCE_MESSAGE,
    PATHWAY_LABELS,
    Citation,
    ConflictObservation,
    DecisionStatus,
    EscalationCode,
    EscalationReason,
    FactConflict,
    GSTDecision,
    OpenQuestion,
    Pathway,
    RequirementResult,
    UnresolvedCaseResult,
    Verdict,
)
from app.domain.facts import FactRecord, FactSheet, FactStatus
from app.engine.conditions import TriResult, evaluate, operand_keys
from app.engine.context import Dimension, EvaluationContext, build_context
from app.engine.formatting import format_inr, render
from app.engine.rulebook import Rule, Rulebook, get_rulebook

MAX_COMBINATIONS = 4096
REGISTRATION_TITLE = "GST registration requirement"
CLASSIFICATION_MESSAGE = (
    "Product classification is not established, and the outcome depends on whether the goods are notified handicrafts."
)
UNCERTAIN_SUFFIX = "could not be established and the outcome depends on it."
NO_RULE_MESSAGE = "No encoded rule covers this combination of facts. Human verification required."


class EvaluationLimitError(RuntimeError):
    pass


@dataclass(frozen=True)
class Outcome:
    kind: str
    rule_id: str | None = None
    pathway: Pathway | None = None
    verdict: Verdict | None = None
    case: str | None = None
    unknown: frozenset[str] = frozenset()
    reachable: frozenset[Pathway] = frozenset()

    @property
    def signature(self) -> tuple[Any, ...]:
        if self.kind == "match":
            return ("match", self.pathway, self.verdict, self.case)
        return (self.kind,)


@dataclass
class Analysis:
    dimensions: list[Dimension]
    outcomes: list[Outcome]
    mattering: list[Dimension] = field(default_factory=list)

    @property
    def signatures(self) -> set[tuple[Any, ...]]:
        return {o.signature for o in self.outcomes}

    @property
    def robust(self) -> bool:
        return len(self.signatures) == 1

    @property
    def matches(self) -> list[Outcome]:
        return [o for o in self.outcomes if o.kind == "match"]

    @property
    def unknown_operands(self) -> set[str]:
        return {key for o in self.outcomes if o.kind == "unknown" for key in o.unknown}


def _rule_operands(rulebook: Rulebook, rules: list[Rule]) -> set[str]:
    keys: set[str] = set()
    for rule in rules:
        keys |= operand_keys(rulebook.compiled[rule.id])
        for node in rulebook.compiled_exclusions[rule.id]:
            keys |= operand_keys(node)
    if "derived:b2b_tax_upper_bound" in keys:
        keys.add("fact:annual_turnover")
    return keys


def _rule_matches(ctx: EvaluationContext, rule: Rule, assignment: dict[str, Any]) -> TriResult:
    resolve_operand, resolve_ref = ctx.resolver(assignment)
    result = evaluate(ctx.rulebook.compiled[rule.id], resolve_operand, resolve_ref)
    if result.value is False:
        return result
    for exclusion in ctx.rulebook.compiled_exclusions[rule.id]:
        excluded = evaluate(exclusion, resolve_operand, resolve_ref)
        if excluded.value is True:
            return TriResult(False)
        if excluded.value is None:
            return TriResult(None, result.unknown | excluded.unknown)
    return result


def _first_match(ctx: EvaluationContext, rules: list[Rule], assignment: dict[str, Any]) -> Outcome:
    for rule in rules:
        result = _rule_matches(ctx, rule, assignment)
        if result.value is True:
            return Outcome(
                "match",
                rule.id,
                rule.outcome.pathway,
                rule.outcome.verdict,
                rule.outcome.unresolved_case,
            )
        if result.value is None:
            return Outcome(
                "unknown",
                rule.id,
                unknown=result.unknown,
                reachable=_reachable_after(ctx, rules[rules.index(rule) :], assignment),
            )
    return Outcome("none")


def _reachable_after(ctx: EvaluationContext, rules: list[Rule], assignment: dict[str, Any]) -> frozenset[Pathway]:
    reachable: set[Pathway] = set()
    for rule in rules:
        result = _rule_matches(ctx, rule, assignment)
        if result.value is False:
            continue
        if rule.outcome.pathway is not None:
            reachable.add(rule.outcome.pathway)
        if result.value is True:
            break
    return frozenset(reachable)


def _assignments(dimensions: list[Dimension]) -> list[dict[str, Any]]:
    total = 1
    for dimension in dimensions:
        total *= max(len(dimension.values), 1)
    if total > MAX_COMBINATIONS:
        raise EvaluationLimitError(f"Too many uncertain fact combinations ({total})")
    keys = [d.operand for d in dimensions]
    return [dict(zip(keys, combo, strict=True)) for combo in itertools.product(*(d.values for d in dimensions))]


def _analyze(ctx: EvaluationContext, rules: list[Rule]) -> Analysis:
    relevant = _rule_operands(ctx.rulebook, rules)
    dimensions = sorted(
        (d for key, d in ctx.dimensions.items() if key in relevant and d.values),
        key=lambda d: d.operand,
    )
    assignments = _assignments(dimensions)
    outcomes = [_first_match(ctx, rules, assignment) for assignment in assignments]
    analysis = Analysis(dimensions, outcomes)
    for index, dimension in enumerate(dimensions):
        groups: dict[tuple[Any, ...], set[tuple[Any, ...]]] = defaultdict(set)
        for assignment, outcome in zip(assignments, outcomes, strict=True):
            rest = tuple(assignment[d.operand] for i, d in enumerate(dimensions) if i != index)
            groups[rest].add(outcome.signature)
        if any(len(signatures) > 1 for signatures in groups.values()):
            analysis.mattering.append(dimension)
    return analysis


def _always_true(ctx: EvaluationContext, rule: Rule) -> bool:
    relevant = _rule_operands(ctx.rulebook, [rule])
    dimensions = [d for key, d in sorted(ctx.dimensions.items()) if key in relevant and d.values]
    return all(_rule_matches(ctx, rule, a).value is True for a in _assignments(dimensions))


def _unique_citations(citations: list[Citation]) -> list[Citation]:
    seen: dict[tuple[str, str, str], Citation] = {}
    for citation in citations:
        seen.setdefault((citation.notification, citation.clause, citation.source_url), citation)
    return list(seen.values())


def _sort_facts(facts: set[FactName]) -> list[FactName]:
    return sorted(facts, key=lambda name: (FACT_CATALOG[name].priority, name.value))


def _facts_used(ctx: EvaluationContext, rules: list[Rule]) -> list[FactName]:
    facts: set[FactName] = set()
    for key in _rule_operands(ctx.rulebook, rules):
        for name in ctx.facts_for_operand(key):
            if ctx.sheet.status(name) is FactStatus.CONFIRMED:
                facts.add(name)
    for rule in rules:
        if rule.threshold and ctx.state:
            facts.add(FactName.STATE)
    return _sort_facts(facts)


def _result_from_rules(
    ctx: EvaluationContext,
    identifier: str,
    title: str,
    rules: list[Rule],
    verdict: Verdict,
    explanation: str | None = None,
) -> RequirementResult:
    values = ctx.template_values()
    lead = rules[0]
    conditions: list[str] = []
    for rule in rules:
        for item in rule.outcome.conditions_to_meet:
            rendered = render(item, values)
            if rendered not in conditions:
                conditions.append(rendered)
    citations = _unique_citations([rule.citation for rule in rules])
    return RequirementResult(
        id=identifier,
        title=title,
        verdict=verdict,
        explanation=explanation or render(lead.outcome.explanation, values),
        conditions=conditions,
        rule_ids=[rule.id for rule in rules],
        citations=citations,
        facts_used=_facts_used(ctx, rules),
        effective_date=max(c.effective_date for c in citations) if citations else None,
        ca_verification_required=any(rule.ca_verification_required for rule in rules),
    )


def _rules_by_frequency(ctx: EvaluationContext, outcomes: list[Outcome]) -> list[Rule]:
    counts = Counter(o.rule_id for o in outcomes if o.rule_id)
    rules = [ctx.rulebook.rule(rule_id) for rule_id in counts]
    return sorted(rules, key=lambda r: (-counts[r.id], r.priority, r.id))


def _fact_labels(facts: list[FactName]) -> str:
    labels = [FACT_CATALOG[f].label for f in facts]
    if len(labels) <= 1:
        return "".join(labels)
    return ", ".join(labels[:-1]) + " and " + labels[-1]


def _operand_facts(ctx: EvaluationContext, operands: set[str]) -> set[FactName]:
    facts: set[FactName] = set()
    for key in operands:
        facts.update(ctx.facts_for_operand(key))
    return facts


def _display_value(name: FactName, value: Any) -> str:
    if FACT_CATALOG[name].kind is FactKind.MONEY:
        return format_inr(value)
    return str(value)


def _describe_conflict(record: FactRecord) -> str:
    parts = [
        f"{_display_value(record.name, obs.value)} ({obs.source_type.value.replace('_', ' ')})"
        for obs in record.conflicting_observations
    ]
    return f"{FACT_CATALOG[record.name].label} has conflicting values: " + " vs ".join(parts) + "."


@dataclass
class _Gate:
    missing: set[FactName] = field(default_factory=set)
    clarify: set[FactName] = field(default_factory=set)
    escalate: list[Dimension] = field(default_factory=list)


def _gate(ctx: EvaluationContext, analysis: Analysis) -> _Gate:
    gate = _Gate()
    for dimension in analysis.mattering:
        if dimension.origin is FactStatus.PENDING and dimension.question:
            gate.missing.add(dimension.question)
        elif dimension.origin is FactStatus.UNCERTAIN and dimension.question:
            gate.clarify.add(dimension.question)
        elif dimension.origin is not FactStatus.CONFLICTING:
            gate.escalate.append(dimension)
    for name in _operand_facts(ctx, analysis.unknown_operands):
        record = ctx.sheet.record(name)
        if record.status is FactStatus.UNCERTAIN and record.declared_unknown:
            gate.escalate.append(Dimension(f"fact:{name.value}", (), FactStatus.UNCERTAIN, (name,), None))
        elif record.status is FactStatus.UNCERTAIN:
            gate.clarify.add(name)
        elif record.status is not FactStatus.CONFLICTING:
            gate.missing.add(name)
    return gate


def _evaluate_options(
    ctx: EvaluationContext, status: DecisionStatus, pathway: Pathway | None
) -> list[RequirementResult]:
    results: list[RequirementResult] = []
    for option in ctx.rulebook.options:
        all_rules = ctx.rulebook.all_rules_for_target(option.id)
        if status is not DecisionStatus.DETERMINED:
            results.append(
                RequirementResult(
                    id=option.id,
                    title=option.title,
                    verdict=Verdict.UNRESOLVED,
                    explanation="Evaluated once the registration pathway is determined.",
                )
            )
            continue
        if pathway not in option.applies_to:
            label = PATHWAY_LABELS[pathway] if pathway else "not determined"
            results.append(
                RequirementResult(
                    id=option.id,
                    title=option.title,
                    verdict=Verdict.NOT_APPLICABLE,
                    explanation=f"Not evaluated because the pathway is: {label}.",
                )
            )
            continue
        rules = ctx.rulebook.rules_for("option", ctx.as_of, option.id)
        if not rules:
            start = min(rule.effective_from for rule in all_rules)
            results.append(
                RequirementResult(
                    id=option.id,
                    title=option.title,
                    verdict=Verdict.NOT_APPLICABLE,
                    explanation=(
                        f"{option.title} is not in force on {ctx.as_of.isoformat()}; "
                        f"it applies from {start.isoformat()}."
                    ),
                    rule_ids=[rule.id for rule in all_rules],
                    citations=_unique_citations([rule.citation for rule in all_rules]),
                )
            )
            continue
        results.append(_evaluate_option(ctx, option.id, option.title, rules))
    return results


def _evaluate_option(ctx: EvaluationContext, identifier: str, title: str, rules: list[Rule]) -> RequirementResult:
    blockers = [rule for rule in rules if rule.outcome.verdict is Verdict.NOT_APPLICABLE and _always_true(ctx, rule)]
    if blockers:
        values = ctx.template_values()
        explanation = " ".join(render(rule.outcome.explanation, values) for rule in blockers)
        return _result_from_rules(ctx, identifier, title, blockers, Verdict.NOT_APPLICABLE, explanation)
    analysis = _analyze(ctx, rules)
    if analysis.robust and analysis.outcomes[0].kind == "match":
        verdict = analysis.outcomes[0].verdict
        return _result_from_rules(ctx, identifier, title, _rules_by_frequency(ctx, analysis.outcomes), verdict)
    if analysis.robust and analysis.outcomes[0].kind == "none":
        return RequirementResult(
            id=identifier,
            title=title,
            verdict=Verdict.UNRESOLVED,
            explanation=NO_RULE_MESSAGE,
            ca_verification_required=True,
        )
    gate = _gate(ctx, analysis)
    depends_on = _sort_facts(gate.missing | gate.clarify | {f for d in analysis.mattering for f in d.facts})
    matched = _rules_by_frequency(ctx, analysis.matches)
    eligible = [r for r in matched if r.outcome.verdict in (Verdict.APPLICABLE, Verdict.CONDITIONAL)]
    explanation = (
        f"Eligibility depends on {_fact_labels(depends_on)}."
        if depends_on
        else "Eligibility depends on facts that are not yet confirmed."
    )
    if eligible:
        explanation += " " + render(eligible[0].outcome.explanation, ctx.template_values())
    base = (
        _result_from_rules(ctx, identifier, title, matched, Verdict.CONDITIONAL, explanation)
        if matched
        else RequirementResult(id=identifier, title=title, verdict=Verdict.CONDITIONAL, explanation=explanation)
    )
    base.conditions = [f"Confirm: {FACT_CATALOG[f].label}." for f in depends_on] + base.conditions
    return base


def _evaluate_requirements(ctx: EvaluationContext, pathway: Pathway) -> list[RequirementResult]:
    results: list[RequirementResult] = []
    for definition in ctx.rulebook.requirements:
        if pathway not in definition.applies_to:
            continue
        for rule in ctx.rulebook.rules_for("requirement", ctx.as_of, definition.id):
            if _rule_matches(ctx, rule, {}).value is True:
                results.append(_result_from_rules(ctx, definition.id, definition.title, [rule], rule.outcome.verdict))
                break
        else:
            results.append(
                RequirementResult(
                    id=definition.id,
                    title=definition.title,
                    verdict=Verdict.CONDITIONAL,
                    explanation=definition.fallback_explanation,
                )
            )
    return results


def _possible_pathways(analysis: Analysis) -> list[Pathway]:
    found = {o.pathway for o in analysis.matches if o.pathway is not None}
    for outcome in analysis.outcomes:
        if outcome.kind == "unknown":
            found |= outcome.reachable
    if any(o.kind == "none" for o in analysis.outcomes):
        found.add(Pathway.HUMAN_REVIEW)
    return [p for p in Pathway if p in found]


def evaluate_gst_pathway(
    business_facts: FactSheet,
    *,
    as_of: date | None = None,
    rulebook: Rulebook | None = None,
) -> GSTDecision:
    book = rulebook or get_rulebook()
    when = as_of or date.today()
    ctx = build_context(business_facts, book, when)
    pathway_rules = book.rules_for("pathway", when)
    analysis = _analyze(ctx, pathway_rules)
    gate = _gate(ctx, analysis)

    relevant_facts = _operand_facts(ctx, _rule_operands(book, pathway_rules)) | {FactName.STATE}
    conflict_records = [r for r in business_facts.conflicts() if r.name in relevant_facts]
    conflicts = [
        FactConflict(
            fact=r.name,
            observations=[
                ConflictObservation(
                    value=o.value,
                    source_type=o.source_type,
                    source_reference=o.source_reference,
                    original_statement=o.original_statement,
                )
                for o in r.conflicting_observations
            ],
        )
        for r in sorted(conflict_records, key=lambda r: FACT_CATALOG[r.name].priority)
    ]
    reasons: list[EscalationReason] = [
        EscalationReason(code=EscalationCode.FACT_CONFLICT, message=_describe_conflict(r), facts=[r.name])
        for r in sorted(conflict_records, key=lambda r: FACT_CATALOG[r.name].priority)
    ]
    cases: list[str] = []

    single = analysis.outcomes[0] if analysis.robust else None
    if single is not None and single.kind == "match":
        if single.pathway is Pathway.HUMAN_REVIEW:
            status = DecisionStatus.HUMAN_REVIEW
            cases.append(single.case)
        elif conflicts:
            status = DecisionStatus.HUMAN_REVIEW
        else:
            status = DecisionStatus.DETERMINED
    elif conflicts or gate.escalate:
        status = DecisionStatus.HUMAN_REVIEW
    elif gate.missing or gate.clarify:
        status = DecisionStatus.INCOMPLETE
    else:
        status = DecisionStatus.HUMAN_REVIEW

    if status is DecisionStatus.HUMAN_REVIEW:
        if all(o.kind == "match" and o.pathway is Pathway.HUMAN_REVIEW for o in analysis.outcomes):
            for outcome in analysis.outcomes:
                if outcome.case and outcome.case not in cases:
                    cases.append(outcome.case)
        for dimension in gate.escalate:
            if dimension.classification:
                if "UNR-005" not in cases:
                    cases.append("UNR-005")
                reasons.append(
                    EscalationReason(
                        code=EscalationCode.CLASSIFICATION_UNKNOWN,
                        message=CLASSIFICATION_MESSAGE,
                        facts=list(dimension.facts),
                    )
                )
            else:
                reasons.append(
                    EscalationReason(
                        code=EscalationCode.UNCERTAIN_FACT,
                        message=f"{_fact_labels(list(dimension.facts))}: {UNCERTAIN_SUFFIX}",
                        facts=list(dimension.facts),
                    )
                )
        for case_id in cases:
            reasons.append(
                EscalationReason(
                    code=EscalationCode.UNRESOLVED_LEGAL_CASE,
                    message=book.cases[case_id].title,
                )
            )
        if any(o.kind == "none" for o in analysis.outcomes):
            reasons.append(
                EscalationReason(
                    code=EscalationCode.NO_RULE_COVERS,
                    message=NO_RULE_MESSAGE,
                )
            )

    values = ctx.template_values()
    pathway: Pathway | None = None
    if status is DecisionStatus.DETERMINED:
        pathway = single.pathway
        matched_rules = _rules_by_frequency(ctx, analysis.outcomes)
        registration = _result_from_rules(ctx, "GST_REGISTRATION", REGISTRATION_TITLE, matched_rules, single.verdict)
        if not registration.citations:
            status = DecisionStatus.HUMAN_REVIEW
            reasons.append(EscalationReason(code=EscalationCode.NO_AUTHORITATIVE_SOURCE, message=NO_SOURCE_MESSAGE))
    if status is DecisionStatus.HUMAN_REVIEW:
        pathway = Pathway.HUMAN_REVIEW
        matched_rules = _rules_by_frequency(ctx, analysis.matches)
        summary = " ".join(reason.message for reason in reasons) or "A legal condition could not be resolved."
        explanation = f"No final registration recommendation. {summary}"
        if single is not None and single.kind == "match" and single.pathway is Pathway.HUMAN_REVIEW:
            explanation = render(matched_rules[0].outcome.explanation, values)
        registration = (
            _result_from_rules(
                ctx, "GST_REGISTRATION", REGISTRATION_TITLE, matched_rules, Verdict.UNRESOLVED, explanation
            )
            if matched_rules
            else RequirementResult(
                id="GST_REGISTRATION",
                title=REGISTRATION_TITLE,
                verdict=Verdict.UNRESOLVED,
                explanation=explanation,
                ca_verification_required=True,
            )
        )
        registration.ca_verification_required = True
    if status is DecisionStatus.INCOMPLETE:
        needed = _sort_facts(gate.missing | gate.clarify)
        possible = [PATHWAY_LABELS[p] for p in _possible_pathways(analysis)]
        explanation = f"Not yet determined. The registration position depends on {_fact_labels(needed)}."
        if possible:
            explanation += " Possible outcomes: " + "; ".join(possible) + "."
        registration = RequirementResult(
            id="GST_REGISTRATION",
            title=REGISTRATION_TITLE,
            verdict=Verdict.UNRESOLVED,
            explanation=explanation,
        )

    options = _evaluate_options(ctx, status, pathway)
    requirements = _evaluate_requirements(ctx, pathway) if status is DecisionStatus.DETERMINED else []

    recommended: list[Pathway] = []
    if status is DecisionStatus.DETERMINED:
        recommended.append(pathway)
        by_id = {o.id: o for o in options}
        if by_id.get("COMPOSITION") and by_id["COMPOSITION"].verdict is Verdict.APPLICABLE:
            recommended.append(Pathway.COMPOSITION_SCHEME)
        if by_id.get("RULE_14A") and by_id["RULE_14A"].verdict is Verdict.APPLICABLE:
            recommended.append(Pathway.RULE_14A_SIMPLIFIED)
    elif status is DecisionStatus.HUMAN_REVIEW:
        recommended.append(Pathway.HUMAN_REVIEW)

    open_questions = [
        OpenQuestion(fact=name, reason="missing", label=FACT_CATALOG[name].label) for name in _sort_facts(gate.missing)
    ] + [
        OpenQuestion(fact=name, reason="clarification", label=FACT_CATALOG[name].label)
        for name in _sort_facts(gate.clarify - gate.missing)
    ]
    open_questions.sort(key=lambda q: FACT_CATALOG[q.fact].priority)

    not_needed: set[FactName] = set()
    if status is DecisionStatus.DETERMINED:
        mattering = {d.operand for d in analysis.mattering}
        for dimension in analysis.dimensions:
            if dimension.operand not in mattering and dimension.origin is not FactStatus.CONFIRMED:
                not_needed.update(n for n in dimension.facts if business_facts.status(n) is not FactStatus.CONFIRMED)

    all_results = [registration, *options, *requirements]
    matched_ids = sorted({rule_id for result in all_results for rule_id in result.rule_ids})
    citations = _unique_citations([c for result in all_results for c in result.citations])

    return GSTDecision(
        status=status,
        pathway=pathway,
        pathway_label=PATHWAY_LABELS[pathway] if pathway else None,
        registration=registration,
        options=options,
        requirements=requirements,
        recommended_pathways=recommended,
        possible_pathways=_possible_pathways(analysis),
        open_questions=open_questions,
        next_question=open_questions[0].fact if status is DecisionStatus.INCOMPLETE and open_questions else None,
        not_needed_for_pathway=_sort_facts(not_needed),
        conflicts=conflicts,
        unresolved_cases=[
            UnresolvedCaseResult(
                id=case_id,
                title=book.cases[case_id].title,
                description=book.cases[case_id].description,
                questions_for_ca=book.cases[case_id].questions_for_ca,
            )
            for case_id in cases
        ],
        escalation_required=status is DecisionStatus.HUMAN_REVIEW,
        escalation_reasons=reasons,
        matched_rule_ids=matched_ids,
        citations=citations,
        ruleset_version=book.version,
        as_of=when,
    )
