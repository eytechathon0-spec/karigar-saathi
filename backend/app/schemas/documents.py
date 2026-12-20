from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.documents.checklist import DocumentChecklist
from app.documents.models import DocumentType, Severity
from app.domain.catalog import FactName

DocumentStatusValue = Literal["read", "needs_review", "unreadable"]
Quality = Literal["good", "fair", "poor"]


class DocumentField(BaseModel):
    key: str
    label: str
    value: str
    confidence: float


class DocumentFact(BaseModel):
    fact: FactName
    label: str
    value: Any
    display: str
    confidence: float
    evidence: str
    applied: bool = False


class DocumentIssue(BaseModel):
    code: str
    severity: Severity
    message: str


class DocumentView(BaseModel):
    id: str
    document_type: DocumentType
    label: str
    declared_type: DocumentType | None = None
    file_name: str | None = None
    file_format: str
    pages: int
    reader: str
    read_confidence: float
    quality: Quality
    status: DocumentStatusValue
    fields: list[DocumentField] = Field(default_factory=list)
    facts: list[DocumentFact] = Field(default_factory=list)
    issues: list[DocumentIssue] = Field(default_factory=list)
    latency_ms: int
    uploaded_at: datetime
    stored: bool = False


class ApplyDocumentRequest(BaseModel):
    facts: list[FactName] | None = Field(default=None, max_length=20)


class DocumentReadStatus(BaseModel):
    available: bool
    reader: str
    languages: list[str]
    max_bytes: int
    max_pages: int
    per_session: int
    accepted: list[str]
    checklist_version: str


__all__ = [
    "ApplyDocumentRequest",
    "DocumentChecklist",
    "DocumentFact",
    "DocumentField",
    "DocumentIssue",
    "DocumentReadStatus",
    "DocumentView",
]
