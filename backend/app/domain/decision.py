from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.catalog import FactName
from app.domain.facts import SourceType

NO_SOURCE_MESSAGE = "Official supporting source not found. Human verification required."


class Verdict(StrEnum):
    APPLICABLE = "APPLICABLE"
    CONDITIONAL = "CONDITIONAL"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNRESOLVED = "UNRESOLVED"


class Pathway(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    HANDICRAFT_EXEMPTION = "HANDICRAFT_EXEMPTION"
    ECOMMERCE_ENROLMENT = "ECOMMERCE_ENROLMENT"
    REGULAR_REGISTRATION = "REGULAR_REGISTRATION"
    COMPOSITION_SCHEME = "COMPOSITION_SCHEME"
    RULE_14A_SIMPLIFIED = "RULE_14A_SIMPLIFIED"
    HUMAN_REVIEW = "HUMAN_REVIEW"


PATHWAY_LABELS: dict[Pathway, str] = {
    Pathway.NOT_REQUIRED: "GST registration not required under the evaluated conditions",
    Pathway.HANDICRAFT_EXEMPTION: "Handicraft exemption, subject to conditions",
    Pathway.ECOMMERCE_ENROLMENT: "E-commerce enrolment without GSTIN",
    Pathway.REGULAR_REGISTRATION: "Regular GST registration (FORM GST REG-01)",
    Pathway.COMPOSITION_SCHEME: "Composition scheme",
    Pathway.RULE_14A_SIMPLIFIED: "Rule 14A simplified registration",
    Pathway.HUMAN_REVIEW: "Human review required",
}


class DecisionStatus(StrEnum):
    DETERMINED = "DETERMINED"
    INCOMPLETE = "INCOMPLETE"
    HUMAN_REVIEW = "HUMAN_REVIEW"


class EscalationCode(StrEnum):
    FACT_CONFLICT = "FACT_CONFLICT"
    UNRESOLVED_LEGAL_CASE = "UNRESOLVED_LEGAL_CASE"
    CLASSIFICATION_UNKNOWN = "CLASSIFICATION_UNKNOWN"
    UNCERTAIN_FACT = "UNCERTAIN_FACT"
    NO_RULE_COVERS = "NO_RULE_COVERS"
    NO_AUTHORITATIVE_SOURCE = "NO_AUTHORITATIVE_SOURCE"


class Citation(BaseModel):
    model_config = ConfigDict(frozen=True)

    document_title: str
    notification: str
    clause: str
    page: int | None = None
    effective_date: date
    source_url: str
    source_kind: Literal["official", "secondary"]


class RequirementResult(BaseModel):
    id: str
    title: str
    verdict: Verdict
    explanation: str
    conditions: list[str] = Field(default_factory=list)
    rule_ids: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    facts_used: list[FactName] = Field(default_factory=list)
    effective_date: date | None = None
    ca_verification_required: bool = False


class ConflictObservation(BaseModel):
    value: Any
    source_type: SourceType
    source_reference: str | None = None
    original_statement: str | None = None


class FactConflict(BaseModel):
    fact: FactName
    observations: list[ConflictObservation]


class UnresolvedCaseResult(BaseModel):
    id: str
    title: str
    description: str
    questions_for_ca: list[str]


class EscalationReason(BaseModel):
    code: EscalationCode
    message: str
    facts: list[FactName] = Field(default_factory=list)


class OpenQuestion(BaseModel):
    fact: FactName
    reason: Literal["missing", "clarification"]
    label: str


class GSTDecision(BaseModel):
    status: DecisionStatus
    pathway: Pathway | None
    pathway_label: str | None
    registration: RequirementResult
    options: list[RequirementResult] = Field(default_factory=list)
    requirements: list[RequirementResult] = Field(default_factory=list)
    recommended_pathways: list[Pathway] = Field(default_factory=list)
    possible_pathways: list[Pathway] = Field(default_factory=list)
    open_questions: list[OpenQuestion] = Field(default_factory=list)
    next_question: FactName | None = None
    not_needed_for_pathway: list[FactName] = Field(default_factory=list)
    conflicts: list[FactConflict] = Field(default_factory=list)
    unresolved_cases: list[UnresolvedCaseResult] = Field(default_factory=list)
    escalation_required: bool = False
    escalation_reasons: list[EscalationReason] = Field(default_factory=list)
    matched_rule_ids: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    ruleset_version: str
    as_of: date
