from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from app.domain.decision import GSTDecision, RequirementResult
from app.domain.facts import FactSheet
from app.engine import evaluate_gst_pathway, get_rulebook
from app.engine.rulebook import Rulebook

AS_OF = date(2026, 12, 20)


@pytest.fixture(scope="session")
def rulebook() -> Rulebook:
    return get_rulebook()


def decide(facts: FactSheet | dict[str, Any], as_of: date = AS_OF) -> GSTDecision:
    sheet = facts if isinstance(facts, FactSheet) else FactSheet.from_values(**facts)
    return evaluate_gst_pathway(sheet, as_of=as_of)


def result_for(decision: GSTDecision, identifier: str) -> RequirementResult:
    for result in [decision.registration, *decision.options, *decision.requirements]:
        if result.id == identifier:
            return result
    raise AssertionError(f"No result {identifier} in decision")
