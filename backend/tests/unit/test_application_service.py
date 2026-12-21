from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from app.application import ApplicationService
from app.core.errors import ConflictError
from app.domain.facts import FactSheet
from app.reports.application_pdf import render_application_pdf
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore

TODAY = date(2026, 12, 21)
REGISTERS = {
    "state": "Uttar Pradesh",
    "district": "Moradabad",
    "supply_category": "goods",
    "inter_state_sales": True,
    "manufacturing_method": "machine",
    "annual_turnover": 6_000_000,
    "ecommerce_sales": False,
    "premises_status": "rented",
    "owner_name": "Ramesh Kumar Agarwal",
    "product_category": "brass artware",
}


@pytest.fixture
def services(rulebook) -> tuple[ConversationService, ApplicationService]:
    store = SessionStore(ttl=timedelta(minutes=30), max_sessions=20)
    conversations = ConversationService(rulebook, store, today=lambda: TODAY)
    return conversations, ApplicationService(store, list(rulebook.states.canonical), lambda: TODAY)


def start(services, **facts: Any) -> str:
    conversations, _ = services
    return conversations.start(FactSheet.from_values(**facts)).id


def fields(view) -> dict[str, Any]:
    return {field.id: field for section in view.sections for field in section.fields}


def test_no_application_when_registration_is_not_required(services) -> None:
    conversations, applications = services
    session_id = start(services, **{**REGISTERS, "inter_state_sales": False, "annual_turnover": 1_500_000})
    assert conversations.view(session_id).application_available is False
    view = applications.view(session_id)
    assert view.available is False and view.availability == "not_required" and view.sections == []
    with pytest.raises(ConflictError):
        applications.update(session_id, {"pan": "ABCPK1234F"}, [])
    with pytest.raises(ConflictError):
        applications.draft(session_id)


def test_no_application_while_questions_are_open(services) -> None:
    _, applications = services
    session_id = start(services, state="Uttar Pradesh")
    assert applications.view(session_id).availability == "incomplete"


def test_prefills_from_the_conversation(services) -> None:
    conversations, applications = services
    session_id = start(services, **REGISTERS)
    assert conversations.view(session_id).application_available is True
    found = fields(applications.view(session_id))
    assert found["legal_name"].value == "Ramesh Kumar Agarwal" and found["legal_name"].origin == "conversation"
    assert found["state"].display == "Uttar Pradesh" and found["state"].state == "fixed"
    assert (found["first_name"].value, found["middle_name"].value, found["last_name"].value) == (
        "Ramesh",
        "Kumar",
        "Agarwal",
    )
    assert found["first_name"].origin == "suggested"
    assert found["possession"].value == "rented"
    assert found["reason"].value == "inter_state_supply"
    assert found["activities"].value == ["factory"]
    assert found["goods_description"].value == "brass artware"
    assert found["composition"].state == "fixed" and found["composition"].display == "No"
    assert found["rule_14a"].state == "missing" and found["rule_14a"].required
    assert found["pan"].state == "missing" and found["pan"].required
    assert "passport" not in found and "sac_main" not in found and "additional_places_detail" not in found


def test_saving_validates_and_masks(services) -> None:
    _, applications = services
    session_id = start(services, **REGISTERS)
    result = applications.update(
        session_id,
        {"pan": "abcpk1234f", "email": "ramesh@gmail", "mobile": "9876543210", "constitution": "Company", "x": 1},
        ["mobile"],
    )
    codes = {item.field: item.code for item in result.errors}
    assert codes == {"email": "invalid_email", "constitution": "read_only", "x": "unknown_field"}
    found = fields(result.application)
    assert found["pan"].value is None and found["pan"].display == "XXXXXX234F" and found["pan"].state == "filled"
    assert found["mobile"].origin == "spoken"
    assert found["business_mobile"].value == "9876543210" and found["business_mobile"].origin == "earlier_answer"
    assert found["email"].state == "missing"


def test_clearing_a_prefilled_value_marks_it_missing(services) -> None:
    _, applications = services
    session_id = start(services, **REGISTERS)
    found = fields(applications.update(session_id, {"legal_name": ""}, []).application)
    assert found["legal_name"].state == "missing" and found["legal_name"].value is None


def test_hindi_names_get_an_english_suggestion(services) -> None:
    _, applications = services
    session_id = start(services, **REGISTERS)
    result = applications.update(session_id, {"father_name": "सुरेश कुमार"}, [])
    assert [(item.code, item.suggestion) for item in result.errors] == [("use_english", "Suresh Kumar")]


def test_conditional_fields(services) -> None:
    _, applications = services
    session_id = start(services, **REGISTERS)
    found = fields(applications.update(session_id, {"citizen": "no", "additional_places": "yes"}, []).application)
    assert found["passport"].required and found["additional_places_detail"].required
    assert not found["electricity_number"].required


def test_electricity_number_required_in_listed_states(services) -> None:
    _, applications = services
    session_id = start(services, **{**REGISTERS, "state": "Gujarat", "district": "Ahmedabad"})
    assert fields(applications.view(session_id))["electricity_number"].required


def test_job_work_asks_for_a_service_code(services) -> None:
    _, applications = services
    session_id = start(
        services,
        **{**REGISTERS, "supply_category": "job_work", "inter_state_sales": False, "annual_turnover": 3_500_000},
    )
    found = fields(applications.view(session_id))
    assert "hsn_main" not in found
    assert found["sac_main"].value == "9988" and found["sac_main"].origin == "suggested"
    assert found["activities"].value == ["services"]
    assert found["composition"].state == "missing"


def test_rule_14a_needs_aadhaar_authentication(services) -> None:
    _, applications = services
    session_id = start(services, **REGISTERS)
    found = fields(applications.update(session_id, {"rule_14a": "yes", "aadhaar_auth": "no"}, []).application)
    assert found["aadhaar_auth"].state == "problem" and found["aadhaar_auth"].problem == "aadhaar_needed_for_14a"
    assert "aadhaar_auth" in applications.view(session_id).missing


def test_application_values_are_not_part_of_the_fact_sheet(services) -> None:
    conversations, applications = services
    session_id = start(services, **REGISTERS)
    applications.update(session_id, {"pan": "ABCPK1234F", "aadhaar_last4": "9012"}, [])
    dumped = str(conversations.store.get(session_id).sheet.model_dump(mode="json"))
    assert "ABCPK1234F" not in dumped and "9012" not in dumped


def test_spoken_values_are_parsed_but_not_saved(services) -> None:
    _, applications = services
    session_id = start(services, **REGISTERS)
    heard = applications.from_speech(session_id, "mobile", "nau aath saat chhe paanch chaar teen do ek shunya")
    assert heard.value == "9876543210" and heard.error is None
    wrong = applications.from_speech(session_id, "email", "ramesh at the rate gmail")
    assert wrong.error is not None and wrong.error.code == "invalid_email"
    assert fields(applications.view(session_id))["mobile"].state == "missing"


def test_complete_application_and_pdf(services) -> None:
    _, applications = services
    session_id = start(services, **REGISTERS)
    values = {
        "pan": "ABCPK1234F",
        "email": "ramesh.kumar@example.com",
        "mobile": "9876543210",
        "trade_name": "Agarwal Brass Works",
        "rule_14a": "no",
        "commencement_date": "01/04/2015",
        "liability_date": "15/08/2025",
        "father_name": "Suresh Kumar Agarwal",
        "date_of_birth": "12/03/1985",
        "gender": "male",
        "aadhaar_last4": "9012",
        "res_building": "12",
        "res_locality": "Civil Lines",
        "res_pin": "244001",
        "ppob_building": "Shop 4",
        "ppob_locality": "Peetal Nagri",
        "ppob_pin": "244001",
        "hsn_main": "7418",
        "aadhaar_auth": "yes",
    }
    result = applications.update(session_id, values, [])
    assert result.errors == []
    assert result.application.complete and result.application.missing == []
    draft = applications.draft(session_id)
    assert draft.complete and draft.missing == []
    rows = {row.id: row for section in draft.sections for row in section.rows}
    assert rows["pan"].value == "ABCPK1234F"
    assert rows["aadhaar_last4"].value == "XXXX XXXX 9012"
    assert rows["place"].value == "Moradabad"
    pdf = render_application_pdf(draft, datetime(2026, 12, 21, tzinfo=UTC), session_id)
    assert pdf.startswith(b"%PDF") and len(pdf) > 4000
