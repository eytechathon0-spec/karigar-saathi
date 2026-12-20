from __future__ import annotations

import pytest

from app.domain.catalog import FactName
from app.extraction import ExtractedFact, KnownFacts, RuleBasedExtractor
from app.understanding import HybridExtractor, LlmFactExtractor, evidence_score, merge
from tests.llm_fakes import FakeModel, fact

TAMIL = "நான் மொராதாபாதில் பித்தளைப் பொருட்களைக் கையால் செய்கிறேன். ஆண்டு விற்பனை 15 லட்சம்."


def hybrid(rulebook, model: FakeModel | None, mode: str = "auto") -> HybridExtractor:
    llm = LlmFactExtractor(model, rulebook) if model else None
    return HybridExtractor(RuleBasedExtractor(rulebook), llm, mode)


def values(understanding) -> dict[str, object]:
    return {item.fact.value: item.value for item in understanding.result.facts}


def test_evidence_matching() -> None:
    assert evidence_score("ஆண்டு விற்பனை 15 லட்சம்", TAMIL) == 1.0
    assert evidence_score("aandu virpanai", TAMIL) < 0.5
    assert evidence_score("Moradabad mein", "main moradabad me peetal banata") > 0.8
    assert evidence_score("", TAMIL) == 0.0


def test_tamil_message_uses_the_model_and_keeps_grounded_facts(rulebook) -> None:
    model = FakeModel(
        {
            "facts": [
                fact("state", "Uttar Pradesh", "மொராதாபாதில்"),
                fact("manufacturing_method", "handmade", "கையால் செய்கிறேன்"),
                fact("annual_turnover", "1500000", "ஆண்டு விற்பனை 15 லட்சம்"),
                fact("ecommerce_sales", "false", "Amazon pe nahi bechta"),
            ],
            "unknown": [],
        }
    )
    understood = hybrid(rulebook, model).extract(TAMIL, language="ta")
    found = values(understood)
    assert found["state"] == "Uttar Pradesh"
    assert found["manufacturing_method"] == "handmade"
    assert found["annual_turnover"] == 1_500_000
    assert "ecommerce_sales" not in found
    assert understood.llm is not None
    assert understood.llm.dropped == ("ecommerce_sales: evidence not found in the message",)
    assert all(item.confidence <= 0.85 for item in understood.result.facts if item.method == "llm")
    assert "Tamil" in model.calls[0]["prompt"]


def test_values_are_validated(rulebook) -> None:
    model = FakeModel(
        {
            "facts": [
                fact("state", "Atlantis", "Atlantis"),
                fact("manufacturing_method", "robots", "robots"),
                fact("handmade_percentage", "180", "180"),
                fact("inter_state_destinations", "Rajasthan, Delhi", "Jaipur aur Delhi"),
            ],
            "unknown": [],
        }
    )
    extraction = LlmFactExtractor(model, rulebook).extract(
        "Atlantis robots 180 Jaipur aur Delhi", expected=None, known=KnownFacts(), language="en"
    )
    found = {item.fact.value: item.value for item in extraction.facts}
    assert len(extraction.dropped) == 3
    assert "state" not in found
    assert "manufacturing_method" not in found
    assert "handmade_percentage" not in found
    assert found["inter_state_destinations"] == ["Delhi", "Rajasthan"]


def test_rule_languages_skip_the_model_when_rules_understand(rulebook) -> None:
    model = FakeModel()
    understood = hybrid(rulebook, model).extract("Turnover 15 lakh hai", language="hi-Latn")
    assert understood.llm is None
    assert model.calls == []


def test_unclear_rule_language_message_falls_back_to_model(rulebook) -> None:
    model = FakeModel({"facts": [fact("supply_category", "goods", "kalakriti ka kaam")], "unknown": []})
    understood = hybrid(rulebook, model).extract("hum kalakriti ka kaam karte hain", language="hi-Latn")
    assert values(understood) == {"supply_category": "goods"}
    assert understood.result.facts[0].method == "llm"


def test_agreement_and_disagreement(rulebook) -> None:
    agree = FakeModel({"facts": [fact("annual_turnover", "1500000", "turnover 15 lakh")], "unknown": []})
    understood = hybrid(rulebook, agree, "always").extract("turnover 15 lakh", language="en")
    [item] = understood.result.facts
    assert (item.value, item.method) == (1_500_000, "both")
    differ = FakeModel({"facts": [fact("annual_turnover", "15000000", "turnover 15 lakh")], "unknown": []})
    [conflict] = hybrid(rulebook, differ, "always").extract("turnover 15 lakh", language="en").result.facts
    assert conflict.value is None
    assert conflict.candidates == (1_500_000, 15_000_000)
    assert conflict.method == "disagreement"
    assert conflict.confidence < 0.6


def test_model_failure_falls_back_to_rules(rulebook) -> None:
    understood = hybrid(rulebook, FakeModel(error="llm_timeout"), "always").extract("Turnover 15 lakh", language="en")
    assert values(understood) == {"annual_turnover": 1_500_000}
    assert understood.llm is not None
    assert understood.llm.error == "llm_timeout"


def test_short_answers_and_unknown_use_the_current_question(rulebook) -> None:
    yes = FakeModel({"facts": [fact("ecommerce_sales", "true", "ஆம்")], "unknown": []})
    found = values(hybrid(rulebook, yes).extract("ஆம்", expected=FactName.ECOMMERCE_SALES, language="ta"))
    assert found == {"ecommerce_sales": True}
    unknown = FakeModel({"facts": [], "unknown": ["annual_turnover", "state"]})
    understood = hybrid(rulebook, unknown).extract("எனக்குத் தெரியாது", expected=FactName.ANNUAL_TURNOVER, language="ta")
    [item] = understood.result.facts
    assert item.fact is FactName.ANNUAL_TURNOVER
    assert item.declared_unknown


def test_sensitive_numbers_are_masked_before_sending(rulebook) -> None:
    model = FakeModel()
    hybrid(rulebook, model, "always").extract("PAN ABCDE1234F aur aadhaar 2345 6789 0123", language="hi-Latn")
    assert "ABCDE1234F" not in model.calls[0]["prompt"]
    assert "2345 6789 0123" not in model.calls[0]["prompt"]


def test_off_mode_never_calls(rulebook) -> None:
    model = FakeModel()
    extractor = hybrid(rulebook, model, "off")
    assert extractor.llm_available is False
    extractor.extract(TAMIL, language="ta")
    assert model.calls == []


def test_merge_keeps_rule_unknowns() -> None:
    rules = (ExtractedFact(FactName.ANNUAL_TURNOVER, declared_unknown=True, confidence=1.0),)
    llm = (ExtractedFact(FactName.ANNUAL_TURNOVER, 1_000_000, 0.8, method="llm"),)
    assert merge(rules, llm) == rules


def test_conversation_records_model_usage(rulebook) -> None:
    from datetime import timedelta

    from app.schemas.conversation import InputMode
    from app.services.conversation_service import ConversationService
    from app.services.session_store import SessionStore

    model = FakeModel({"facts": [fact("state", "Uttar Pradesh", "মোরাদাবাদে")], "unknown": []})
    service = ConversationService(
        rulebook,
        SessionStore(ttl=timedelta(minutes=5), max_sessions=2),
        understanding=hybrid(rulebook, model),
    )
    session_id = service.start().id
    response = service.send_message(session_id, "আমি মোরাদাবাদে কাজ করি", InputMode.TYPED, language="bn")
    assert response.turn.understanding is not None
    assert response.turn.understanding.model == "gemini-test"
    assert response.turn.captured[0].method == "llm"
    assert response.session.question.fact is not FactName.STATE


@pytest.mark.parametrize("language", ["en", "hi", "hi-Latn"])
def test_known_state_is_passed_to_the_model(rulebook, language: str) -> None:
    model = FakeModel()
    hybrid(rulebook, model, "always").extract("kuch bhi", known=KnownFacts(state="Uttar Pradesh"), language=language)
    assert "Business State already known: Uttar Pradesh" in model.calls[0]["prompt"]
