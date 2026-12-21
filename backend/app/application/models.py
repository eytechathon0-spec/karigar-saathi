from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.application.definition import FieldKind

Origin = Literal["you", "spoken", "conversation", "document", "earlier_answer", "suggested", "derived", "rulebook"]
FieldState = Literal["filled", "missing", "empty", "fixed", "problem"]
Availability = Literal["ready", "incomplete", "not_required", "review"]


class ApplicationOption(BaseModel):
    value: str
    label: str


class ApplicationFieldView(BaseModel):
    id: str
    section: str
    label: str
    kind: FieldKind
    required: bool
    sensitive: bool
    value: Any = None
    display: str | None = None
    origin: Origin | None = None
    state: FieldState
    problem: str | None = None
    options: list[ApplicationOption] = Field(default_factory=list)
    note: str | None = None
    source: str


class ApplicationSectionView(BaseModel):
    id: str
    title: str
    form_ref: str
    optional: bool
    fields: list[ApplicationFieldView]
    required_total: int
    required_filled: int
    complete: bool


class ApplicationSource(BaseModel):
    id: str
    title: str
    clause: str
    url: str
    kind: str


class ApplicationView(BaseModel):
    available: bool
    availability: Availability
    form: str
    version: str
    sections: list[ApplicationSectionView] = Field(default_factory=list)
    required_total: int = 0
    required_filled: int = 0
    complete: bool = False
    missing: list[str] = Field(default_factory=list)
    sources: list[ApplicationSource] = Field(default_factory=list)


class ApplicationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    values: dict[str, Any] = Field(max_length=80)
    spoken: list[str] = Field(default_factory=list, max_length=80)


class FieldProblem(BaseModel):
    field: str
    code: str
    message: str
    suggestion: str | None = None


class ApplicationUpdateResponse(BaseModel):
    application: ApplicationView
    errors: list[FieldProblem] = Field(default_factory=list)


class SpokenFieldValue(BaseModel):
    field: str
    transcript: str
    value: Any = None
    display: str | None = None
    error: FieldProblem | None = None


class HeardFieldRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    transcript: str = Field(min_length=1, max_length=300)
