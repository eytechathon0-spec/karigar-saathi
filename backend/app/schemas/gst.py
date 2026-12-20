from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.catalog import FactName
from app.domain.decision import Citation
from app.domain.facts import SourceType


class ObservationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact: FactName
    value: Any = None
    source_type: SourceType = SourceType.TYPED
    original_statement: str | None = Field(default=None, max_length=2000)
    source_reference: str | None = Field(default=None, max_length=300)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    candidates: list[Any] = Field(default_factory=list, max_length=10)
    declared_unknown: bool = False


class EvaluateRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "observations": [
                        {"fact": "state", "value": "Uttar Pradesh", "source_type": "spoken"},
                        {"fact": "supply_category", "value": "goods", "source_type": "spoken"},
                        {"fact": "hsn_code", "value": "741980", "source_type": "typed"},
                        {"fact": "manufacturing_method", "value": "handmade", "source_type": "spoken"},
                        {"fact": "inter_state_sales", "value": True, "source_type": "spoken"},
                        {"fact": "ecommerce_sales", "value": False, "source_type": "spoken"},
                        {"fact": "annual_turnover", "value": 1500000, "source_type": "spoken"},
                    ]
                }
            ]
        },
    )

    observations: list[ObservationInput] = Field(default_factory=list, max_length=500)
    as_of: date | None = None


class RuleSummary(BaseModel):
    id: str
    name: str
    kind: str
    target: str
    priority: int
    status: str
    ca_verification_required: bool
    threshold: str | None
    effective_from: date
    effective_to: date | None
    source_file: str
    citation: Citation


class UnresolvedCaseSummary(BaseModel):
    id: str
    title: str
    description: str
    questions_for_ca: list[str]


class RulebookSummary(BaseModel):
    version: str
    declared_versions: dict[str, str]
    rules: list[RuleSummary]
    unresolved_cases: list[UnresolvedCaseSummary]


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    ruleset_version: str
    rules_loaded: int
    database: str
    integrations: dict[str, bool]


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
