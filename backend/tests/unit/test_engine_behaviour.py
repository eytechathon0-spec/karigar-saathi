from __future__ import annotations

from datetime import date

from app.domain.decision import DecisionStatus, EscalationCode, Pathway, Verdict
from app.domain.facts import FactSheet, SourceType
from app.engine import evaluate_gst_pathway
from tests.conftest import AS_OF, decide, result_for

UP_INTRA = {"state": "Uttar Pradesh", "supply_category": "goods", "inter_state_sales": False, "ecommerce_sales": False}


def test_evaluation_is_deterministic() -> None:
    facts = {**UP_INTRA, "annual_turnover": 5_000_000, "product_category": "brass artware"}
    first = decide(facts).model_dump()
    second = decide(facts).model_dump()
    assert first == second


def test_state_threshold_differs_by_state() -> None:
    assert decide({**UP_INTRA, "annual_turnover": 3_000_000}).pathway is Pathway.NOT_REQUIRED
    manipur = decide({**UP_INTRA, "state": "Manipur", "annual_turnover": 3_000_000})
    assert manipur.pathway is Pathway.REGULAR_REGISTRATION
    assert "₹20 lakh" in manipur.registration.explanation


def test_explanation_names_threshold_and_turnover() -> None:
    decision = decide({**UP_INTRA, "annual_turnover": 2_500_000})
    assert "₹40 lakh" in decision.registration.explanation
    assert "₹25 lakh" in decision.registration.explanation
    assert decision.registration.effective_date == date(2019, 4, 1)


def test_missing_state_is_asked_first() -> None:
    decision = decide({"supply_category": "goods", "annual_turnover": 1_000_000})
    assert decision.status is DecisionStatus.INCOMPLETE
    assert decision.next_question.value == "state"


def test_robust_decision_does_not_need_irrelevant_facts() -> None:
    decision = decide({**UP_INTRA, "annual_turnover": 1_000_000})
    assert decision.status is DecisionStatus.DETERMINED
    assert decision.pathway is Pathway.NOT_REQUIRED
    assert decision.open_questions == []


def test_handicraft_exemption_lists_conditions_and_requirements() -> None:
    decision = decide(
        {
            "state": "Uttar Pradesh",
            "supply_category": "goods",
            "inter_state_sales": True,
            "ecommerce_sales": False,
            "hsn_code": "741980",
            "manufacturing_method": "handmade",
            "annual_turnover": 1_500_000,
        }
    )
    assert decision.pathway is Pathway.HANDICRAFT_EXEMPTION
    assert decision.registration.verdict is Verdict.CONDITIONAL
    assert any("PAN" in c for c in decision.registration.conditions)
    assert {r.id for r in decision.requirements} == {"PAN_HOLDING", "EWAY_BILL"}
    assert result_for(decision, "COMPOSITION").verdict is Verdict.NOT_APPLICABLE


def test_rule_14a_not_in_force_before_november_2025() -> None:
    facts = {
        **UP_INTRA,
        "annual_turnover": 5_000_000,
        "product_category": "brass artware",
        "registrations_same_pan_in_state": 0,
    }
    before = decide(facts, as_of=date(2025, 10, 31))
    option = result_for(before, "RULE_14A")
    assert option.verdict is Verdict.NOT_APPLICABLE
    assert "2025-11-01" in option.explanation
    after = decide(facts, as_of=date(2025, 11, 1))
    assert result_for(after, "RULE_14A").verdict is Verdict.APPLICABLE


def test_recommended_pathways_include_eligible_options() -> None:
    decision = decide(
        {
            **UP_INTRA,
            "annual_turnover": 5_000_000,
            "product_category": "brass artware",
            "registrations_same_pan_in_state": 0,
        }
    )
    assert decision.recommended_pathways == [
        Pathway.REGULAR_REGISTRATION,
        Pathway.COMPOSITION_SCHEME,
        Pathway.RULE_14A_SIMPLIFIED,
    ]


def test_party_ka_maal_ambiguity_asks_for_clarification() -> None:
    sheet = FactSheet.from_values(
        state="Uttar Pradesh", inter_state_sales=False, ecommerce_sales=False, annual_turnover=3_000_000
    )
    sheet.observe(
        "supply_category",
        candidates=["goods", "job_work"],
        source_type=SourceType.SPOKEN,
        original_statement="Party ka maal bhi aata hai",
    )
    decision = evaluate_gst_pathway(sheet, as_of=AS_OF)
    assert decision.status is DecisionStatus.INCOMPLETE
    assert decision.next_question.value == "supply_category"
    assert decision.open_questions[0].reason == "clarification"


def test_declared_unknown_turnover_escalates() -> None:
    sheet = FactSheet.from_values(**UP_INTRA)
    sheet.observe("annual_turnover", source_type=SourceType.SPOKEN, declared_unknown=True)
    decision = evaluate_gst_pathway(sheet, as_of=AS_OF)
    assert decision.status is DecisionStatus.HUMAN_REVIEW
    assert EscalationCode.UNCERTAIN_FACT in {r.code for r in decision.escalation_reasons}


def test_conflict_on_irrelevant_fact_does_not_block_decision() -> None:
    sheet = FactSheet.from_values(**UP_INTRA, annual_turnover=1_000_000, business_name="Noor Art Metal Works")
    sheet.observe("business_name", "Noor Metal Arts", source_type=SourceType.DOCUMENT)
    decision = evaluate_gst_pathway(sheet, as_of=AS_OF)
    assert decision.status is DecisionStatus.DETERMINED
    assert decision.conflicts == []


def test_conflict_on_relevant_fact_blocks_even_if_outcome_agrees() -> None:
    sheet = FactSheet.from_values(**UP_INTRA)
    sheet.observe("annual_turnover", 1_000_000, source_type=SourceType.SPOKEN)
    sheet.observe("annual_turnover", 2_000_000, source_type=SourceType.DOCUMENT)
    decision = evaluate_gst_pathway(sheet, as_of=AS_OF)
    assert decision.status is DecisionStatus.HUMAN_REVIEW
    assert decision.recommended_pathways == [Pathway.HUMAN_REVIEW]
    assert "₹10 lakh (spoken) vs ₹20 lakh (document)" in decision.escalation_reasons[0].message


def test_manual_resolution_of_conflict_restores_decision() -> None:
    sheet = FactSheet.from_values(**UP_INTRA)
    sheet.observe("annual_turnover", 1_000_000, source_type=SourceType.SPOKEN)
    sheet.observe("annual_turnover", 2_000_000, source_type=SourceType.DOCUMENT)
    sheet.edit("annual_turnover", 2_000_000)
    decision = evaluate_gst_pathway(sheet, as_of=AS_OF)
    assert decision.status is DecisionStatus.DETERMINED
    assert decision.pathway is Pathway.NOT_REQUIRED


def test_low_confidence_document_value_is_not_used_as_evidence() -> None:
    sheet = FactSheet.from_values(**UP_INTRA)
    sheet.observe("annual_turnover", 5_000_000, source_type=SourceType.DOCUMENT, confidence=0.3)
    decision = evaluate_gst_pathway(sheet, as_of=AS_OF)
    assert decision.status is DecisionStatus.INCOMPLETE
    assert decision.next_question.value == "annual_turnover"


def test_every_decision_carries_ruleset_version_and_date() -> None:
    decision = decide(UP_INTRA)
    assert decision.ruleset_version
    assert decision.as_of == AS_OF


def test_human_review_never_recommends_a_registration_pathway() -> None:
    decision = decide(
        {
            "state": "Uttar Pradesh",
            "supply_category": "goods",
            "manufacturing_method": "handmade",
            "inter_state_sales": True,
            "ecommerce_sales": True,
            "hsn_code": "741980",
            "annual_turnover": 1_000_000,
        }
    )
    assert decision.status is DecisionStatus.HUMAN_REVIEW
    assert decision.recommended_pathways == [Pathway.HUMAN_REVIEW]
    assert decision.registration.ca_verification_required
    assert decision.unresolved_cases[0].questions_for_ca


def test_possible_pathways_include_every_outcome_an_unknown_amount_allows() -> None:
    handmade = {
        "state": "Uttar Pradesh",
        "supply_category": "goods",
        "manufacturing_method": "handmade",
        "inter_state_sales": True,
        "ecommerce_sales": False,
        "hsn_code": "741980",
    }
    decision = decide(handmade)
    assert decision.status is DecisionStatus.INCOMPLETE
    assert decision.possible_pathways == [Pathway.HANDICRAFT_EXEMPTION, Pathway.REGULAR_REGISTRATION]
    local = decide({**handmade, "inter_state_sales": False})
    assert local.possible_pathways == [Pathway.NOT_REQUIRED, Pathway.REGULAR_REGISTRATION]
