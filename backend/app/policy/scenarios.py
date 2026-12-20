from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

from app.engine.rulebook import Rulebook

DEMO_NOTICE = "DEMO DATA: hypothetical change, not a real notification"


@dataclass(frozen=True)
class PolicyScenario:
    id: str
    title: str
    description: str
    threshold: str
    new_default: int
    effective_from: date


SCENARIOS: dict[str, PolicyScenario] = {
    scenario.id: scenario
    for scenario in (
        PolicyScenario(
            id="handicraft_limit_10_lakh",
            title="Handicraft inter-State limit lowered to ₹10 lakh",
            description=(
                "Hypothetical: the registration exemption for inter-State supplies of notified handicrafts "
                "falls from ₹20 lakh to ₹10 lakh of aggregate turnover."
            ),
            threshold="handicraft_inter_state",
            new_default=1_000_000,
            effective_from=date(2027, 4, 1),
        ),
        PolicyScenario(
            id="goods_limit_50_lakh",
            title="Goods registration limit raised to ₹50 lakh",
            description=(
                "Hypothetical: the registration limit for suppliers of goods within one State rises from "
                "₹40 lakh to ₹50 lakh of aggregate turnover in most States."
            ),
            threshold="goods_exclusive",
            new_default=5_000_000,
            effective_from=date(2027, 4, 1),
        ),
    )
}


def apply_scenario(rulebook: Rulebook, scenario: PolicyScenario) -> Rulebook:
    thresholds = dict(rulebook.thresholds)
    current = thresholds[scenario.threshold]
    citation = current.citation.model_copy(
        update={"notification": DEMO_NOTICE, "effective_date": scenario.effective_from, "source_kind": "secondary"}
    )
    thresholds[scenario.threshold] = current.model_copy(update={"default": scenario.new_default, "citation": citation})
    return replace(rulebook, thresholds=thresholds, version=f"{rulebook.version}+{scenario.id}")
