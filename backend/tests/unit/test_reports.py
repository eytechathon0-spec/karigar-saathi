from __future__ import annotations

import io
from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.decision import DecisionStatus
from app.reports import build_pack
from app.reports.pdf import pdf_text, render_pdf
from app.schemas.conversation import InputMode
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
TODAY = date(2026, 12, 20)


def conversation(rulebook, messages: list[str]):
    service = ConversationService(rulebook, SessionStore(ttl=timedelta(hours=1), max_sessions=5), today=lambda: TODAY)
    session = service.start()
    for message in messages:
        service.send_message(session.id, message, InputMode.TYPED)
    return service.view(session.id)


def fields(pack) -> dict[str, object]:
    return {item.field: item for section in pack.reg01 for item in section.fields}


def test_empty_assessment_pack_is_incomplete(rulebook) -> None:
    pack = build_pack(conversation(rulebook, []), NOW)
    assert pack.status is DecisionStatus.INCOMPLETE
    assert pack.headline == "More information is needed"
    assert pack.draft_notice.startswith("DRAFT ONLY")
    assert fields(pack)["State"].status == "missing"
    assert pack.readiness.missing > 0 and pack.open_questions


def test_determined_pack_fills_the_field_sheet(rulebook) -> None:
    view = conversation(
        rulebook,
        [
            "Main Moradabad UP mein peetal ke bartan haath se banata hoon",
            "Jaipur bhi maal bhejta hoon, Amazon par nahi bechta",
            "Saal ka turnover 25 lakh hai",
            "dukaan kiraye par hai",
        ],
    )
    pack = build_pack(view, NOW)
    sheet = fields(pack)
    assert pack.status is DecisionStatus.DETERMINED
    assert sheet["State"].value == "Uttar Pradesh" and sheet["State"].status == "ready"
    assert sheet["Nature of possession of premises"].value == "Leased / rented"
    assert sheet["Reason to obtain registration"].value.startswith("Inter-State supply")
    assert sheet["Verification"].status == "on_portal"
    assert {item.id for item in pack.checklist} >= {"PPOB_RENT_AGREEMENT", "PPOB_RENT_OWNERSHIP"}
    assert pack.citations and all(citation.source_url.startswith("https://") for citation in pack.citations)


def test_conflict_is_listed_for_the_ca(rulebook) -> None:
    from app.domain.catalog import FactName
    from app.domain.facts import SourceType
    from app.schemas.gst import ObservationInput

    service = ConversationService(rulebook, SessionStore(ttl=timedelta(hours=1), max_sessions=5), today=lambda: TODAY)
    session = service.start()
    service.send_message(session.id, "Moradabad UP mein peetal ka kaam, turnover 15 lakh", InputMode.TYPED)
    service.observe(
        session.id,
        ObservationInput(
            fact=FactName.ANNUAL_TURNOVER, value=3_200_000, source_type=SourceType.DOCUMENT, source_reference="register"
        ),
    )
    pack = build_pack(service.view(session.id), NOW)
    assert pack.status is DecisionStatus.HUMAN_REVIEW
    assert pack.conflicts == [
        "Annual aggregate turnover: ₹15,00,000 (Typed in the conversation) vs ₹32,00,000 (Read from a document)"
    ]


def test_pdf_is_marked_draft_on_every_page(rulebook) -> None:
    pypdf = pytest.importorskip("pypdf")
    view = conversation(rulebook, ["Main Moradabad UP mein peetal ke bartan haath se banata hoon, turnover 25 lakh"])
    pdf = render_pdf(build_pack(view, NOW))
    assert pdf.startswith(b"%PDF-")
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) >= 3
    for page in reader.pages:
        text = page.extract_text()
        assert "DRAFT ONLY - NOT SUBMITTED TO ANY GOVERNMENT PORTAL" in text
    assert "DRAFT ONLY" in reader.metadata.title


def test_pdf_text_handles_rupees_markup_and_other_scripts() -> None:
    assert pdf_text("₹25 lakh <b>") == "Rs. 25 lakh &lt;b&gt;"
    assert pdf_text("மொராதாபாத்") == "(written in your language; see the app)"
