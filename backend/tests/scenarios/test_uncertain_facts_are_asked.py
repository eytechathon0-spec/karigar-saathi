from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.domain.catalog import FactName
from app.domain.decision import DecisionStatus, Pathway
from app.domain.facts import FactSheet, SourceType
from app.engine import evaluate_gst_pathway
from app.schemas.conversation import InputMode, SpeechMeta
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore

TODAY = date(2026, 12, 21)


def _decide(rulebook, **facts):
    sheet = FactSheet()
    for name, value in facts.items():
        sheet.observe(FactName(name), value, source_type=SourceType.TYPED)
    return evaluate_gst_pathway(sheet, as_of=TODAY, rulebook=rulebook)


def test_unsure_single_value_is_clarified_not_assumed(rulebook) -> None:
    sheet = FactSheet()
    for name, value in (
        (FactName.STATE, "Uttar Pradesh"),
        (FactName.SUPPLY_CATEGORY, "goods"),
        (FactName.MANUFACTURING_METHOD, "machine"),
        (FactName.ECOMMERCE_SALES, False),
        (FactName.ANNUAL_TURNOVER, 3_000_000),
    ):
        sheet.observe(name, value, source_type=SourceType.TYPED)
    sheet.observe(FactName.INTER_STATE_SALES, True, source_type=SourceType.SPOKEN, confidence=0.5)
    decision = evaluate_gst_pathway(sheet, as_of=TODAY, rulebook=rulebook)
    assert decision.status is DecisionStatus.INCOMPLETE
    assert [question.fact for question in decision.open_questions] == [FactName.INTER_STATE_SALES]


def test_job_work_asks_only_turnover(rulebook) -> None:
    service = ConversationService(rulebook, SessionStore(ttl=timedelta(hours=1), max_sessions=5), today=lambda: TODAY)
    session = service.start()
    heard = SpeechMeta(provider="groq", model="whisper", confidence=0.68, latency_ms=1, duration_seconds=1.0)
    unsure = SpeechMeta(provider="groq", model="whisper", confidence=0.57, latency_ms=1, duration_seconds=1.0)
    service.send_message(session.id, "West Bengal.", InputMode.SPOKEN, heard)
    stray = service.send_message(session.id, "Assam.", InputMode.SPOKEN, unsure)
    assert stray.turn.captured == []
    job_work = service.answer(session.id, FactName.SUPPLY_CATEGORY, "job_work", False)
    assert job_work.session.decision.status is DecisionStatus.INCOMPLETE
    assert [question.fact for question in job_work.session.decision.open_questions] == [FactName.ANNUAL_TURNOVER]
    result = service.send_message(session.id, "Turnover 12 lakh", InputMode.TYPED)
    assert result.session.decision.status is DecisionStatus.DETERMINED
    assert result.session.decision.pathway is Pathway.NOT_REQUIRED


@pytest.mark.parametrize(
    ("state", "inter_state", "turnover", "pathway"),
    [
        ("Haryana", False, 3_400_000, Pathway.REGULAR_REGISTRATION),
        ("Haryana", False, 1_800_000, Pathway.NOT_REQUIRED),
        ("Jharkhand", True, 1_200_000, Pathway.NOT_REQUIRED),
        ("Jharkhand", True, 2_500_000, Pathway.REGULAR_REGISTRATION),
        ("West Bengal", False, 5_000_000, Pathway.REGULAR_REGISTRATION),
        ("Uttar Pradesh", False, 2_000_000, Pathway.NOT_REQUIRED),
        ("Uttar Pradesh", False, 2_000_001, Pathway.REGULAR_REGISTRATION),
        ("Tripura", False, 1_100_000, Pathway.REGULAR_REGISTRATION),
        ("Tripura", True, 900_000, Pathway.NOT_REQUIRED),
    ],
)
def test_job_work_is_a_service_for_registration(rulebook, state, inter_state, turnover, pathway) -> None:
    decision = _decide(
        rulebook, state=state, supply_category="job_work", inter_state_sales=inter_state, annual_turnover=turnover
    )
    assert decision.status is DecisionStatus.DETERMINED
    assert decision.pathway is pathway
    assert decision.unresolved_cases == []
    sources = {citation.notification for citation in decision.registration.citations}
    assert sources & {"Section 7(1A) read with Schedule II, CGST Act, 2017", "Notification 10/2017-Integrated Tax"}


def test_job_work_never_asks_about_other_states(rulebook) -> None:
    decision = _decide(rulebook, state="Jharkhand", supply_category="job_work")
    assert [question.fact for question in decision.open_questions] == [FactName.ANNUAL_TURNOVER]


def test_job_work_rate_is_flagged_for_a_ca_when_registering(rulebook) -> None:
    decision = _decide(rulebook, state="Haryana", supply_category="job_work", annual_turnover=3_400_000)
    assert decision.registration.ca_verification_required
    assert "rate" in decision.registration.explanation


@pytest.mark.parametrize(("heard", "state"), [("Aassam.", "Assam"), ("वेस्ट बंगाल", "West Bengal"), ("Udisa", "Odisha")])
def test_state_heard_with_low_whisper_confidence_is_accepted(rulebook, heard: str, state: str) -> None:
    service = ConversationService(rulebook, SessionStore(ttl=timedelta(hours=1), max_sessions=5), today=lambda: TODAY)
    session = service.start()
    meta = SpeechMeta(provider="groq", model="whisper", confidence=0.56, latency_ms=1, duration_seconds=1.0)
    result = service.send_message(session.id, heard, InputMode.SPOKEN, meta)
    fact = next(item for item in result.session.facts if item.name is FactName.STATE)
    assert fact.value == state and fact.status.value == "confirmed"
    assert result.session.question.fact is not FactName.STATE


def test_unclear_state_offers_one_tap_suggestion(rulebook) -> None:
    service = ConversationService(rulebook, SessionStore(ttl=timedelta(hours=1), max_sessions=5), today=lambda: TODAY)
    session = service.start()
    meta = SpeechMeta(provider="groq", model="whisper", confidence=0.56, latency_ms=1, duration_seconds=1.0)
    result = service.send_message(session.id, "Awesome", InputMode.SPOKEN, meta)
    assert result.session.question.fact is FactName.STATE
    assert result.session.question.candidates == ["Assam"]
