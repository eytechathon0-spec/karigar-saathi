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
    service.answer(session.id, FactName.SUPPLY_CATEGORY, "job_work", False)
    local = service.send_message(session.id, "Nahi, sirf West Bengal mein", InputMode.TYPED)
    assert local.session.question.fact is FactName.ANNUAL_TURNOVER
    small = service.send_message(session.id, "Turnover 12 lakh", InputMode.TYPED)
    assert small.session.decision.status is DecisionStatus.DETERMINED
    assert small.session.decision.registration.verdict.value == "NOT_APPLICABLE"
