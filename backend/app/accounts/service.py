from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from app.accounts.errors import AccountError
from app.accounts.records import AssessmentRecord, NotificationRecord, UserRecord
from app.accounts.security import TokenSigner, hash_pin, mask_phone, normalize_phone, validate_pin, verify_pin
from app.accounts.store import AccountStore
from app.core.errors import NotFoundError
from app.domain.facts import FactSheet
from app.services.conversation_service import ConversationService

CONSENT_VERSION = "2026-12"
MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION = timedelta(minutes=15)
NOTIFICATION_LIMIT = 50
LANGUAGES = frozenset({"en", "hi", "hi-Latn", "ur", "bn", "mr", "gu", "ta", "te"})


@dataclass(frozen=True)
class AuthResult:
    token: str
    expires_at: datetime
    user: UserRecord


class AccountService:
    def __init__(
        self,
        store: AccountStore,
        signer: TokenSigner,
        conversations: ConversationService,
        clock: Callable[[], datetime],
    ) -> None:
        self.store = store
        self.signer = signer
        self.conversations = conversations
        self._clock = clock

    def _language(self, language: str) -> str:
        return language if language in LANGUAGES else "hi"

    def register(self, phone: str, pin: str, name: str, language: str, consent: bool) -> AuthResult:
        if not consent:
            raise AccountError("consent_required", "Please agree to store your business facts.")
        normalized = normalize_phone(phone)
        validate_pin(pin)
        if self.store.user_by_phone(normalized) is not None:
            raise AccountError("phone_taken", "An account with this mobile number already exists. Please sign in.")
        now = self._clock()
        user = UserRecord(
            name=" ".join(name.split())[:100] or "Karigar",
            phone=normalized,
            pin_hash=hash_pin(pin),
            preferred_language=self._language(language),
            created_at=now,
            consent_at=now,
            consent_version=CONSENT_VERSION,
            last_login_at=now,
        )
        self.store.add_user(user)
        token, expires = self.signer.issue(user.id, now)
        return AuthResult(token, expires, user)

    def login(self, phone: str, pin: str) -> AuthResult:
        normalized = normalize_phone(phone)
        now = self._clock()
        user = self.store.user_by_phone(normalized)
        if user is None:
            raise AccountError("bad_credentials", "The mobile number or PIN is wrong.")
        if user.locked_until is not None and user.locked_until > now:
            raise AccountError("account_locked", "Too many wrong PINs. Please try again in 15 minutes.")
        if not verify_pin(pin, user.pin_hash):
            attempts = user.failed_attempts + 1
            locked = now + LOCK_DURATION if attempts >= MAX_FAILED_ATTEMPTS else None
            self.store.update_user(
                replace(user, failed_attempts=0 if locked else attempts, locked_until=locked or user.locked_until)
            )
            if locked:
                raise AccountError("account_locked", "Too many wrong PINs. Please try again in 15 minutes.")
            raise AccountError("bad_credentials", "The mobile number or PIN is wrong.")
        user = replace(user, failed_attempts=0, locked_until=None, last_login_at=now)
        self.store.update_user(user)
        token, expires = self.signer.issue(user.id, now)
        return AuthResult(token, expires, user)

    def authenticate(self, token: str) -> UserRecord:
        user_id = self.signer.verify(token, self._clock())
        user = self.store.user_by_id(user_id)
        if user is None:
            raise AccountError("invalid_token", "Please sign in again.")
        return user

    def update_profile(self, user: UserRecord, name: str | None, language: str | None) -> UserRecord:
        updated = replace(
            user,
            name=" ".join(name.split())[:100] if name and name.strip() else user.name,
            preferred_language=self._language(language) if language else user.preferred_language,
        )
        self.store.update_user(updated)
        return updated

    def delete_account(self, user: UserRecord) -> None:
        self.store.delete_user(user.id)

    def export(self, user: UserRecord) -> dict[str, Any]:
        return {
            "account": {
                "name": user.name,
                "phone": mask_phone(user.phone),
                "preferred_language": user.preferred_language,
                "created_at": user.created_at.isoformat(),
                "consent_at": user.consent_at.isoformat() if user.consent_at else None,
                "consent_version": user.consent_version,
            },
            "assessments": [
                {
                    "id": a.id,
                    "title": a.title,
                    "saved_at": a.updated_at.isoformat(),
                    "facts": a.facts,
                    "decision": a.decision,
                }
                for a in self.store.assessments_for(user.id)
            ],
            "notifications": [
                {"id": n.id, "created_at": n.created_at.isoformat(), "payload": n.payload}
                for n in self.store.notifications_for(user.id, NOTIFICATION_LIMIT)
            ],
        }

    def save_assessment(self, user: UserRecord, conversation_id: str, title: str | None) -> AssessmentRecord:
        try:
            session = self.conversations.store.get(conversation_id)
        except NotFoundError as exc:
            raise AccountError("session_not_found", "This conversation has expired. Please start again.") from exc
        with session.lock:
            if session.decision is None:
                raise AccountError("session_not_found", "This conversation has no result yet.")
            facts = session.sheet.model_dump(mode="json")
            decision = session.decision.model_dump(mode="json")
            ruleset = session.decision.ruleset_version
        now = self._clock()
        default_title = " · ".join(
            str(v) for v in (session.sheet.value("product_category"), session.sheet.value("district")) if v
        )
        return self.store.save_assessment(
            AssessmentRecord(
                user_id=user.id,
                conversation_id=conversation_id,
                title=(title or default_title or "GST assessment").strip()[:120],
                facts=facts,
                decision=decision,
                ruleset_version=ruleset,
                created_at=now,
                updated_at=now,
            )
        )

    def assessments(self, user: UserRecord) -> list[AssessmentRecord]:
        return self.store.assessments_for(user.id)

    def assessment(self, user: UserRecord, assessment_id: str) -> AssessmentRecord:
        found = self.store.assessment(assessment_id)
        if found is None or found.user_id != user.id:
            raise AccountError("assessment_not_found", "This saved assessment was not found.")
        return found

    def delete_assessment(self, user: UserRecord, assessment_id: str) -> None:
        self.assessment(user, assessment_id)
        self.store.delete_assessment(assessment_id)

    def resume(self, user: UserRecord, assessment_id: str):
        record = self.assessment(user, assessment_id)
        view = self.conversations.start(FactSheet.model_validate(record.facts))
        self.store.save_assessment(replace(record, conversation_id=view.id))
        return view

    def notifications(self, user: UserRecord) -> list[NotificationRecord]:
        return self.store.notifications_for(user.id, NOTIFICATION_LIMIT)

    def mark_read(self, user: UserRecord, ids: list[str] | None) -> int:
        return self.store.mark_read(user.id, ids, self._clock())
