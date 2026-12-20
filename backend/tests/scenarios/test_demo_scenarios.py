from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from app.domain.facts import FactSheet, FactStatus, SourceType
from app.engine import evaluate_gst_pathway
from tests.conftest import result_for

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "demo_scenarios.yaml"
DATA = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
SCENARIOS = DATA["scenarios"]


def _apply(sheet: FactSheet, item: dict[str, Any]) -> None:
    sheet.observe(
        item["fact"],
        item.get("value"),
        source_type=SourceType(item.get("source", "spoken")),
        original_statement=item.get("statement"),
        source_reference=item.get("reference"),
        candidates=item.get("candidates"),
        declared_unknown=item.get("declared_unknown", False),
    )


def _check(decision, expect: dict[str, Any], sheet: FactSheet) -> None:
    assert decision.status.value == expect["status"]
    if "pathway" in expect:
        assert decision.pathway.value == expect["pathway"]
    if "next_question" in expect:
        assert decision.next_question is not None
        assert decision.next_question.value == expect["next_question"]
    if "questions_include" in expect:
        asked = {q.fact.value for q in decision.open_questions}
        assert set(expect["questions_include"]) <= asked
    if "clarification" in expect:
        clarifications = {q.fact.value for q in decision.open_questions if q.reason == "clarification"}
        assert expect["clarification"] in clarifications
    if "possible_include" in expect:
        assert set(expect["possible_include"]) <= {p.value for p in decision.possible_pathways}
    if "possible_exclude" in expect:
        assert not set(expect["possible_exclude"]) & {p.value for p in decision.possible_pathways}
    if "registration" in expect:
        assert decision.registration.verdict.value == expect["registration"]
    if "registration_rule" in expect:
        assert expect["registration_rule"] in decision.registration.rule_ids
    if expect.get("no_matched_pathway_rule"):
        assert decision.registration.rule_ids == []
        assert decision.pathway is None
    if "pending_facts" in expect:
        for name in expect["pending_facts"]:
            assert sheet.status(name) is FactStatus.PENDING
    if "composition" in expect:
        assert result_for(decision, "COMPOSITION").verdict.value == expect["composition"]
    if "composition_rule" in expect:
        assert expect["composition_rule"] in result_for(decision, "COMPOSITION").rule_ids
    if "composition_clause_contains" in expect:
        clauses = [c.clause for c in result_for(decision, "COMPOSITION").citations]
        assert any(expect["composition_clause_contains"] in clause for clause in clauses)
    if "rule_14a" in expect:
        assert result_for(decision, "RULE_14A").verdict.value == expect["rule_14a"]
    if "rule_14a_rule" in expect:
        assert expect["rule_14a_rule"] in result_for(decision, "RULE_14A").rule_ids
    if "cases" in expect:
        assert [c.id for c in decision.unresolved_cases] == expect["cases"]
        assert decision.escalation_required
    if "reason" in expect:
        assert expect["reason"] in {r.code.value for r in decision.escalation_reasons}
    if "conflict_fact" in expect:
        conflict = next(c for c in decision.conflicts if c.fact.value == expect["conflict_fact"])
        assert [o.source_type.value for o in conflict.observations] == expect["conflict_sources"]
    if "recommended" in expect:
        assert [p.value for p in decision.recommended_pathways] == expect["recommended"]


def test_fixture_is_labelled_demo_data() -> None:
    assert DATA["label"] == "DEMO DATA"


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario(scenario: dict[str, Any]) -> None:
    sheet = FactSheet()
    previous_signature = None
    for index, step in enumerate(scenario["steps"]):
        for item in step["observe"]:
            _apply(sheet, item)
        decision = evaluate_gst_pathway(sheet, as_of=DATA["as_of"])
        _check(decision, step["expect"], sheet)
        signature = (
            decision.status,
            decision.pathway,
            tuple(q.fact for q in decision.open_questions),
            tuple((o.id, o.verdict) for o in decision.options),
        )
        if index:
            assert signature != previous_signature, "each step must change the assessment"
        previous_signature = signature


def test_no_scenario_produces_unsupported_verdicts() -> None:
    for scenario in SCENARIOS:
        sheet = FactSheet()
        for step in scenario["steps"]:
            for item in step["observe"]:
                _apply(sheet, item)
            decision = evaluate_gst_pathway(sheet, as_of=DATA["as_of"])
            if decision.status.value == "DETERMINED":
                assert decision.registration.citations
                assert decision.pathway is not None
            else:
                assert decision.registration.verdict.value == "UNRESOLVED"
                assert decision.recommended_pathways in ([], [decision.pathway])
