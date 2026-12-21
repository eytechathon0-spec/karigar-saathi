from __future__ import annotations

import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import NotFoundError, ServiceUnavailableError
from app.domain.decision import GSTDecision
from app.domain.facts import FactSheet
from app.schemas.conversation import TurnSummary
from app.schemas.documents import DocumentView

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class FormEntry:
    value: Any
    origin: str


@dataclass
class ConversationSession:
    id: str
    created_at: datetime
    updated_at: datetime
    sheet: FactSheet = field(default_factory=FactSheet)
    turns: list[TurnSummary] = field(default_factory=list)
    decision: GSTDecision | None = None
    documents: list[DocumentView] = field(default_factory=list)
    application: dict[str, FormEntry] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def next_turn_id(self) -> int:
        return len(self.turns) + 1


class SessionStore:
    def __init__(self, *, ttl: timedelta, max_sessions: int, clock: Clock = utc_now) -> None:
        self.ttl = ttl
        self.max_sessions = max_sessions
        self._clock = clock
        self._sessions: dict[str, ConversationSession] = {}
        self._lock = threading.Lock()

    def now(self) -> datetime:
        return self._clock()

    def expires_at(self, session: ConversationSession) -> datetime:
        return session.updated_at + self.ttl

    def create(self) -> ConversationSession:
        now = self._clock()
        with self._lock:
            self._purge(now)
            if len(self._sessions) >= self.max_sessions:
                raise ServiceUnavailableError("Too many active assessments. Please try again shortly.")
            session_id = secrets.token_urlsafe(18)
            session = ConversationSession(id=session_id, created_at=now, updated_at=now)
            self._sessions[session_id] = session
            return session

    def get(self, session_id: str) -> ConversationSession:
        now = self._clock()
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or self.expires_at(session) <= now:
                self._sessions.pop(session_id, None)
                raise NotFoundError("Assessment session not found or expired.")
            return session

    def touch(self, session: ConversationSession) -> None:
        session.updated_at = self._clock()

    def delete(self, session_id: str) -> None:
        with self._lock:
            if self._sessions.pop(session_id, None) is None:
                raise NotFoundError("Assessment session not found or expired.")

    def __len__(self) -> int:
        with self._lock:
            self._purge(self._clock())
            return len(self._sessions)

    def _purge(self, now: datetime) -> None:
        expired = [key for key, session in self._sessions.items() if self.expires_at(session) <= now]
        for key in expired:
            del self._sessions[key]
