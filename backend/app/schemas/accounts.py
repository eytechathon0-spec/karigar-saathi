from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.decision import GSTDecision
from app.schemas.conversation import FactView


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(min_length=10, max_length=20)
    pin: str = Field(min_length=4, max_length=6)
    name: str = Field(min_length=1, max_length=100)
    language: str = Field(default="hi", max_length=10)
    consent: bool


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(min_length=10, max_length=20)
    pin: str = Field(min_length=4, max_length=6)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=100)
    language: str | None = Field(default=None, max_length=10)


class UserView(BaseModel):
    id: str
    name: str
    phone: str
    preferred_language: str
    created_at: datetime
    consent_at: datetime | None


class AuthResponse(BaseModel):
    token: str
    expires_at: datetime
    user: UserView


class SaveAssessmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=8, max_length=64)
    title: str | None = Field(default=None, max_length=120)


class AssessmentSummary(BaseModel):
    id: str
    title: str
    saved_at: datetime
    status: str
    pathway: str | None
    ruleset_version: str
    highlights: dict[str, Any]


class AssessmentDetail(AssessmentSummary):
    facts: list[FactView]
    decision: GSTDecision


class NotificationView(BaseModel):
    id: str
    kind: str
    demo: bool
    assessment_id: str | None
    created_at: datetime
    read_at: datetime | None
    payload: dict[str, Any]


class NotificationList(BaseModel):
    unread: int
    items: list[NotificationView]


class MarkReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[str] | None = Field(default=None, max_length=100)


class MarkReadResponse(BaseModel):
    updated: int


class ScenarioView(BaseModel):
    id: str
    title: str
    description: str
    effective_from: date
    label: Literal["DEMO DATA"] = "DEMO DATA"


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: str = Field(max_length=64)


class SimulationResult(BaseModel):
    scenario: str
    assessments_checked: int
    notifications_created: int
