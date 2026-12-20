from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import NotFoundError, ServiceUnavailableError, UnprocessableError
from app.domain.catalog import FactName
from app.domain.decision import DecisionStatus, Pathway
from app.domain.facts import FactStatus, SourceType
from app.schemas.conversation import InputMode, TurnKind
from app.schemas.gst import ObservationInput
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore
from tests.conftest import AS_OF


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def service(rulebook, clock: FakeClock) -> ConversationService:
    store = SessionStore(ttl=timedelta(minutes=30), max_sessions=3, clock=clock)
    return ConversationService(rulebook, store, max_turns=10, today=lambda: AS_OF)


def fact(view, name: str):
    return next(f for f in view.facts if f.name.value == name)


def test_new_session_asks_for_the_state_first(service: ConversationService) -> None:
    view = service.start()
    assert view.decision.status is DecisionStatus.INCOMPLETE
    assert view.question is not None
    assert view.question.fact is FactName.STATE
    assert view.turns == []
    assert view.draft_notice.startswith("DRAFT ONLY")
    assert all(f.core for f in view.facts)


def test_conversation_reaches_handicraft_exemption(service: ConversationService) -> None:
    session_id = service.start().id
    first = service.send_message(
        session_id,
        "Main Moradabad mein peetal ka artware haath se banata hoon. Jaipur bhi bhejta hoon.",
        InputMode.SPOKEN,
    )
    assert first.turn.understood
    assert fact(first.session, "state").source_type is SourceType.SPOKEN
    assert first.session.question.fact is FactName.ANNUAL_TURNOVER
    second = service.send_message(session_id, "15 lakh", InputMode.TYPED)
    assert fact(second.session, "annual_turnover").value == 1_500_000
    third = service.send_message(session_id, "online nahi bechta", InputMode.TYPED)
    question = third.session.question
    assert question.fact is FactName.HSN_CODE
    assert question.suggestion is not None
    assert question.suggestion.hsn == "741980"
    final = service.answer(session_id, FactName.HSN_CODE, "741980", False)
    decision = final.session.decision
    assert decision.status is DecisionStatus.DETERMINED
    assert decision.pathway is Pathway.HANDICRAFT_EXEMPTION
    assert final.session.question is None
    assert [t.kind for t in final.session.turns] == [
        TurnKind.MESSAGE,
        TurnKind.MESSAGE,
        TurnKind.MESSAGE,
        TurnKind.ANSWER,
    ]


def test_bare_answer_uses_the_pending_question(service: ConversationService) -> None:
    session_id = service.start().id
    service.send_message(session_id, "Moradabad", InputMode.TYPED)
    service.send_message(session_id, "maal bechta hoon", InputMode.TYPED)
    response = service.send_message(session_id, "haan", InputMode.TYPED)
    assert fact(response.session, "inter_state_sales").value is True


def test_unrecognised_message_changes_nothing(service: ConversationService) -> None:
    session_id = service.start().id
    response = service.send_message(session_id, "namaste", InputMode.TYPED)
    assert not response.turn.understood
    assert response.turn.captured == []
    assert response.session.question.fact is FactName.STATE


def test_uncertain_amount_offers_a_candidate(service: ConversationService) -> None:
    session_id = service.start().id
    service.send_message(session_id, "Moradabad mein peetal artware haath se banata, Jaipur bhejta", InputMode.TYPED)
    response = service.send_message(session_id, "15", InputMode.TYPED)
    record = fact(response.session, "annual_turnover")
    assert record.status is FactStatus.UNCERTAIN
    assert response.session.question.fact is FactName.ANNUAL_TURNOVER
    assert response.session.question.reason == "clarification"
    assert response.session.question.candidates == [1_500_000]
    confirmed = service.answer(session_id, FactName.ANNUAL_TURNOVER, 1_500_000, False)
    assert fact(confirmed.session, "annual_turnover").status is FactStatus.CONFIRMED


def test_declared_unknown_is_never_treated_as_false(service: ConversationService) -> None:
    session_id = service.start().id
    service.send_message(session_id, "Moradabad mein maal bechta hoon", InputMode.TYPED)
    response = service.answer(session_id, FactName.INTER_STATE_SALES, None, True)
    record = fact(response.session, "inter_state_sales")
    assert record.declared_unknown is True
    assert record.value is None
    assert record.status is FactStatus.UNCERTAIN


def test_document_conflict_then_resolution(service: ConversationService) -> None:
    session_id = service.start().id
    service.send_message(
        session_id,
        "Moradabad mein peetal artware haath se banata hoon, Jaipur bhejta hoon, turnover 15 lakh",
        InputMode.SPOKEN,
    )
    conflicted = service.observe(
        session_id,
        ObservationInput(
            fact="annual_turnover",
            value=3_200_000,
            source_type="document",
            source_reference="DEMO DATA sales register",
        ),
    )
    assert conflicted.session.decision.status is DecisionStatus.HUMAN_REVIEW
    question = conflicted.session.question
    assert question.reason == "conflict"
    assert question.candidates == [1_500_000, 3_200_000]
    assert len(fact(conflicted.session, "annual_turnover").conflicting) == 2
    resolved = service.answer(session_id, FactName.ANNUAL_TURNOVER, 1_500_000, False)
    record = fact(resolved.session, "annual_turnover")
    assert record.status is FactStatus.CONFIRMED
    assert record.source_type is SourceType.MANUAL_EDIT


def test_manual_edit_recalculates(service: ConversationService) -> None:
    session_id = service.start().id
    service.send_message(
        session_id,
        "Moradabad mein peetal artware haath se banata hoon, Jaipur bhejta hoon, turnover 15 lakh, online nahi",
        InputMode.TYPED,
    )
    service.answer(session_id, FactName.HSN_CODE, "741980", False)
    edited = service.edit(session_id, FactName.MANUFACTURING_METHOD, "machine")
    assert edited.turn.kind is TurnKind.EDIT
    assert edited.session.decision.pathway is Pathway.REGULAR_REGISTRATION


def test_sensitive_numbers_are_masked_in_statements(service: ConversationService) -> None:
    session_id = service.start().id
    response = service.send_message(session_id, "mera PAN ABCDE1234F hai", InputMode.TYPED)
    assert "ABCDE1234F" not in (response.turn.text or "")
    assert "ABCDE1234F" not in (fact(response.session, "pan_available").original_statement or "")
    assert fact(response.session, "pan_available").value is True


def test_invalid_answer_is_rejected(service: ConversationService) -> None:
    session_id = service.start().id
    with pytest.raises(UnprocessableError):
        service.answer(session_id, FactName.MANUFACTURING_METHOD, "robot", False)


def test_turn_limit(service: ConversationService) -> None:
    session_id = service.start().id
    for _ in range(10):
        service.send_message(session_id, "namaste", InputMode.TYPED)
    with pytest.raises(UnprocessableError):
        service.send_message(session_id, "namaste", InputMode.TYPED)


def test_sessions_expire(service: ConversationService, clock: FakeClock) -> None:
    session_id = service.start().id
    clock.now += timedelta(minutes=31)
    with pytest.raises(NotFoundError):
        service.view(session_id)


def test_session_capacity_and_deletion(service: ConversationService) -> None:
    ids = [service.start().id for _ in range(3)]
    with pytest.raises(ServiceUnavailableError):
        service.start()
    service.end(ids[0])
    with pytest.raises(NotFoundError):
        service.view(ids[0])
    assert service.start().id not in ids


def test_catalog_lists_facts_and_states(service: ConversationService) -> None:
    catalog = service.catalog()
    names = [entry.name for entry in catalog.facts]
    assert names[0] is FactName.STATE
    assert "Uttar Pradesh" in catalog.states
