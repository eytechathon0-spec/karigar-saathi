from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.catalog import FactKind, FactName
from app.domain.decision import ConflictObservation, GSTDecision
from app.domain.facts import FactStatus, SourceType
from app.schemas.documents import DocumentChecklist, DocumentView

DRAFT_NOTICE = "DRAFT ONLY – NOT SUBMITTED TO ANY GOVERNMENT PORTAL"


class InputMode(StrEnum):
    TYPED = "typed"
    SPOKEN = "spoken"


class TurnKind(StrEnum):
    MESSAGE = "message"
    ANSWER = "answer"
    EDIT = "edit"
    OBSERVATION = "observation"
    DOCUMENT = "document"


class MessageRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "text": "Main Moradabad mein peetal ka artware haath se banata hoon. Jaipur bhi bhejta hoon.",
                    "input_mode": "typed",
                }
            ]
        },
    )

    text: str = Field(min_length=1, max_length=1000)
    input_mode: InputMode = InputMode.TYPED
    language: str | None = Field(default=None, max_length=10)


class AnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact: FactName
    value: Any = None
    declared_unknown: bool = False


class FactEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Any


class CapturedFact(BaseModel):
    fact: FactName
    kind: FactKind
    method: str = "rules"
    value: Any = None
    status: FactStatus
    confidence: float | None = None
    declared_unknown: bool = False
    candidates: list[Any] = Field(default_factory=list)


class RejectedFact(BaseModel):
    fact: FactName
    reason: str


class SpeechMeta(BaseModel):
    provider: str
    model: str
    confidence: float | None = None
    latency_ms: int
    duration_seconds: float | None = None
    estimated_cost_usd: float | None = None


class UnderstandingMeta(BaseModel):
    model: str
    latency_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    error: str | None = None
    dropped: list[str] = Field(default_factory=list)


class UnderstandingStatus(BaseModel):
    llm_available: bool
    model: str | None
    mode: str
    rule_languages: list[str]


class TurnSummary(BaseModel):
    id: int
    kind: TurnKind
    input_mode: InputMode | None = None
    text: str | None = None
    speech: SpeechMeta | None = None
    understanding: UnderstandingMeta | None = None
    document_id: str | None = None
    captured: list[CapturedFact] = Field(default_factory=list)
    rejected: list[RejectedFact] = Field(default_factory=list)
    understood: bool
    at: datetime


class FactView(BaseModel):
    name: FactName
    label: str
    kind: FactKind
    choices: list[str] = Field(default_factory=list)
    core: bool
    status: FactStatus
    value: Any = None
    candidates: list[Any] = Field(default_factory=list)
    confidence: float | None = None
    source_type: SourceType | None = None
    source_reference: str | None = None
    original_statement: str | None = None
    declared_unknown: bool = False
    conflicting: list[ConflictObservation] = Field(default_factory=list)


class HsnSuggestion(BaseModel):
    hsn: str
    description: str
    rate_percent: float


class QuestionPrompt(BaseModel):
    fact: FactName
    reason: Literal["missing", "clarification", "conflict"]
    kind: FactKind
    label: str
    choices: list[str] = Field(default_factory=list)
    candidates: list[Any] = Field(default_factory=list)
    suggestion: HsnSuggestion | None = None


class SessionView(BaseModel):
    id: str
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    draft_notice: str = DRAFT_NOTICE
    facts: list[FactView]
    decision: GSTDecision
    question: QuestionPrompt | None
    turns: list[TurnSummary]
    documents: list[DocumentView] = Field(default_factory=list)
    checklist: DocumentChecklist | None = None
    application_available: bool = False


class TurnResponse(BaseModel):
    turn: TurnSummary
    session: SessionView


class DocumentUploadResponse(BaseModel):
    document: DocumentView
    session: SessionView


class SpeechStatus(BaseModel):
    available: bool
    provider: str | None
    model: str | None
    max_seconds: int
    max_bytes: int
    read_aloud_available: bool = False
    read_aloud_model: str | None = None
    read_aloud_languages: list[str] = Field(default_factory=list)
    read_aloud_unlisted: list[str] = Field(default_factory=list)


class SpeakRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=2000)
    language: str = Field(min_length=2, max_length=10)


class VoiceTurnResponse(BaseModel):
    transcript: str
    speech: SpeechMeta
    needs_confirmation: bool
    reason: Literal["low_confidence", "possible_silence"] | None = None
    result: TurnResponse | None = None


class FactCatalogEntry(BaseModel):
    name: FactName
    label: str
    kind: FactKind
    choices: list[str]
    priority: int
    core: bool


class FactCatalog(BaseModel):
    facts: list[FactCatalogEntry]
    states: list[str]
