from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.documents.models import DocumentType
from app.domain.catalog import FactName
from app.domain.decision import Citation, GSTDecision, Verdict
from app.domain.facts import FactSheet, FactStatus

DEFAULT_CHECKLIST_PATH = Path(__file__).resolve().parents[2] / "rules" / "documents" / "registration_documents.yaml"

Need = Literal["required", "keep_ready", "later", "optional", "not_uploaded"]
ItemStatus = Literal["ready", "check", "missing", "keep_ready", "later", "optional", "not_uploaded"]
Context = Literal["needed", "maybe", "not_needed"]


class ChecklistItemDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    need: Need
    accepts: list[DocumentType] = Field(default_factory=list)
    detail: str
    when: dict[FactName, list[str] | None] = Field(default_factory=dict)
    citation: Citation | None = None


class ChecklistDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    last_reviewed: date
    constitution: str
    description: str
    sources: dict[str, Any] = Field(default_factory=dict)
    items: list[ChecklistItemDefinition]


class UploadedDocument(BaseModel):
    id: str
    document_type: DocumentType
    status: Literal["read", "needs_review", "unreadable"]


class ChecklistItem(BaseModel):
    id: str
    title: str
    detail: str
    need: Need
    status: ItemStatus
    accepts: list[DocumentType]
    document_ids: list[str] = Field(default_factory=list)
    citation: Citation | None = None


class DocumentChecklist(BaseModel):
    version: str
    constitution: str
    context: Context
    items: list[ChecklistItem]


def load_checklist(path: Path | str = DEFAULT_CHECKLIST_PATH) -> ChecklistDefinition:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    definition = ChecklistDefinition.model_validate(data)
    ids = [item.id for item in definition.items]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate checklist item ids")
    return definition


class ChecklistEvaluator:
    def __init__(self, definition: ChecklistDefinition) -> None:
        self.definition = definition

    def evaluate(
        self, sheet: FactSheet, decision: GSTDecision, documents: Sequence[UploadedDocument]
    ) -> DocumentChecklist:
        items = [
            self._item(definition, documents)
            for definition in self.definition.items
            if self._applies(definition, sheet)
        ]
        return DocumentChecklist(
            version=self.definition.version,
            constitution=self.definition.constitution,
            context=_context(decision),
            items=items,
        )

    @staticmethod
    def _applies(definition: ChecklistItemDefinition, sheet: FactSheet) -> bool:
        for fact, allowed in definition.when.items():
            known = sheet.status(fact) is FactStatus.CONFIRMED
            value = sheet.value(fact) if known else None
            if allowed is None:
                if value is not None:
                    return False
            elif value not in allowed:
                return False
        return True

    @staticmethod
    def _item(definition: ChecklistItemDefinition, documents: Sequence[UploadedDocument]) -> ChecklistItem:
        matching = [
            document
            for document in documents
            if document.document_type in definition.accepts and document.status != "unreadable"
        ]
        if any(document.status == "read" for document in matching):
            status: ItemStatus = "ready"
        elif matching:
            status = "check"
        elif definition.need == "required":
            status = "missing"
        else:
            status = definition.need
        return ChecklistItem(
            id=definition.id,
            title=definition.title,
            detail=definition.detail,
            need=definition.need,
            status=status,
            accepts=list(definition.accepts),
            document_ids=[document.id for document in matching],
            citation=definition.citation,
        )


def _context(decision: GSTDecision) -> Context:
    verdict = decision.registration.verdict
    if verdict is Verdict.APPLICABLE:
        return "needed"
    if verdict is Verdict.NOT_APPLICABLE:
        return "not_needed"
    return "maybe"
