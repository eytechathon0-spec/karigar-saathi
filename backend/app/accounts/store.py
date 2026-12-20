from __future__ import annotations

import threading
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime
from typing import Protocol

from app.accounts.records import AssessmentRecord, NotificationRecord, PolicyRunRecord, UserRecord


class AccountStore(Protocol):
    def add_user(self, user: UserRecord) -> None: ...
    def user_by_phone(self, phone: str) -> UserRecord | None: ...
    def user_by_id(self, user_id: str) -> UserRecord | None: ...
    def update_user(self, user: UserRecord) -> None: ...
    def delete_user(self, user_id: str) -> None: ...
    def save_assessment(self, assessment: AssessmentRecord) -> AssessmentRecord: ...
    def assessments_for(self, user_id: str) -> list[AssessmentRecord]: ...
    def assessment(self, assessment_id: str) -> AssessmentRecord | None: ...
    def delete_assessment(self, assessment_id: str) -> None: ...
    def all_assessments(self) -> Iterable[AssessmentRecord]: ...
    def update_decision(self, assessment_id: str, decision: dict, ruleset_version: str, now: datetime) -> None: ...
    def add_notification(self, notification: NotificationRecord) -> None: ...
    def notifications_for(self, user_id: str, limit: int) -> list[NotificationRecord]: ...
    def mark_read(self, user_id: str, ids: list[str] | None, now: datetime) -> int: ...
    def last_rulebook_run(self) -> PolicyRunRecord | None: ...
    def add_policy_run(self, run: PolicyRunRecord) -> None: ...


class InMemoryAccountStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._users: dict[str, UserRecord] = {}
        self._assessments: dict[str, AssessmentRecord] = {}
        self._notifications: dict[str, NotificationRecord] = {}
        self._runs: list[PolicyRunRecord] = []

    def add_user(self, user: UserRecord) -> None:
        with self._lock:
            self._users[user.id] = replace(user)

    def user_by_phone(self, phone: str) -> UserRecord | None:
        with self._lock:
            found = next((u for u in self._users.values() if u.phone == phone), None)
            return replace(found) if found else None

    def user_by_id(self, user_id: str) -> UserRecord | None:
        with self._lock:
            found = self._users.get(user_id)
            return replace(found) if found else None

    def update_user(self, user: UserRecord) -> None:
        with self._lock:
            self._users[user.id] = replace(user)

    def delete_user(self, user_id: str) -> None:
        with self._lock:
            self._users.pop(user_id, None)
            for key in [k for k, a in self._assessments.items() if a.user_id == user_id]:
                del self._assessments[key]
            for key in [k for k, n in self._notifications.items() if n.user_id == user_id]:
                del self._notifications[key]

    def save_assessment(self, assessment: AssessmentRecord) -> AssessmentRecord:
        with self._lock:
            existing = self._assessments.get(assessment.id) or next(
                (
                    a
                    for a in self._assessments.values()
                    if a.user_id == assessment.user_id and a.conversation_id == assessment.conversation_id
                ),
                None,
            )
            if existing is not None and existing.user_id != assessment.user_id:
                existing = None
            stored = (
                replace(assessment, id=existing.id, created_at=existing.created_at) if existing else replace(assessment)
            )
            self._assessments[stored.id] = stored
            return replace(stored)

    def assessments_for(self, user_id: str) -> list[AssessmentRecord]:
        with self._lock:
            found = [replace(a) for a in self._assessments.values() if a.user_id == user_id]
        return sorted(found, key=lambda a: a.updated_at, reverse=True)

    def assessment(self, assessment_id: str) -> AssessmentRecord | None:
        with self._lock:
            found = self._assessments.get(assessment_id)
            return replace(found) if found else None

    def delete_assessment(self, assessment_id: str) -> None:
        with self._lock:
            self._assessments.pop(assessment_id, None)
            for notification in self._notifications.values():
                if notification.assessment_id == assessment_id:
                    notification.assessment_id = None

    def all_assessments(self) -> Iterable[AssessmentRecord]:
        with self._lock:
            return [replace(a) for a in self._assessments.values()]

    def update_decision(self, assessment_id: str, decision: dict, ruleset_version: str, now: datetime) -> None:
        with self._lock:
            current = self._assessments.get(assessment_id)
            if current is not None:
                self._assessments[assessment_id] = replace(
                    current, decision=decision, ruleset_version=ruleset_version, updated_at=now
                )

    def add_notification(self, notification: NotificationRecord) -> None:
        with self._lock:
            self._notifications[notification.id] = replace(notification)

    def notifications_for(self, user_id: str, limit: int) -> list[NotificationRecord]:
        with self._lock:
            found = [replace(n) for n in self._notifications.values() if n.user_id == user_id]
        return sorted(found, key=lambda n: n.created_at, reverse=True)[:limit]

    def mark_read(self, user_id: str, ids: list[str] | None, now: datetime) -> int:
        count = 0
        with self._lock:
            for notification in self._notifications.values():
                if notification.user_id != user_id or notification.read_at is not None:
                    continue
                if ids is None or notification.id in ids:
                    notification.read_at = now
                    count += 1
        return count

    def last_rulebook_run(self) -> PolicyRunRecord | None:
        with self._lock:
            runs = [r for r in self._runs if r.source == "rulebook"]
            return replace(runs[-1]) if runs else None

    def add_policy_run(self, run: PolicyRunRecord) -> None:
        with self._lock:
            self._runs.append(replace(run))
