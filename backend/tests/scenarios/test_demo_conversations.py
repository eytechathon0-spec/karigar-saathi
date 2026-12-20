from __future__ import annotations

from datetime import timedelta

import pytest

from app.schemas.conversation import InputMode
from app.schemas.gst import ObservationInput
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore
from tests.conftest import AS_OF

DOCUMENT = ObservationInput(
    fact="annual_turnover",
    value=3_200_000,
    source_type="document",
    source_reference="DEMO DATA: simulated sales register photo",
    original_statement="Total sales FY 2025-26: Rs 32,00,000",
    confidence=0.95,
)

SCRIPTS = {
    "handicraft": (
        [
            "Main Moradabad mein peetal ka artware haath se banata hoon.",
            "Jaipur aur Delhi bhi bhejta hoon.",
            "Saal ka turnover 15 lakh hai.",
            "Amazon ya kisi online site pe nahi bechta.",
            ("hsn_code", "741980"),
        ],
        ("DETERMINED", "HANDICRAFT_EXEMPTION"),
    ),
    "machine": (
        [
            "Main Moradabad mein peetal ke showpiece banata hoon, Jaipur bhejta hoon.",
            "Turnover 25 lakh hai.",
            "Machine se press karta hoon, online nahi bechta.",
        ],
        ("DETERMINED", "REGULAR_REGISTRATION"),
    ),
    "local": (
        ["Main sirf Moradabad mein maal bechta hoon.", "Saal ka 25 lakh ka turnover hai.", "Online nahi bechta."],
        ("DETERMINED", "NOT_REQUIRED"),
    ),
    "ecommerce": (
        [
            "Moradabad mein brass ke diye banata hoon.",
            "Meesho pe bechta hoon, sirf UP mein hi.",
            "Turnover 8 lakh hai.",
        ],
        ("DETERMINED", "ECOMMERCE_ENROLMENT"),
    ),
    "conflict": (
        [
            "Main Moradabad mein peetal artware haath se banata hoon, Jaipur bhejta hoon.",
            "Turnover 15 lakh hai, online nahi bechta.",
            ("hsn_code", "741980"),
            DOCUMENT,
        ],
        ("HUMAN_REVIEW", "HUMAN_REVIEW"),
    ),
    "mixed": (
        [
            "Main Moradabad mein brass ka saman bhi bechta hoon aur polishing ki service bhi deta hoon.",
            "Delhi bhi bhejta hoon, turnover 18 lakh.",
        ],
        ("HUMAN_REVIEW", "HUMAN_REVIEW"),
    ),
}


@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_frontend_demo_scripts(rulebook, name: str) -> None:
    service = ConversationService(
        rulebook,
        SessionStore(ttl=timedelta(minutes=30), max_sessions=5),
        today=lambda: AS_OF,
    )
    session_id = service.start().id
    steps, (status, pathway) = SCRIPTS[name]
    response = None
    for step in steps:
        if isinstance(step, str):
            response = service.send_message(session_id, step, InputMode.TYPED)
        elif isinstance(step, ObservationInput):
            response = service.observe(session_id, step)
        else:
            response = service.answer(session_id, step[0], step[1], False)
        assert response.turn.understood, step
    assert response is not None
    decision = response.session.decision
    assert decision.status.value == status
    assert decision.pathway is not None
    assert decision.pathway.value == pathway
