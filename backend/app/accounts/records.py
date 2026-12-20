from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.db.ids import new_id


@dataclass
class UserRecord:
    name: str
    phone: str
    pin_hash: str
    preferred_language: str
    created_at: datetime
    consent_at: datetime
    consent_version: str
    id: str = field(default_factory=new_id)
    last_login_at: datetime | None = None
    failed_attempts: int = 0
    locked_until: datetime | None = None


@dataclass
class AssessmentRecord:
    user_id: str
    conversation_id: str
    title: str
    facts: dict[str, Any]
    decision: dict[str, Any]
    ruleset_version: str
    created_at: datetime
    updated_at: datetime
    id: str = field(default_factory=new_id)

    @property
    def status(self) -> str:
        return str(self.decision.get("status"))

    @property
    def pathway(self) -> str | None:
        return self.decision.get("pathway")


@dataclass
class NotificationRecord:
    user_id: str
    kind: str
    demo: bool
    payload: dict[str, Any]
    created_at: datetime
    assessment_id: str | None = None
    read_at: datetime | None = None
    id: str = field(default_factory=new_id)


@dataclass
class PolicyRunRecord:
    source: str
    ruleset_after: str
    created_at: datetime
    ruleset_before: str | None = None
    scenario: str | None = None
    assessments_checked: int = 0
    notifications_created: int = 0
    id: str = field(default_factory=new_id)
