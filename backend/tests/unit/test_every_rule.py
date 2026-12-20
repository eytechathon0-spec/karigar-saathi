from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from app.domain.decision import DecisionStatus, Pathway, Verdict
from tests.conftest import decide, result_for

UP_GOODS = {"state": "Uttar Pradesh", "supply_category": "goods"}
UP_INTRA = {**UP_GOODS, "inter_state_sales": False, "ecommerce_sales": False}
UP_REGULAR = {**UP_INTRA, "annual_turnover": 5_000_000, "product_category": "brass artware"}
HANDICRAFT = {**UP_GOODS, "inter_state_sales": True, "hsn_code": "741980", "manufacturing_method": "handmade"}
MACHINE_INTER = {
    **UP_GOODS,
    "inter_state_sales": True,
    "manufacturing_method": "machine",
    "product_category": "steel utensils",
}


@dataclass(frozen=True)
class Case:
    rule_id: str
    facts: dict[str, Any]
    target: str
    verdict: Verdict
    status: DecisionStatus | None = None
    pathway: Pathway | None = None
    extra: dict[str, Any] = field(default_factory=dict)


CASES = [
    Case(
        "REG-001",
        {**UP_INTRA, "state": "Atlantis", "annual_turnover": 1_000_000},
        "GST_REGISTRATION",
        Verdict.UNRESOLVED,
        DecisionStatus.HUMAN_REVIEW,
        Pathway.HUMAN_REVIEW,
    ),
    Case(
        "REG-010",
        {**UP_INTRA, "annual_turnover": 4_100_000},
        "GST_REGISTRATION",
        Verdict.APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.REGULAR_REGISTRATION,
    ),
    Case(
        "REG-011",
        {**UP_INTRA, "annual_turnover": 4_000_000},
        "GST_REGISTRATION",
        Verdict.NOT_APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.NOT_REQUIRED,
    ),
    Case(
        "REG-020",
        {**MACHINE_INTER, "annual_turnover": 300_000},
        "GST_REGISTRATION",
        Verdict.APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.REGULAR_REGISTRATION,
    ),
    Case(
        "REG-030",
        {"state": "Uttar Pradesh", "supply_category": "services", "annual_turnover": 2_500_000},
        "GST_REGISTRATION",
        Verdict.APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.REGULAR_REGISTRATION,
    ),
    Case(
        "REG-031",
        {"state": "Uttar Pradesh", "supply_category": "services", "annual_turnover": 1_500_000},
        "GST_REGISTRATION",
        Verdict.NOT_APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.NOT_REQUIRED,
    ),
    Case(
        "REG-040",
        {
            "state": "Uttar Pradesh",
            "supply_category": "mixed",
            "inter_state_sales": False,
            "annual_turnover": 3_000_000,
            "product_category": "brass artware",
        },
        "GST_REGISTRATION",
        Verdict.APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.REGULAR_REGISTRATION,
    ),
    Case(
        "REG-041",
        {
            "state": "Uttar Pradesh",
            "supply_category": "mixed",
            "inter_state_sales": False,
            "annual_turnover": 1_500_000,
        },
        "GST_REGISTRATION",
        Verdict.NOT_APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.NOT_REQUIRED,
    ),
    Case(
        "REG-050",
        {
            "state": "Uttar Pradesh",
            "supply_category": "job_work",
            "inter_state_sales": False,
            "annual_turnover": 1_500_000,
        },
        "GST_REGISTRATION",
        Verdict.NOT_APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.NOT_REQUIRED,
    ),
    Case(
        "REG-050",
        {
            "state": "Jharkhand",
            "supply_category": "job_work",
            "inter_state_sales": True,
            "annual_turnover": 1_200_000,
        },
        "GST_REGISTRATION",
        Verdict.NOT_APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.NOT_REQUIRED,
    ),
    Case(
        "REG-051",
        {
            "state": "Haryana",
            "supply_category": "job_work",
            "inter_state_sales": False,
            "annual_turnover": 3_400_000,
        },
        "GST_REGISTRATION",
        Verdict.APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.REGULAR_REGISTRATION,
    ),
    Case(
        "REG-051",
        {
            "state": "Tripura",
            "supply_category": "job_work",
            "inter_state_sales": True,
            "annual_turnover": 1_500_000,
        },
        "GST_REGISTRATION",
        Verdict.APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.REGULAR_REGISTRATION,
    ),
    Case(
        "REG-051",
        {
            "state": "Uttar Pradesh",
            "supply_category": "job_work",
            "inter_state_sales": False,
            "annual_turnover": 5_000_000,
        },
        "GST_REGISTRATION",
        Verdict.APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.REGULAR_REGISTRATION,
    ),
    Case(
        "HC-010",
        {**HANDICRAFT, "annual_turnover": 2_500_000},
        "GST_REGISTRATION",
        Verdict.APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.REGULAR_REGISTRATION,
    ),
    Case(
        "HC-020",
        {**HANDICRAFT, "ecommerce_sales": False, "annual_turnover": 1_500_000},
        "GST_REGISTRATION",
        Verdict.CONDITIONAL,
        DecisionStatus.DETERMINED,
        Pathway.HANDICRAFT_EXEMPTION,
    ),
    Case(
        "HC-R01",
        {**HANDICRAFT, "ecommerce_sales": False, "annual_turnover": 1_500_000},
        "PAN_HOLDING",
        Verdict.APPLICABLE,
    ),
    Case(
        "HC-R02",
        {**HANDICRAFT, "ecommerce_sales": False, "annual_turnover": 1_500_000},
        "EWAY_BILL",
        Verdict.APPLICABLE,
    ),
    Case(
        "ECO-010",
        {**UP_GOODS, "ecommerce_sales": True, "inter_state_sales": False, "annual_turnover": 1_500_000},
        "GST_REGISTRATION",
        Verdict.CONDITIONAL,
        DecisionStatus.DETERMINED,
        Pathway.ECOMMERCE_ENROLMENT,
    ),
    Case(
        "ECO-011",
        {
            **UP_GOODS,
            "ecommerce_sales": True,
            "inter_state_sales": False,
            "annual_turnover": 5_000_000,
            "product_category": "brass artware",
        },
        "GST_REGISTRATION",
        Verdict.APPLICABLE,
        DecisionStatus.DETERMINED,
        Pathway.REGULAR_REGISTRATION,
    ),
    Case(
        "ECO-R01",
        {**UP_GOODS, "ecommerce_sales": True, "inter_state_sales": False, "annual_turnover": 1_500_000},
        "ECO_ENROLMENT_CONDITIONS",
        Verdict.APPLICABLE,
    ),
    Case("COMP-001", {**MACHINE_INTER, "annual_turnover": 3_000_000}, "COMPOSITION", Verdict.NOT_APPLICABLE),
    Case("COMP-002", {**UP_REGULAR, "annual_turnover": 20_000_000}, "COMPOSITION", Verdict.NOT_APPLICABLE),
    Case("COMP-003", {**UP_REGULAR, "product_category": "pan masala"}, "COMPOSITION", Verdict.NOT_APPLICABLE),
    Case(
        "COMP-004",
        {
            "state": "Uttar Pradesh",
            "supply_category": "services",
            "annual_turnover": 2_500_000,
            "inter_state_sales": False,
            "product_category": "polishing services",
        },
        "COMPOSITION",
        Verdict.CONDITIONAL,
    ),
    Case(
        "COMP-005",
        {
            "state": "Uttar Pradesh",
            "supply_category": "mixed",
            "inter_state_sales": False,
            "annual_turnover": 3_000_000,
            "product_category": "brass artware",
        },
        "COMPOSITION",
        Verdict.CONDITIONAL,
    ),
    Case("COMP-010", UP_REGULAR, "COMPOSITION", Verdict.APPLICABLE),
    Case("R14A-001", {**UP_REGULAR, "registrations_same_pan_in_state": 1}, "RULE_14A", Verdict.NOT_APPLICABLE),
    Case(
        "R14A-002",
        {**UP_REGULAR, "registrations_same_pan_in_state": 0, "b2b_monthly_output_tax": 300_000},
        "RULE_14A",
        Verdict.NOT_APPLICABLE,
    ),
    Case(
        "R14A-010",
        {**UP_REGULAR, "registrations_same_pan_in_state": 0, "b2b_monthly_output_tax": 100_000},
        "RULE_14A",
        Verdict.APPLICABLE,
    ),
    Case("R14A-011", {**UP_REGULAR, "registrations_same_pan_in_state": 0}, "RULE_14A", Verdict.APPLICABLE),
    Case("AUTH-001", {**UP_REGULAR, "pan_available": True}, "PAN_FOR_REGISTRATION", Verdict.APPLICABLE),
    Case("AUTH-002", {**UP_REGULAR, "pan_available": False}, "PAN_FOR_REGISTRATION", Verdict.CONDITIONAL),
    Case("AUTH-003", UP_REGULAR, "PAN_FOR_REGISTRATION", Verdict.CONDITIONAL),
    Case("AUTH-010", {**UP_REGULAR, "aadhaar_available": False}, "AADHAAR_AUTHENTICATION", Verdict.APPLICABLE),
    Case(
        "AUTH-011",
        {**UP_REGULAR, "aadhaar_available": True, "aadhaar_mobile_linked": False},
        "AADHAAR_AUTHENTICATION",
        Verdict.APPLICABLE,
    ),
    Case(
        "AUTH-012",
        {**UP_REGULAR, "aadhaar_available": True, "aadhaar_mobile_linked": True},
        "AADHAAR_AUTHENTICATION",
        Verdict.APPLICABLE,
    ),
    Case("AUTH-013", UP_REGULAR, "AADHAAR_AUTHENTICATION", Verdict.CONDITIONAL),
    Case(
        "UNR-R001",
        {**HANDICRAFT, "ecommerce_sales": True, "annual_turnover": 1_000_000},
        "GST_REGISTRATION",
        Verdict.UNRESOLVED,
        DecisionStatus.HUMAN_REVIEW,
        Pathway.HUMAN_REVIEW,
        {"case": "UNR-001"},
    ),
    Case(
        "UNR-R002",
        {
            **UP_GOODS,
            "inter_state_sales": True,
            "hsn_code": "741980",
            "handmade_percentage": 60,
            "annual_turnover": 1_000_000,
        },
        "GST_REGISTRATION",
        Verdict.UNRESOLVED,
        DecisionStatus.HUMAN_REVIEW,
        Pathway.HUMAN_REVIEW,
        {"case": "UNR-002"},
    ),
    Case(
        "UNR-R004",
        {"state": "Uttar Pradesh", "supply_category": "mixed", "inter_state_sales": True, "annual_turnover": 1_000_000},
        "GST_REGISTRATION",
        Verdict.UNRESOLVED,
        DecisionStatus.HUMAN_REVIEW,
        Pathway.HUMAN_REVIEW,
        {"case": "UNR-004"},
    ),
]


@pytest.mark.parametrize("case", CASES, ids=[case.rule_id for case in CASES])
def test_rule_fires_with_expected_verdict(case: Case) -> None:
    decision = decide(case.facts)
    result = result_for(decision, case.target)
    assert case.rule_id in result.rule_ids
    assert result.verdict is case.verdict
    assert result.citations, "every verdict must carry a citation"
    for citation in result.citations:
        assert citation.source_url.startswith("https://")
    if case.status is not None:
        assert decision.status is case.status
    if case.pathway is not None:
        assert decision.pathway is case.pathway
    if "case" in case.extra:
        assert [c.id for c in decision.unresolved_cases] == [case.extra["case"]]
        assert decision.escalation_required


def test_every_yaml_rule_has_a_case(rulebook) -> None:
    covered = {case.rule_id for case in CASES}
    assert covered == {rule.id for rule in rulebook.rules}
