from __future__ import annotations

from typing import Any

import pytest

from app.domain.catalog import FactName
from app.extraction import KnownFacts, RuleBasedExtractor


@pytest.fixture(scope="module")
def extractor(rulebook) -> RuleBasedExtractor:
    return RuleBasedExtractor(rulebook)


def values(extractor: RuleBasedExtractor, text: str, **kwargs: Any) -> dict[str, Any]:
    return {item.fact.value: item.value for item in extractor.extract(text, **kwargs).facts}


def test_full_hinglish_introduction(extractor: RuleBasedExtractor) -> None:
    found = values(
        extractor,
        "Main Moradabad mein peetal ka artware banata hoon. Haath ka kaam hai. Jaipur bhi bhejta hoon. "
        "Turnover 15 lakh.",
    )
    assert found == {
        "state": "Uttar Pradesh",
        "district": "Moradabad",
        "supply_category": "goods",
        "product_category": "peetal artware",
        "manufacturing_method": "handmade",
        "inter_state_sales": True,
        "inter_state_destinations": ["Rajasthan"],
        "annual_turnover": 1_500_000,
    }


def test_devanagari_sentence_with_devanagari_digits(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "मैं मुरादाबाद में पीतल का सामान हाथ से बनाता हूँ और दिल्ली भेजता हूँ। सालाना बिक्री २५ लाख है")
    assert found["state"] == "Uttar Pradesh"
    assert found["district"] == "Moradabad"
    assert found["manufacturing_method"] == "handmade"
    assert found["inter_state_destinations"] == ["Delhi"]
    assert found["annual_turnover"] == 2_500_000
    assert "brass artware" in found["product_category"]


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("Turnover 15 lakh hai", 1_500_000),
        ("Rs. 32,00,000 turnover", 3_200_000),
        ("1.5 crore turnover hai", 15_000_000),
        ("saal ka dedh lakh ka maal bechta hoon", 150_000),
        ("annual sales ₹4500000", 4_500_000),
        ("turnover 40L", 4_000_000),
    ],
)
def test_turnover_amounts(extractor: RuleBasedExtractor, text: str, amount: int) -> None:
    assert values(extractor, text)["annual_turnover"] == amount


def test_monthly_sales_are_annualised_with_lower_confidence(extractor: RuleBasedExtractor) -> None:
    item = extractor.extract("mahine ka 2 lakh ka maal bikta hai").get(FactName.ANNUAL_TURNOVER)
    assert item is not None
    assert item.value == 2_400_000
    assert item.confidence < 0.9


def test_amount_without_context_is_ignored(extractor: RuleBasedExtractor) -> None:
    assert "annual_turnover" not in values(extractor, "machine 5 lakh ki hai")


@pytest.mark.parametrize(
    ("text", "method"),
    [
        ("machine se press karta hoon", "machine"),
        ("haath ka kaam nahi hai, machine se hota hai", "machine"),
        ("sab handmade hai", "handmade"),
        ("haath se aur machine se dono", "mixed"),
        ("machine ka use nahi karta", "handmade"),
    ],
)
def test_manufacturing_method(extractor: RuleBasedExtractor, text: str, method: str) -> None:
    assert values(extractor, text)["manufacturing_method"] == method


def test_handmade_percentage_implies_mixed(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "80% haath se banta hai baaki machine se")
    assert found["handmade_percentage"] == 80
    assert found["manufacturing_method"] == "mixed"


def test_negated_marketplaces(extractor: RuleBasedExtractor) -> None:
    assert values(extractor, "Amazon pe nahi bechta, Flipkart pe bhi nahi") == {"ecommerce_sales": False}


def test_marketplaces_are_listed(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "Meesho aur Amazon pe bechta hoon")
    assert found["ecommerce_sales"] is True
    assert found["marketplace_name"] == ["Meesho", "Amazon"]


def test_destination_uses_known_state(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "Jaipur bhi bhejta hoon.", known=KnownFacts(state="Uttar Pradesh"))
    assert found == {"inter_state_sales": True, "inter_state_destinations": ["Rajasthan"]}


def test_same_state_destination_is_not_inter_state(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "Lucknow bhejta hoon", known=KnownFacts(state="Uttar Pradesh"))
    assert found.get("inter_state_sales") is None
    assert found["intra_state_sales"] is True


def test_origin_and_several_destinations(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "Moradabad se Delhi aur Jaipur maal bhejte hain")
    assert found["state"] == "Uttar Pradesh"
    assert found["inter_state_destinations"] == ["Delhi", "Rajasthan"]


def test_destinations_before_state_are_kept(extractor: RuleBasedExtractor) -> None:
    first = values(extractor, "Jaipur bhejta hoon")
    assert first == {"inter_state_destinations": ["Rajasthan"]}
    second = values(extractor, "Main Moradabad mein rehta hoon", known=KnownFacts(destinations=("Rajasthan",)))
    assert second["inter_state_sales"] is True


def test_selling_only_locally(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "Main sirf Moradabad mein maal bechta hoon.")
    assert found["state"] == "Uttar Pradesh"
    assert found["inter_state_sales"] is False


def test_negated_inter_state_phrase(extractor: RuleBasedExtractor) -> None:
    assert values(extractor, "sirf local bechta hoon, state ke bahar nahi")["inter_state_sales"] is False


def test_short_state_alias_needs_context(extractor: RuleBasedExtractor) -> None:
    assert "state" not in values(extractor, "I set up my unit last year")
    assert values(extractor, "We are in UP and we sell all over India")["state"] == "Uttar Pradesh"


def test_documents_and_registration(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "PAN card hai, aadhaar bhi hai par mobile link nahi hai")
    assert found == {"pan_available": True, "aadhaar_available": True, "aadhaar_mobile_linked": False}
    assert values(extractor, "mere paas gst number nahi hai") == {"existing_gst_registration": False}
    assert values(extractor, "GST registration karna hai kya?") == {}


def test_pan_number_sets_availability_only(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "my PAN is abcde1234f")
    assert found == {"pan_available": True}


def test_identity_and_premises(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "mera naam Noor Mohammad hai, meri dukaan kiraye ki hai")
    assert found == {"owner_name": "Noor Mohammad", "premises_status": "rented"}


def test_hsn_code(extractor: RuleBasedExtractor) -> None:
    assert values(extractor, "hsn code 7419 80") == {"hsn_code": "741980"}


@pytest.mark.parametrize(
    ("text", "expected", "value"),
    [
        ("haan", FactName.PAN_AVAILABLE, True),
        ("ji nahi", FactName.PAN_AVAILABLE, False),
        ("dono", FactName.MANUFACTURING_METHOD, "mixed"),
        ("job work karta hoon", FactName.SUPPLY_CATEGORY, "job_work"),
        ("koi nahi", FactName.REGISTRATIONS_SAME_PAN_IN_STATE, 0),
        ("741980", FactName.HSN_CODE, "741980"),
        ("60", FactName.HANDMADE_PERCENTAGE, 60),
        ("2500000", FactName.ANNUAL_TURNOVER, 2_500_000),
        ("brass ke lamp", FactName.PRODUCT_CATEGORY, "brass ke lamp"),
    ],
)
def test_contextual_answers(extractor: RuleBasedExtractor, text: str, expected: FactName, value: Any) -> None:
    item = extractor.extract(text, expected=expected).get(expected)
    assert item is not None
    assert item.value == value


def test_place_answers_the_state_question(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "Delhi", expected=FactName.STATE, known=KnownFacts(state="Uttar Pradesh"))
    assert found == {"state": "Delhi"}


def test_unknown_answer_is_declared_not_false(extractor: RuleBasedExtractor) -> None:
    item = extractor.extract("pata nahi", expected=FactName.ANNUAL_TURNOVER).get(FactName.ANNUAL_TURNOVER)
    assert item is not None
    assert item.declared_unknown is True
    assert item.value is None


def test_small_bare_number_becomes_a_candidate_only(extractor: RuleBasedExtractor) -> None:
    item = extractor.extract("15", expected=FactName.ANNUAL_TURNOVER).get(FactName.ANNUAL_TURNOVER)
    assert item is not None
    assert item.value is None
    assert item.candidates == (1_500_000,)
    assert item.confidence < 0.6


def test_ambiguous_yes_no_is_not_guessed(extractor: RuleBasedExtractor) -> None:
    assert extractor.extract("haan nahi", expected=FactName.PAN_AVAILABLE).facts == ()


def test_unrelated_text_extracts_nothing(extractor: RuleBasedExtractor) -> None:
    assert extractor.extract("namaste, kaise ho?").facts == ()


def test_longest_handicraft_keyword_wins(rulebook) -> None:
    item = rulebook.match_handicraft("iron artware")
    assert item is not None
    assert item.hsn == "73269099"


def test_negation_reaches_the_end_of_a_list(extractor: RuleBasedExtractor) -> None:
    assert values(extractor, "Amazon ya kisi online site pe nahi bechta.") == {"ecommerce_sales": False}


def test_negation_stops_at_the_verb(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "Amazon pe bechta hoon par Flipkart pe nahi")
    assert found["ecommerce_sales"] is True
    assert found["marketplace_name"] == ["Amazon"]


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("Asam", "Assam"),
        ("West Bangal", "West Bengal"),
        ("Paschim Banga", "West Bengal"),
        ("Assem", "Assam"),
        ("Bengaal", "West Bengal"),
        ("Utter Pradesh", "Uttar Pradesh"),
        ("Gujrat", "Gujarat"),
        ("Kerela", "Kerala"),
    ],
)
def test_misheard_state_names_are_matched(extractor: RuleBasedExtractor, text: str, state: str) -> None:
    assert values(extractor, text, expected="state")["state"] == state


@pytest.mark.parametrize("text", ["Awesome", "hello", "Banana", "yes", "Goods", "Delivery"])
def test_non_places_are_not_forced_into_a_state(extractor: RuleBasedExtractor, text: str) -> None:
    assert values(extractor, text, expected="state").get("state") is None


@pytest.mark.parametrize("text", ["Banana", "Goods", "Delivery", "Machine"])
def test_ordinary_words_get_no_state_suggestion(extractor: RuleBasedExtractor, text: str) -> None:
    assert FactName.STATE not in {item.fact for item in extractor.extract(text, expected="state").facts}


def test_fuzzy_state_match_needs_the_state_question(extractor: RuleBasedExtractor) -> None:
    assert "state" not in values(extractor, "Assem")


def test_misheard_destination_answer(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "Bengaal", expected="inter_state_destinations", known=KnownFacts(state="Uttar Pradesh"))
    assert found["inter_state_destinations"] == ["West Bengal"]


def test_bare_state_name_for_another_question_is_ignored(extractor: RuleBasedExtractor) -> None:
    found = values(extractor, "Assam.", expected="supply_category", known=KnownFacts(state="West Bengal"))
    assert "inter_state_sales" not in found and "inter_state_destinations" not in found


def test_destination_with_a_cue_is_still_understood(extractor: RuleBasedExtractor) -> None:
    found = values(
        extractor, "Assam bhi bhejta hoon", expected="supply_category", known=KnownFacts(state="West Bengal")
    )
    assert found["inter_state_destinations"] == ["Assam"]


@pytest.mark.parametrize(
    ("heard", "state"),
    [
        ("Aassam.", "Assam"),
        ("आसाम", "Assam"),
        ("वेस्ट बंगाल", "West Bengal"),
        ("Bihaar", "Bihar"),
        ("Chattisgad", "Chhattisgarh"),
        ("Gova", "Goa"),
        ("Udisa", "Odisha"),
        ("Arunachal", "Arunachal Pradesh"),
        ("Dilli", "Delhi"),
        ("उड़ीसा", "Odisha"),
        ("মিজোরাম", "Mizoram"),
        ("తెలంగాణ", "Telangana"),
        ("Mera business Asam mein hai", "Assam"),
    ],
)
def test_state_answer_is_matched_to_the_closest_state(extractor: RuleBasedExtractor, heard: str, state: str) -> None:
    facts = {item.fact: item for item in extractor.extract(heard, expected="state").facts}
    assert facts[FactName.STATE].value == state
    assert facts[FactName.STATE].closed_set


def test_every_state_name_maps_to_itself(extractor: RuleBasedExtractor, rulebook) -> None:
    for state in rulebook.states.canonical:
        assert values(extractor, state, expected="state")["state"] == state


def test_weak_match_is_offered_as_a_suggestion(extractor: RuleBasedExtractor) -> None:
    fact = next(item for item in extractor.extract("Awesome", expected="state").facts if item.fact is FactName.STATE)
    assert fact.value is None and fact.candidates == ("Assam",)


@pytest.mark.parametrize("heard", ["Haan", "Nahi", "hello", "Main peetal banata hoon"])
def test_no_state_is_invented(extractor: RuleBasedExtractor, heard: str) -> None:
    assert FactName.STATE not in {item.fact for item in extractor.extract(heard, expected="state").facts}
