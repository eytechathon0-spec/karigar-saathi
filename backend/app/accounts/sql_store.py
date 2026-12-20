from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, create_engine, delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.accounts.records import AssessmentRecord, NotificationRecord, PolicyRunRecord, UserRecord
from app.db.models import AssessmentSession, Base, GSTDecisionRecord, Notification, PolicyRun, User

SAVED = "saved"


def build_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, pool_recycle=1800)


def _aware(value: datetime | None) -> datetime | None:
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=UTC)


def _user(row: User) -> UserRecord:
    return UserRecord(
        id=row.id,
        name=row.name,
        phone=row.phone or "",
        pin_hash=row.pin_hash or "",
        preferred_language=row.preferred_language,
        created_at=_aware(row.created_at),
        consent_at=_aware(row.consent_at),
        consent_version=row.consent_version or "",
        last_login_at=_aware(row.last_login_at),
        failed_attempts=row.failed_attempts,
        locked_until=_aware(row.locked_until),
    )


def _decision_row(session_id: str, decision: dict[str, Any], ruleset_version: str, now: datetime) -> GSTDecisionRecord:
    registration = decision.get("registration") or {}
    return GSTDecisionRecord(
        session_id=session_id,
        status=str(decision.get("status")),
        pathway=decision.get("pathway"),
        verdict=str(registration.get("verdict", "UNRESOLVED")),
        matched_rules=list(decision.get("matched_rule_ids") or []),
        citations=list(decision.get("citations") or []),
        decision=decision,
        ruleset_version=ruleset_version[:32],
        created_at=now,
    )


class SqlAccountStore:
    def __init__(self, engine: Engine, *, create_tables: bool = False) -> None:
        self._engine = engine
        self._factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        if create_tables:
            Base.metadata.create_all(engine)

    @contextmanager
    def _session(self) -> Iterator[Session]:
        session = self._factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def add_user(self, user: UserRecord) -> None:
        with self._session() as db:
            db.add(
                User(
                    id=user.id,
                    name=user.name,
                    phone=user.phone,
                    pin_hash=user.pin_hash,
                    preferred_language=user.preferred_language,
                    created_at=user.created_at,
                    consent_at=user.consent_at,
                    consent_version=user.consent_version,
                    last_login_at=user.last_login_at,
                    failed_attempts=user.failed_attempts,
                    locked_until=user.locked_until,
                )
            )

    def user_by_phone(self, phone: str) -> UserRecord | None:
        with self._session() as db:
            row = db.scalars(select(User).where(User.phone == phone)).first()
            return _user(row) if row else None

    def user_by_id(self, user_id: str) -> UserRecord | None:
        with self._session() as db:
            row = db.get(User, user_id)
            return _user(row) if row else None

    def update_user(self, user: UserRecord) -> None:
        with self._session() as db:
            db.execute(
                update(User)
                .where(User.id == user.id)
                .values(
                    name=user.name,
                    preferred_language=user.preferred_language,
                    last_login_at=user.last_login_at,
                    failed_attempts=user.failed_attempts,
                    locked_until=user.locked_until,
                    pin_hash=user.pin_hash,
                )
            )

    def delete_user(self, user_id: str) -> None:
        with self._session() as db:
            for session in db.scalars(select(AssessmentSession).where(AssessmentSession.user_id == user_id)).all():
                db.delete(session)
            db.flush()
            db.execute(delete(Notification).where(Notification.user_id == user_id))
            user = db.get(User, user_id)
            if user is not None:
                db.delete(user)

    def _record(self, db: Session, row: AssessmentSession) -> AssessmentRecord:
        latest = db.scalars(
            select(GSTDecisionRecord)
            .where(GSTDecisionRecord.session_id == row.id)
            .order_by(GSTDecisionRecord.created_at.desc())
            .limit(1)
        ).first()
        return AssessmentRecord(
            id=row.id,
            user_id=row.user_id or "",
            conversation_id=row.conversation_id or "",
            title=row.title or "",
            facts=row.facts_snapshot or {},
            decision=latest.decision if latest else {},
            ruleset_version=row.ruleset_version or "",
            created_at=_aware(row.created_at),
            updated_at=_aware(row.updated_at),
        )

    def save_assessment(self, assessment: AssessmentRecord) -> AssessmentRecord:
        with self._session() as db:
            row = db.get(AssessmentSession, assessment.id)
            if row is not None and (row.user_id != assessment.user_id or row.session_status != SAVED):
                row = None
            if row is None:
                row = db.scalars(
                    select(AssessmentSession).where(
                        AssessmentSession.user_id == assessment.user_id,
                        AssessmentSession.conversation_id == assessment.conversation_id,
                        AssessmentSession.session_status == SAVED,
                    )
                ).first()
            if row is None:
                row = AssessmentSession(
                    id=assessment.id,
                    user_id=assessment.user_id,
                    conversation_id=assessment.conversation_id,
                    session_status=SAVED,
                    created_at=assessment.created_at,
                )
                db.add(row)
            row.conversation_id = assessment.conversation_id
            row.title = assessment.title
            row.facts_snapshot = assessment.facts
            row.current_pathway = assessment.pathway
            row.ruleset_version = assessment.ruleset_version
            row.updated_at = assessment.updated_at
            db.flush()
            db.add(_decision_row(row.id, assessment.decision, assessment.ruleset_version, assessment.updated_at))
            db.flush()
            return self._record(db, row)

    def assessments_for(self, user_id: str) -> list[AssessmentRecord]:
        with self._session() as db:
            rows = db.scalars(
                select(AssessmentSession)
                .where(AssessmentSession.user_id == user_id, AssessmentSession.session_status == SAVED)
                .order_by(AssessmentSession.updated_at.desc())
            ).all()
            return [self._record(db, row) for row in rows]

    def assessment(self, assessment_id: str) -> AssessmentRecord | None:
        with self._session() as db:
            row = db.get(AssessmentSession, assessment_id)
            if row is None or row.session_status != SAVED:
                return None
            return self._record(db, row)

    def delete_assessment(self, assessment_id: str) -> None:
        with self._session() as db:
            row = db.get(AssessmentSession, assessment_id)
            if row is not None:
                db.execute(update(Notification).where(Notification.session_id == assessment_id).values(session_id=None))
                db.delete(row)

    def all_assessments(self) -> Iterable[AssessmentRecord]:
        with self._session() as db:
            rows = db.scalars(select(AssessmentSession).where(AssessmentSession.session_status == SAVED)).all()
            return [self._record(db, row) for row in rows]

    def update_decision(self, assessment_id: str, decision: dict, ruleset_version: str, now: datetime) -> None:
        with self._session() as db:
            row = db.get(AssessmentSession, assessment_id)
            if row is None:
                return
            row.current_pathway = decision.get("pathway")
            row.ruleset_version = ruleset_version
            row.updated_at = now
            db.add(_decision_row(row.id, decision, ruleset_version, now))

    def add_notification(self, notification: NotificationRecord) -> None:
        with self._session() as db:
            db.add(
                Notification(
                    id=notification.id,
                    user_id=notification.user_id,
                    session_id=notification.assessment_id,
                    kind=notification.kind,
                    demo=notification.demo,
                    payload=notification.payload,
                    created_at=notification.created_at,
                    read_at=notification.read_at,
                )
            )

    def notifications_for(self, user_id: str, limit: int) -> list[NotificationRecord]:
        with self._session() as db:
            rows = db.scalars(
                select(Notification)
                .where(Notification.user_id == user_id)
                .order_by(Notification.created_at.desc())
                .limit(limit)
            ).all()
            return [
                NotificationRecord(
                    id=row.id,
                    user_id=row.user_id,
                    kind=row.kind,
                    demo=row.demo,
                    payload=row.payload,
                    created_at=_aware(row.created_at),
                    assessment_id=row.session_id,
                    read_at=_aware(row.read_at),
                )
                for row in rows
            ]

    def mark_read(self, user_id: str, ids: list[str] | None, now: datetime) -> int:
        with self._session() as db:
            statement = update(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None))
            if ids is not None:
                statement = statement.where(Notification.id.in_(ids))
            result = db.execute(statement.values(read_at=now))
            return int(result.rowcount or 0)

    def last_rulebook_run(self) -> PolicyRunRecord | None:
        with self._session() as db:
            row = db.scalars(
                select(PolicyRun).where(PolicyRun.source == "rulebook").order_by(PolicyRun.created_at.desc()).limit(1)
            ).first()
            if row is None:
                return None
            return PolicyRunRecord(
                id=row.id,
                source=row.source,
                scenario=row.scenario,
                ruleset_before=row.ruleset_before,
                ruleset_after=row.ruleset_after,
                assessments_checked=row.assessments_checked,
                notifications_created=row.notifications_created,
                created_at=_aware(row.created_at),
            )

    def add_policy_run(self, run: PolicyRunRecord) -> None:
        with self._session() as db:
            db.add(
                PolicyRun(
                    id=run.id,
                    source=run.source,
                    scenario=run.scenario,
                    ruleset_before=run.ruleset_before,
                    ruleset_after=run.ruleset_after,
                    assessments_checked=run.assessments_checked,
                    notifications_created=run.notifications_created,
                    created_at=run.created_at,
                )
            )
