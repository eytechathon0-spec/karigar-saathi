from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.accounts.security import TokenSigner
from app.accounts.service import AccountService
from app.accounts.store import InMemoryAccountStore
from app.policy import PolicyService
from app.schemas.conversation import InputMode
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore
from tests.conftest import AS_OF

HANDICRAFT_15_LAKH = (
    "Main Moradabad mein peetal ka artware haath se banata hoon, Jaipur bhejta hoon, turnover 15 lakh, "
    "online nahi bechta"
)


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


def build_store(kind: str, tmp_path):
    if kind == "memory":
        return InMemoryAccountStore()
    pytest.importorskip("sqlalchemy")
    from app.accounts.sql_store import SqlAccountStore, build_engine

    return SqlAccountStore(build_engine(f"sqlite:///{tmp_path / 'accounts.db'}"), create_tables=True)


class World:
    def __init__(self, rulebook, store) -> None:
        self.rulebook = rulebook
        self.clock = Clock()
        self.store = store
        self.conversations = ConversationService(
            rulebook, SessionStore(ttl=timedelta(hours=1), max_sessions=20, clock=self.clock), today=lambda: AS_OF
        )
        self.accounts = AccountService(
            store, TokenSigner(b"k" * 32, timedelta(hours=24)), self.conversations, self.clock
        )
        self.policy = PolicyService(store, self.clock, lambda: AS_OF)

    def conversation(self, text: str = HANDICRAFT_15_LAKH, hsn: str | None = "741980") -> str:
        session_id = self.conversations.start().id
        self.conversations.send_message(session_id, text, InputMode.TYPED)
        if hsn:
            self.conversations.answer(session_id, "hsn_code", hsn, False)
        return session_id

    def user(self, phone: str = "9876543210", pin: str = "4827"):
        return self.accounts.register(phone, pin, "Noor", "hi", True).user
