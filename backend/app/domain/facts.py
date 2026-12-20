from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.catalog import FactKind, FactName, FactValidationError, fact_spec


class FactStatus(StrEnum):
    CONFIRMED = "confirmed"
    PENDING = "pending"
    UNCERTAIN = "uncertain"
    CONFLICTING = "conflicting"


class SourceType(StrEnum):
    SPOKEN = "spoken"
    TYPED = "typed"
    DOCUMENT = "document"
    MANUAL_EDIT = "manual_edit"
    SEED = "seed"


_CONVERSATION_SOURCES = frozenset({SourceType.SPOKEN, SourceType.TYPED, SourceType.SEED})

DEFAULT_MONEY_TOLERANCE = 0.10
DEFAULT_MIN_CONFIDENCE = 0.60


def _channel(source_type: SourceType) -> str:
    if source_type in _CONVERSATION_SOURCES:
        return "conversation"
    return source_type.value


def _now() -> datetime:
    return datetime.now(UTC)


class FactObservation(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: Any = None
    candidates: list[Any] = Field(default_factory=list)
    source_type: SourceType
    source_reference: str | None = None
    original_statement: str | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    declared_unknown: bool = False
    observed_at: datetime = Field(default_factory=_now)


class FactRecord(BaseModel):
    name: FactName
    value: Any = None
    status: FactStatus = FactStatus.PENDING
    confidence: float | None = None
    source_type: SourceType | None = None
    source_reference: str | None = None
    original_statement: str | None = None
    candidates: list[Any] = Field(default_factory=list)
    conflicting_observations: list[FactObservation] = Field(default_factory=list)
    declared_unknown: bool = False
    history: list[FactObservation] = Field(default_factory=list)

    @property
    def is_known(self) -> bool:
        return self.status is FactStatus.CONFIRMED and self.value is not None


class FactSheet(BaseModel):
    records: dict[FactName, FactRecord] = Field(default_factory=dict)
    money_tolerance: float = Field(default=DEFAULT_MONEY_TOLERANCE, ge=0.0, le=1.0)
    min_confidence: float = Field(default=DEFAULT_MIN_CONFIDENCE, ge=0.0, le=1.0)

    def record(self, name: FactName | str) -> FactRecord:
        key = FactName(name)
        existing = self.records.get(key)
        return existing if existing is not None else FactRecord(name=key)

    def value(self, name: FactName | str) -> Any:
        record = self.record(name)
        return record.value if record.status is FactStatus.CONFIRMED else None

    def status(self, name: FactName | str) -> FactStatus:
        return self.record(name).status

    def conflicts(self) -> list[FactRecord]:
        return [r for r in self.records.values() if r.status is FactStatus.CONFLICTING]

    def observe(
        self,
        name: FactName | str,
        value: Any = None,
        *,
        source_type: SourceType,
        original_statement: str | None = None,
        source_reference: str | None = None,
        confidence: float = 1.0,
        candidates: list[Any] | None = None,
        declared_unknown: bool = False,
        observed_at: datetime | None = None,
    ) -> FactRecord:
        key = FactName(name)
        spec = fact_spec(key)
        normalized = None if value is None else spec.normalize(value)
        normalized_candidates = self._unique([spec.normalize(c) for c in candidates or []])
        if normalized is None and not normalized_candidates and not declared_unknown:
            raise FactValidationError(f"{key}: provide a value, candidates, or declared_unknown")
        observation = FactObservation(
            value=normalized,
            candidates=normalized_candidates,
            source_type=source_type,
            source_reference=source_reference,
            original_statement=original_statement,
            confidence=confidence,
            declared_unknown=declared_unknown,
            observed_at=observed_at or _now(),
        )
        current = self.record(key)
        updated = self._apply(current, observation)
        updated.history = [*current.history, observation]
        self.records[key] = updated
        return updated

    def edit(
        self,
        name: FactName | str,
        value: Any,
        *,
        source_reference: str | None = None,
        original_statement: str | None = None,
    ) -> FactRecord:
        return self.observe(
            name,
            value,
            source_type=SourceType.MANUAL_EDIT,
            source_reference=source_reference,
            original_statement=original_statement,
        )

    @classmethod
    def from_values(cls, **values: Any) -> FactSheet:
        sheet = cls()
        for name, value in values.items():
            if value is not None:
                sheet.observe(name, value, source_type=SourceType.SEED)
        return sheet

    def _apply(self, current: FactRecord, obs: FactObservation) -> FactRecord:
        if obs.source_type is SourceType.MANUAL_EDIT and obs.value is not None:
            return self._confirmed(current, obs)
        if obs.declared_unknown or obs.value is None:
            return self._uncertain(current, obs, obs.candidates)
        if obs.confidence < self.min_confidence:
            if current.status is FactStatus.CONFIRMED:
                return current.model_copy(deep=True)
            return self._uncertain(current, obs, [obs.value])
        if current.status is FactStatus.CONFLICTING:
            return self._merge_conflict(current, obs)
        if (
            current.status is FactStatus.CONFIRMED
            and current.source_type is not None
            and current.source_type is not SourceType.MANUAL_EDIT
            and _channel(current.source_type) != _channel(obs.source_type)
            and not self._agree(current.name, current.value, obs.value)
        ):
            prior = FactObservation(
                value=current.value,
                source_type=current.source_type,
                source_reference=current.source_reference,
                original_statement=current.original_statement,
                confidence=current.confidence if current.confidence is not None else 1.0,
            )
            return self._conflicting(current, [prior, obs])
        return self._confirmed(current, obs)

    def _merge_conflict(self, current: FactRecord, obs: FactObservation) -> FactRecord:
        kept = [o for o in current.conflicting_observations if _channel(o.source_type) != _channel(obs.source_type)]
        observations = [*kept, obs]
        if all(self._agree(current.name, o.value, obs.value) for o in kept):
            return self._confirmed(current, obs)
        return self._conflicting(current, observations)

    def _confirmed(self, current: FactRecord, obs: FactObservation) -> FactRecord:
        return FactRecord(
            name=current.name,
            value=obs.value,
            status=FactStatus.CONFIRMED,
            confidence=obs.confidence,
            source_type=obs.source_type,
            source_reference=obs.source_reference,
            original_statement=obs.original_statement,
        )

    def _uncertain(self, current: FactRecord, obs: FactObservation, candidates: list[Any]) -> FactRecord:
        return FactRecord(
            name=current.name,
            value=None,
            status=FactStatus.UNCERTAIN,
            confidence=obs.confidence,
            source_type=obs.source_type,
            source_reference=obs.source_reference,
            original_statement=obs.original_statement,
            candidates=self._unique(candidates),
            declared_unknown=obs.declared_unknown,
        )

    def _conflicting(self, current: FactRecord, observations: list[FactObservation]) -> FactRecord:
        latest = observations[-1]
        return FactRecord(
            name=current.name,
            value=None,
            status=FactStatus.CONFLICTING,
            confidence=None,
            source_type=latest.source_type,
            source_reference=latest.source_reference,
            original_statement=latest.original_statement,
            candidates=self._unique([o.value for o in observations]),
            conflicting_observations=observations,
        )

    def _agree(self, name: FactName, left: Any, right: Any) -> bool:
        kind = fact_spec(name).kind
        if left is None or right is None:
            return left is right
        if kind is FactKind.MONEY:
            largest = max(abs(left), abs(right))
            return largest == 0 or abs(left - right) <= self.money_tolerance * largest
        if isinstance(left, str) and isinstance(right, str):
            return left.casefold() == right.casefold()
        return left == right

    @staticmethod
    def _unique(values: list[Any]) -> list[Any]:
        unique: list[Any] = []
        for item in values:
            if item not in unique:
                unique.append(item)
        return unique
