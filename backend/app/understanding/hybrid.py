from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace
from typing import Literal

from app.domain.catalog import FactName
from app.extraction import ExtractedFact, ExtractionResult, KnownFacts, RuleBasedExtractor
from app.understanding.base import LlmError
from app.understanding.llm_extractor import LlmFactExtractor

logger = logging.getLogger("karigar_saathi.understanding")

RULE_LANGUAGES = frozenset({"en", "hi", "hi-Latn"})
DISAGREEMENT_CONFIDENCE = 0.5
OTHER_SCRIPTS = re.compile(
    r"[\u0600-\u06FF\u0980-\u09FF\u0A00-\u0A7F\u0A80-\u0AFF\u0B00-\u0B7F\u0B80-\u0BFF\u0C00-\u0C7F\u0C80-\u0CFF\u0D00-\u0D7F]"
)
MIN_WORDS_FOR_FALLBACK = 3

LlmMode = Literal["auto", "always", "off"]


@dataclass(frozen=True)
class LlmUsage:
    model: str
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    error: str | None
    dropped: tuple[str, ...]


@dataclass(frozen=True)
class Understanding:
    result: ExtractionResult
    llm: LlmUsage | None


def _same(left: object, right: object) -> bool:
    if isinstance(left, (int, float)) and isinstance(right, (int, float)) and not isinstance(left, bool):
        return abs(left - right) <= max(1.0, 0.02 * max(abs(left), abs(right)))
    if isinstance(left, list) and isinstance(right, list):
        return sorted(map(str, left)) == sorted(map(str, right))
    return str(left).casefold() == str(right).casefold()


def merge(rules: tuple[ExtractedFact, ...], llm: tuple[ExtractedFact, ...]) -> tuple[ExtractedFact, ...]:
    merged: dict[FactName, ExtractedFact] = {item.fact: item for item in rules}
    for item in llm:
        current = merged.get(item.fact)
        if current is None:
            merged[item.fact] = item
            continue
        if current.declared_unknown or item.declared_unknown:
            continue
        if current.value is None or _same(current.value, item.value):
            merged[item.fact] = replace(
                current,
                value=item.value if current.value is None else current.value,
                confidence=max(current.confidence, item.confidence),
                method="both",
            )
            continue
        merged[item.fact] = ExtractedFact(
            item.fact,
            None,
            DISAGREEMENT_CONFIDENCE,
            candidates=(current.value, item.value),
            evidence=item.evidence,
            method="disagreement",
        )
    return tuple(merged.values())


class HybridExtractor:
    def __init__(self, rules: RuleBasedExtractor, llm: LlmFactExtractor | None, mode: LlmMode = "auto") -> None:
        self.rules = rules
        self.llm = llm if mode != "off" else None
        self.mode: LlmMode = mode if llm is not None else "off"

    @property
    def llm_available(self) -> bool:
        return self.llm is not None

    @property
    def model(self) -> str | None:
        return self.llm.model.model if self.llm else None

    def should_use_llm(self, text: str, result: ExtractionResult, language: str | None) -> bool:
        if self.llm is None:
            return False
        if self.mode == "always":
            return True
        if language and language not in RULE_LANGUAGES:
            return True
        if OTHER_SCRIPTS.search(text):
            return True
        return not result.understood and len(text.split()) >= MIN_WORDS_FOR_FALLBACK

    def extract(
        self,
        text: str,
        *,
        expected: FactName | None = None,
        known: KnownFacts | None = None,
        language: str | None = None,
    ) -> Understanding:
        known = known or KnownFacts()
        result = self.rules.extract(text, expected=expected, known=known)
        if not self.should_use_llm(text, result, language):
            return Understanding(result, None)
        if self.llm is None:
            return Understanding(result, None)
        try:
            extraction = self.llm.extract(text, expected=expected, known=known, language=language)
        except LlmError as exc:
            logger.warning("language model unavailable", extra={"code": exc.code})
            return Understanding(result, LlmUsage(self.llm.model.model, None, None, None, exc.code, ()))
        merged = merge(result.facts, extraction.facts)
        response = extraction.response
        return Understanding(
            ExtractionResult(merged),
            LlmUsage(
                response.model,
                response.latency_ms,
                response.input_tokens,
                response.output_tokens,
                None,
                extraction.dropped,
            ),
        )
