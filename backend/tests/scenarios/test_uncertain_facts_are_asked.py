from __future__ import annotations

from datetime import date, timedelta

from app.domain.catalog import FactName
from app.domain.decision import DecisionStatus
from app.domain.facts import FactSheet, SourceType
from app.engine import evaluate_gst_pathway
from app.schemas.conversation import InputMode, SpeechMeta
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore

TODAY = date(2026, 12, 21)


def test_unsure_single_value_is_clarified_not_assumed(rulebook) -> None:
    sheet = FactSheet()
    sheet.observe(FactName.STATE, "West Bengal", source_type=SourceType.TYPED)
    sheet.observe(FactName.SUPPLY_CATEGORY, "job_work", source_type=SourceType.TYPED)
    sheet.observe(FactName.ANNUAL_TURNOVER, 3_000_000, source_type=SourceType.TYPED)
    sheet.observe(FactName.INTER_STATE_SALES, True, source_type=SourceType.SPOKEN, confidence=0.5)
    decision = evaluate_gst_pathway(sheet, as_of=TODAY, rulebook=rulebook)
    assert decision.status is DecisionStatus.INCOMPLETE
    assert FactName.INTER_STATE_SALES in [question.fact for question in decision.open_questions]


def test_job_work_asks_turnover_before_any_review(rulebook) -> None:
    service = ConversationService(rulebook, SessionStore(ttl=timedelta(hours=1), max_sessions=5), today=lambda: TODAY)
    session = service.start()
    heard = SpeechMeta(provider="groq", model="whisper", confidence=0.68, latency_ms=1, duration_seconds=1.0)
    unsure = SpeechMeta(provider="groq", model="whisper", confidence=0.57, latency_ms=1, duration_seconds=1.0)
    service.send_message(session.id, "West Bengal.", InputMode.SPOKEN, heard)
    stray = service.send_message(session.id, "Assam.", InputMode.SPOKEN, unsure)
    assert stray.turn.captured == []
    job_work = service.answer(session.id, FactName.SUPPLY_CATEGORY, "job_work", False)
    assert job_work.session.decision.status is DecisionStatus.INCOMPLETE
    assert job_work.session.question.fact is FactName.ANNUAL_TURNOVER
    answers = {FactName.ANNUAL_TURNOVER: "Turnover 12 lakh", FactName.INTER_STATE_SALES: "Nahi, sirf West Bengal mein"}
    small = job_work
    while small.session.question is not None:
        small = service.send_message(session.id, answers[small.session.question.fact], InputMode.TYPED)
    assert small.session.decision.status is DecisionStatus.DETERMINED
    assert small.session.decision.registration.verdict.value == "NOT_APPLICABLE"


def _decide(rulebook, **facts):
    sheet = FactSheet()
    for name, value in facts.items():
        sheet.observe(FactName(name), value, source_type=SourceType.TYPED)
    return evaluate_gst_pathway(sheet, as_of=TODAY, rulebook=rulebook)


def test_job_work_for_other_states_asks_turnover_first(rulebook) -> None:
    decision = _decide(rulebook, state="Jharkhand", supply_category="job_work", inter_state_sales=True)
    assert decision.status is DecisionStatus.INCOMPLETE
    assert [question.fact for question in decision.open_questions] == [FactName.ANNUAL_TURNOVER]


def test_small_job_worker_for_other_states_goes_to_a_ca(rulebook) -> None:
    decision = _decide(
        rulebook, state="Jharkhand", supply_category="job_work", inter_state_sales=True, annual_turnover=1_200_000
    )
    assert decision.status is DecisionStatus.HUMAN_REVIEW
    assert [case.id for case in decision.unresolved_cases] == ["UNR-003"]
