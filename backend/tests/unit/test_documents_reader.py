from __future__ import annotations

from datetime import date

import pytest

from app.documents.dates import find_dates
from app.documents.identifiers import (
    find_aadhaar_numbers,
    find_ifsc,
    find_pans,
    mask_account,
    mask_identifiers,
    mask_pan,
    pan_holder_type,
    verhoeff_valid,
)
from app.documents.models import DocumentType
from app.documents.reader import DocumentReader, classify, state_from_pin
from app.domain.catalog import FactName

TODAY = date(2026, 12, 20)
VALID_AADHAAR = "234123412346"

PAN_TEXT = """आयकर विभाग INCOME TAX DEPARTMENT भारत सरकार GOVT. OF INDIA
स्थायी लेखा संख्या कार्ड Permanent Account Number Card
ABCPK1234F
नाम / Name
RAMESH KUMAR
पिता का नाम / Father's Name
SURESH KUMAR"""

BILL_TEXT = """PASCHIMANCHAL VIDYUT VITRAN NIGAM LTD Electricity Bill
Consumer Name: MOHD SALIM
Address: H No 12, Peetal Basti, Lajpat Nagar
Moradabad, Uttar Pradesh 244001
Bill Date: {date} Due Date: 20/12/2026
Units consumed 210 kWh"""


@pytest.fixture(scope="module")
def reader(rulebook) -> DocumentReader:
    return DocumentReader(rulebook, lambda: TODAY)


def facts_of(result) -> dict[FactName, object]:
    return {item.fact: item.value for item in result.facts}


def test_verhoeff_and_aadhaar_detection() -> None:
    assert verhoeff_valid(VALID_AADHAAR)
    assert not verhoeff_valid("234123412345")
    assert find_aadhaar_numbers("UID 2341 2341 2346 and phone 9876543210") == [VALID_AADHAAR]
    assert find_aadhaar_numbers("1234 5678 9012") == []


def test_identifier_masking() -> None:
    assert find_pans("pan ABCPK1234F here") == ["ABCPK1234F"]
    assert pan_holder_type("ABCPK1234F") == "individual"
    assert pan_holder_type("ABCFK1234F") == "firm"
    assert mask_pan("ABCPK1234F") == "XXXXXX234F"
    assert mask_account("30481234567") == "XXXXXXX4567"
    masked = mask_identifiers("abcpk1234f / 2341 2341 2346 / 30481234567")
    assert "1234" not in masked.replace("XXXXXX234F", "")
    assert find_ifsc("IFSC: SBINO000684") == ["SBIN0000684"]


def test_dates_in_common_formats() -> None:
    values = [item.value for item in find_dates("05/11/2026, 20-Nov-2026, 1st April 2026, 31.03.27")]
    assert values == [date(2026, 11, 5), date(2026, 11, 20), date(2026, 4, 1), date(2027, 3, 31)]
    assert find_dates("31/02/2026") == []


def test_state_from_pin_code() -> None:
    assert state_from_pin("244001") == "Uttar Pradesh"
    assert state_from_pin("248001") == "Uttarakhand"
    assert state_from_pin("302001") == "Rajasthan"
    assert state_from_pin("999999") is None


def test_classification() -> None:
    assert classify(PAN_TEXT)[0] is DocumentType.PAN_CARD
    assert classify(BILL_TEXT.format(date="05/12/2026"))[0] is DocumentType.UTILITY_BILL
    assert classify("hello world")[0] is DocumentType.UNKNOWN


def test_pan_card(reader) -> None:
    result = reader.read(PAN_TEXT)
    fields = {item.key: item.value for item in result.fields}
    assert fields["pan"] == "XXXXXX234F"
    assert "ABCPK1234F" not in str(result)
    assert facts_of(result) == {FactName.PAN_AVAILABLE: True, FactName.OWNER_NAME: "Ramesh Kumar"}
    assert not result.issues


def test_firm_pan_is_flagged(reader) -> None:
    result = reader.read(PAN_TEXT.replace("ABCPK1234F", "ABCFK1234F"))
    assert [issue.code for issue in result.issues] == ["pan_not_individual"]


def test_aadhaar_keeps_only_last_four_digits(reader) -> None:
    result = reader.read("Unique Identification Authority of India\nआधार\n2341 2341 2346\nDOB 01/01/1980")
    assert result.document_type is DocumentType.AADHAAR
    assert [(item.key, item.value) for item in result.fields] == [("aadhaar", "XXXX XXXX 2346")]
    assert facts_of(result) == {FactName.AADHAAR_AVAILABLE: True}
    assert "aadhaar_not_uploaded" in [issue.code for issue in result.issues]
    assert "2341" not in str(result.fields) + str(result.facts)


def test_recent_bill(reader) -> None:
    result = reader.read(BILL_TEXT.format(date="05/12/2026"))
    fields = {item.key: item.value for item in result.fields}
    assert fields["pin_code"] == "244001"
    assert fields["bill_date"] == "2026-12-05"
    assert "Moradabad" in fields["address"]
    assert facts_of(result) == {FactName.STATE: "Uttar Pradesh", FactName.DISTRICT: "Moradabad"}
    assert result.issues == []


def test_old_bill_is_flagged(reader) -> None:
    result = reader.read(BILL_TEXT.format(date="05/06/2026"))
    assert [issue.code for issue in result.issues] == ["bill_old"]


def test_rent_agreement(reader) -> None:
    text = (
        "RENT AGREEMENT between landlord and tenant\nPremises: Shop 4, Moradabad 244001\n"
        "Monthly rent Rs. 6,500\nValid till 31/03/2026"
    )
    result = reader.read(text)
    assert facts_of(result)[FactName.PREMISES_STATUS] == "rented"
    assert "agreement_expired" in [issue.code for issue in result.issues]


def test_consent_letter(reader) -> None:
    result = reader.read("CONSENT LETTER\nNo objection to use of premises\nAddress: 12 Peetal Basti, Moradabad 244001")
    assert facts_of(result)[FactName.PREMISES_STATUS] == "consent"


def test_sales_register(reader) -> None:
    result = reader.read("SALES REGISTER FY 2025-26\nInvoice No Party Name\nGrand Total Rs. 18,40,500.00")
    assert facts_of(result) == {FactName.ANNUAL_TURNOVER: 1840500}
    fields = {item.key: item.value for item in result.fields}
    assert fields["total"] == "₹18,40,500" and fields["period"] == "2025-26"


def test_declared_type_is_used_when_text_is_ambiguous(reader) -> None:
    result = reader.read("Shop 4 Gali Peetal Moradabad", DocumentType.CONSENT_LETTER)
    assert result.document_type is DocumentType.CONSENT_LETTER


def test_declared_type_mismatch_is_reported(reader) -> None:
    result = reader.read(PAN_TEXT, DocumentType.UTILITY_BILL)
    assert result.document_type is DocumentType.PAN_CARD
    assert result.issues[0].code == "type_mismatch"


def test_unknown_document(reader) -> None:
    result = reader.read("random words that mean nothing")
    assert result.document_type is DocumentType.UNKNOWN
    assert result.issues[0].code == "type_unknown"
