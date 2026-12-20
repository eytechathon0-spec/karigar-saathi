from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from app.core.redaction import redact_text
from app.domain.catalog import FactKind, FactName, fact_spec
from app.engine.rulebook import Rulebook
from app.extraction import ExtractedFact, KnownFacts
from app.understanding.base import JsonModel, LlmResponse

LLM_FACTS: tuple[FactName, ...] = (
    FactName.STATE,
    FactName.DISTRICT,
    FactName.SUPPLY_CATEGORY,
    FactName.PRODUCT_CATEGORY,
    FactName.HSN_CODE,
    FactName.MANUFACTURING_METHOD,
    FactName.HANDMADE_PERCENTAGE,
    FactName.ANNUAL_TURNOVER,
    FactName.INTRA_STATE_SALES,
    FactName.INTER_STATE_SALES,
    FactName.INTER_STATE_DESTINATIONS,
    FactName.ECOMMERCE_SALES,
    FactName.MARKETPLACE_NAME,
    FactName.PAN_AVAILABLE,
    FactName.AADHAAR_AVAILABLE,
    FactName.AADHAAR_MOBILE_LINKED,
    FactName.EXISTING_GST_REGISTRATION,
    FactName.REGISTRATIONS_SAME_PAN_IN_STATE,
    FactName.B2B_MONTHLY_OUTPUT_TAX,
    FactName.PREMISES_STATUS,
    FactName.OWNER_NAME,
    FactName.BUSINESS_NAME,
)
MAX_LLM_CONFIDENCE = 0.85
MIN_EVIDENCE_RATIO = 0.8
MIN_KEPT_CONFIDENCE = 0.3
LANGUAGE_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "hi-Latn": "Hinglish (Hindi in Roman script)",
    "ur": "Urdu",
    "bn": "Bengali",
    "mr": "Marathi",
    "gu": "Gujarati",
    "ta": "Tamil",
    "te": "Telugu",
}

SYSTEM_PROMPT = """You extract business facts for a GST registration assistant used by small Indian artisans.
You do NOT decide GST eligibility. A separate rulebook does that. Only report facts the user actually states.

The user may write or speak in any Indian language or mix languages (Hindi, Hinglish, Urdu, Bengali, Marathi,
Gujarati, Tamil, Telugu, English). Read meaning, not keywords. Respect negation ("does not sell online" means
ecommerce_sales false).

For every fact return:
- fact: one of the allowed names
- value: a string in the format below
- evidence: the exact words from the user's message that state it, copied character for character in the
  original script. Never translate or paraphrase the evidence.
- confidence: 0 to 1, how clearly the message states it

Value formats:
- state: English name of an Indian State or Union Territory where the business is located. Infer it from a
  city only when the user says the business is in that city. Do not use a city the user only ships to.
- district: English name of the city or district where the business is located.
- supply_category: goods, services, job_work or mixed.
- manufacturing_method: handmade, machine or mixed.
- premises_status: owned, rented, consent or shared.
- annual_turnover, b2b_monthly_output_tax: whole rupees as digits only, for example 1500000 for 15 lakh.
  Convert lakh, crore and number words in any language. If only monthly sales are stated, multiply by 12
  and use confidence of at most 0.7.
- handmade_percentage, registrations_same_pan_in_state: digits only.
- inter_state_sales, intra_state_sales, ecommerce_sales, pan_available, aadhaar_available,
  aadhaar_mobile_linked, existing_gst_registration: true or false.
- inter_state_destinations: English names of other States the user sells or ships to, comma separated.
- marketplace_name: marketplace names, comma separated, for example Amazon, Flipkart, Meesho.
- hsn_code: digits only, only if the user says the code.
- product_category, owner_name, business_name: short text as the user says it.

Rules:
- Never guess. Omit any fact the message does not state.
- A question from the user ("do I need a PAN?") states nothing.
- If the user says they do not know the answer to the current question, put that fact name in "unknown".
- A short answer such as "yes", "no", "haan", "illai", "na" answers the current question."""


@dataclass(frozen=True)
class LlmExtraction:
    facts: tuple[ExtractedFact, ...]
    response: LlmResponse
    dropped: tuple[str, ...]


def _schema() -> dict[str, Any]:
    names = [f.value for f in LLM_FACTS]
    return {
        "type": "OBJECT",
        "properties": {
            "facts": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "fact": {"type": "STRING", "enum": names},
                        "value": {"type": "STRING"},
                        "evidence": {"type": "STRING"},
                        "confidence": {"type": "NUMBER"},
                    },
                    "required": ["fact", "value", "evidence", "confidence"],
                },
            },
            "unknown": {"type": "ARRAY", "items": {"type": "STRING", "enum": names}},
        },
        "required": ["facts", "unknown"],
    }


def _fold(text: str) -> str:
    folded = unicodedata.normalize("NFC", text).casefold()
    cleaned = "".join(ch if ch.isalnum() or unicodedata.category(ch).startswith("M") else " " for ch in folded)
    return " ".join(cleaned.split())


def evidence_score(evidence: str, message: str) -> float:
    needle = _fold(evidence)
    haystack = _fold(message)
    if len(needle) < 2 or not haystack:
        return 0.0
    if needle in haystack:
        return 1.0
    words = haystack.split()
    size = max(1, len(needle.split()))
    best = 0.0
    for width in {size - 1, size, size + 1}:
        if width < 1:
            continue
        for start in range(0, max(1, len(words) - width + 1)):
            window = " ".join(words[start : start + width])
            best = max(best, SequenceMatcher(None, needle, window).ratio())
    return best


def _digits(value: str) -> int | None:
    cleaned = re.sub(r"[,\s₹]", "", value).replace("rs.", "").replace("rs", "")
    try:
        number = float(cleaned)
    except ValueError:
        return None
    if number < 0:
        return None
    return round(number)


class LlmFactExtractor:
    def __init__(self, model: JsonModel, rulebook: Rulebook) -> None:
        self.model = model
        self.rulebook = rulebook
        self.schema = _schema()

    def _convert(self, fact: FactName, raw: str) -> Any:
        spec = fact_spec(fact)
        value = raw.strip()
        if not value:
            return None
        if spec.kind is FactKind.BOOLEAN:
            lowered = value.casefold()
            return True if lowered in ("true", "yes") else False if lowered in ("false", "no") else None
        if spec.kind in (FactKind.MONEY, FactKind.COUNT, FactKind.PERCENTAGE):
            number = _digits(value)
            if number is None or (spec.kind is FactKind.PERCENTAGE and number > 100):
                return None
            return number
        if spec.kind is FactKind.CHOICE:
            lowered = value.casefold().replace(" ", "_")
            return lowered if lowered in spec.choices else None
        if spec.kind is FactKind.HSN:
            digits = re.sub(r"\D", "", value)
            return digits if 2 <= len(digits) <= 8 else None
        if spec.kind is FactKind.TEXT_LIST:
            items = [item.strip() for item in value.split(",") if item.strip()]
            if fact is FactName.INTER_STATE_DESTINATIONS:
                states = [self.rulebook.canonical_state(item) for item in items]
                if not items or any(state is None for state in states):
                    return None
                return sorted({s for s in states if s})
            return [item.title() if item.islower() else item for item in items] or None
        if fact is FactName.STATE:
            return self.rulebook.canonical_state(value)
        return value[:120]

    def extract(
        self,
        text: str,
        *,
        expected: FactName | None,
        known: KnownFacts,
        language: str | None,
    ) -> LlmExtraction:
        message = redact_text(" ".join(text.split()))[:1500]
        question = fact_spec(expected).label if expected else "none"
        prompt = (
            f"Current question to the user: {question}\n"
            f"Business State already known: {known.state or 'unknown'}\n"
            f"Language hint: {LANGUAGE_NAMES.get(language or '', 'unknown')}\n"
            f"User message:\n<<<\n{message}\n>>>"
        )
        response = self.model.generate_json(SYSTEM_PROMPT, prompt, self.schema)
        facts: dict[FactName, ExtractedFact] = {}
        dropped: list[str] = []
        for item in response.data.get("facts") or []:
            if not isinstance(item, dict):
                continue
            try:
                fact = FactName(str(item.get("fact")))
            except ValueError:
                continue
            if fact not in LLM_FACTS:
                continue
            evidence = str(item.get("evidence") or "")
            score = evidence_score(evidence, message)
            short_answer = expected is fact and len(message.split()) <= 4
            if score < MIN_EVIDENCE_RATIO and not short_answer:
                dropped.append(f"{fact.value}: evidence not found in the message")
                continue
            value = self._convert(fact, str(item.get("value") or ""))
            if value is None:
                dropped.append(f"{fact.value}: value could not be read")
                continue
            try:
                stated = float(item.get("confidence", 0.5))
            except (TypeError, ValueError):
                stated = 0.5
            confidence = round(min(max(stated, 0.0), MAX_LLM_CONFIDENCE) * max(score, 0.9 if short_answer else 0), 3)
            if confidence < MIN_KEPT_CONFIDENCE:
                dropped.append(f"{fact.value}: confidence too low")
                continue
            facts[fact] = ExtractedFact(fact, value, confidence, evidence=evidence, method="llm")
        for name in response.data.get("unknown") or []:
            if expected is not None and str(name) == expected.value and expected not in facts:
                facts[expected] = ExtractedFact(expected, declared_unknown=True, confidence=1.0, method="llm")
        return LlmExtraction(tuple(facts.values()), response, tuple(dropped))
