from __future__ import annotations

from datetime import date

import pytest

from app.application import load_form
from app.application.values import (
    FieldValueError,
    check_value,
    from_speech,
    mask,
    romanise,
    spoken_digits,
    spoken_email,
)

TODAY = date(2026, 12, 21)
STATES = ["Uttar Pradesh", "Gujarat", "West Bengal"]
FORM = load_form()


def field(field_id: str):
    found = FORM.field(field_id)
    assert found is not None
    return found


def check(field_id: str, raw):
    return check_value(field(field_id), raw, today=TODAY, states=STATES).value


def rejects(field_id: str, raw) -> str:
    with pytest.raises(FieldValueError) as caught:
        check(field_id, raw)
    return caught.value.code


def test_every_field_cites_a_known_source() -> None:
    assert {item.source for item in FORM.fields()} <= set(FORM.sources)
    assert {source.kind for source in FORM.sources.values()} == {"official"}


def test_pan_must_be_an_individual_pan() -> None:
    assert check("pan", "abcpk 1234 f") == "ABCPK1234F"
    assert rejects("pan", "ABCPK1234") == "invalid_pan"
    assert rejects("pan", "ABCCK1234F") == "pan_not_individual"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("9876543210", "9876543210"), ("+91 98765 43210", "9876543210"), ("098765-43210", "9876543210")],
)
def test_mobile_numbers(raw: str, expected: str) -> None:
    assert check("mobile", raw) == expected


def test_bad_mobile_numbers() -> None:
    assert rejects("mobile", "5876543210") == "invalid_mobile"
    assert rejects("mobile", "98765") == "invalid_mobile"


def test_email_pin_ifsc_hsn_sac() -> None:
    assert check("email", "Ramesh.Kumar@Gmail.com") == "ramesh.kumar@gmail.com"
    assert rejects("email", "ramesh@gmail") == "invalid_email"
    assert check("res_pin", "244 001") == "244001"
    assert rejects("res_pin", "044001") == "invalid_pin"
    assert check("ifsc", "sbin0001234") == "SBIN0001234"
    assert check("ifsc", "SBINO001234") == "SBIN0001234"
    assert rejects("ifsc", "SBIN1001234") == "invalid_ifsc"
    assert check("hsn_main", "7418") == "7418"
    assert rejects("hsn_main", "741") == "invalid_hsn"
    assert check("hsn_more", "9403, 6913 9403") == ["9403", "6913"]
    assert rejects("hsn_more", "1111 2222 3333 4444 5555") == "too_many"
    assert check("sac_main", "9988") == "9988"
    assert rejects("sac_main", "1234") == "invalid_sac"


def test_dates() -> None:
    assert check("date_of_birth", "12/03/1985") == "1985-03-12"
    assert check("date_of_birth", "12 March 1985") == "1985-03-12"
    assert check("commencement_date", "2019-08-15") == "2019-08-15"
    assert check("commencement_date", "15 अगस्त 2019") == "2019-08-15"
    assert rejects("date_of_birth", "31/02/1985") == "invalid_date"
    assert rejects("date_of_birth", "01/01/2027") == "future_date"
    assert rejects("commencement_date", "sometime last year") == "invalid_date"


def test_only_last_four_digits_are_kept() -> None:
    assert check("aadhaar_last4", "1234") == "1234"
    assert check("aadhaar_last4", "1234 5678 9012") == "9012"
    assert rejects("aadhaar_last4", "12345") == "invalid_last4"
    assert check("account_last4", "001234567890") == "7890"


def test_names_and_text_must_be_in_english_letters() -> None:
    assert check("father_name", "Suresh Kumar") == "Suresh Kumar"
    assert rejects("father_name", "Suresh 2") == "invalid_name"
    assert rejects("father_name", "सुरेश कुमार") == "use_english"
    assert rejects("res_locality", "सिविल लाइंस") == "use_english"


def test_choices_states_and_yes_no() -> None:
    assert check("gender", "Female") == "female"
    assert rejects("gender", "unknown") == "invalid_choice"
    assert check("activities", ["factory", "retail", "factory"]) == ["factory", "retail"]
    assert check("res_state", "gujarat") == "Gujarat"
    assert rejects("res_state", "Gotham") == "unknown_state"
    assert check("citizen", "haan") == "yes"
    assert check("additional_places", "नहीं") == "no"


def test_fixed_fields_cannot_be_written() -> None:
    assert rejects("constitution", "Company") == "read_only"


def test_spoken_numbers_in_english_and_hindi() -> None:
    assert spoken_digits("nau aath double seven chhe paanch") == "987765"
    assert spoken_digits("नौ आठ सात छह पांच चार तीन दो एक शून्य") == "9876543210"
    assert spoken_digits("९८७६५") == "98765"


def test_spoken_email_and_identifiers() -> None:
    assert spoken_email("ramesh dot kumar at the rate gmail dot com") == "ramesh.kumar@gmail.com"
    assert from_speech(field("pan"), "Mera PAN hai A B C P K 1 2 3 4 F") == "ABCPK1234F"
    assert from_speech(field("ifsc"), "IFSC hai S B I N zero zero zero one two three four") == "SBIN0001234"
    assert from_speech(field("pan"), "A B C P K ek do teen chaar F") == "ABCPK1234F"
    assert from_speech(field("mobile"), "nau aath saat chhe paanch chaar teen do ek shunya.") == "9876543210"


def test_spoken_names_are_romanised_for_the_portal() -> None:
    assert romanise("रमेश कुमार") == "Ramesh Kumar"
    assert from_speech(field("father_name"), "सुरेश कुमार") == "Suresh Kumar"
    assert check("father_name", from_speech(field("father_name"), "सुनीता देवी")) == "Sunita Devi"


def test_masks() -> None:
    assert mask(field("pan"), "ABCPK1234F") == "XXXXXX234F"
    assert mask(field("aadhaar_last4"), "9012") == "XXXX XXXX 9012"
    assert mask(field("account_last4"), "7890") == "XXXXXXXX7890"
