from __future__ import annotations

import pytest

from app.domain.catalog import FactValidationError
from app.domain.decision import DecisionStatus
from app.schemas.gst import EvaluateRequest, ObservationInput
from app.services.gst_service import build_fact_sheet, evaluate_observations, summarize_rulebook
from tests.conftest import AS_OF


def test_request_example_evaluates(rulebook) -> None:
    example = EvaluateRequest.model_json_schema()["examples"][0]
    request = EvaluateRequest.model_validate(example)
    decision = evaluate_observations(request.observations, rulebook, AS_OF)
    assert decision.status is DecisionStatus.DETERMINED
    assert decision.pathway.value == "HANDICRAFT_EXEMPTION"


def test_observations_preserve_order_for_conflicts(rulebook) -> None:
    observations = [
        ObservationInput(fact="annual_turnover", value=1_500_000, source_type="spoken"),
        ObservationInput(fact="annual_turnover", value=3_200_000, source_type="document", source_reference="sales.png"),
    ]
    sheet = build_fact_sheet(observations)
    assert sheet.status("annual_turnover").value == "conflicting"


def test_invalid_value_raises_fact_validation_error() -> None:
    with pytest.raises(FactValidationError):
        build_fact_sheet([ObservationInput(fact="handmade_percentage", value=150)])


def test_unknown_fact_rejected_by_schema() -> None:
    with pytest.raises(ValueError):
        ObservationInput(fact="favourite_colour", value="blue")


def test_rulebook_summary_lists_every_rule(rulebook) -> None:
    summary = summarize_rulebook(rulebook)
    assert {r.id for r in summary.rules} == {r.id for r in rulebook.rules}
    assert {c.id for c in summary.unresolved_cases} >= {"UNR-001", "UNR-002", "UNR-004"}
