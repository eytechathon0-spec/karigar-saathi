from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

from app.core.redaction import AADHAAR_PATTERN, PAN_PATTERN
from app.domain.catalog import FactKind, FactName, fact_spec
from app.engine.rulebook import Rulebook
from app.extraction import lexicon as lx
from app.extraction.money import find_amounts, find_percentages, find_plain_numbers
from app.extraction.places import Gazetteer, PlaceMention
from app.extraction.text import (
    Match,
    clauses,
    contains,
    find,
    is_negated,
    normalize,
    segments,
    tokens,
)

MAX_TEXT_LENGTH = 2000
KEYWORD_CONFIDENCE = 0.9
ANSWER_CONFIDENCE = 0.95
INFERRED_CONFIDENCE = 0.75
GUESS_CONFIDENCE = 0.5
CLOSED_SET_ACCEPT = 0.82
CLOSED_SET_SUGGEST = 0.72
CLOSED_SET_MARGIN = 0.08
CLOSED_SET_SHORT_WORDS = 3
FUZZY_ANSWER_WORDS = 6
CLOSED_SET_LONG_ACCEPT = 0.9
CLOSED_SET_CONFIDENCE = 0.85
SUGGESTION_CONFIDENCE = 0.4
PLACE_FACTS = frozenset(
    {FactName.STATE, FactName.DISTRICT, FactName.INTER_STATE_DESTINATIONS, FactName.INTER_STATE_SALES}
)
SHORT_ANSWER_TOKENS = 8

_FROM_WORDS = frozenset({"se", "से", "from"})
_TO_WORDS = frozenset({"ko", "tak", "को", "तक", "to"})
_IN_WORDS = frozenset({"mein", "me", "mai", "में", "in", "at"})
_NAME_STOPWORDS = frozenset({"hai", "है", "h", "and", "aur", "hoon", "hu", "hun"})
_OWNER_NAME = re.compile(
    r"(?:mera\s+naam|mera\s+name|my\s+name\s+is|मेरा\s+नाम)\s+(?:hai\s+|है\s+)?"
    r"([A-Za-z\u0900-\u097F]+(?:\s+[A-Za-z\u0900-\u097F]+){0,2})",
    re.IGNORECASE,
)
_BUSINESS_NAME = re.compile(
    r"(?:(?:firm|dukaan|dukan|shop|company|business|फर्म|दुकान)\s+(?:ka|ki|का|की)\s+(?:naam|name|नाम)"
    r"|(?:business|firm|shop|company)\s+name\s+is"
    r"|(?:firm|shop|business|company)\s+is\s+called)\s+(?:hai\s+|है\s+)?"
    r"([A-Za-z0-9&.\u0900-\u097F]+(?:\s+[A-Za-z0-9&.\u0900-\u097F]+){0,4})",
    re.IGNORECASE,
)
_HSN = re.compile(r"(?:hsn|एचएसएन)(?:\s*code)?\s*(?:is|hai|है|:|-|no\.?|number)?\s*(\d(?:[\d\s.]{0,10}\d)?)")


@dataclass(frozen=True)
class KnownFacts:
    state: str | None = None
    destinations: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExtractedFact:
    fact: FactName
    value: Any = None
    confidence: float = KEYWORD_CONFIDENCE
    declared_unknown: bool = False
    candidates: tuple[Any, ...] = ()
    evidence: str = ""
    closed_set: bool = False
    method: str = "rules"


@dataclass(frozen=True)
class ExtractionResult:
    facts: tuple[ExtractedFact, ...]

    def get(self, name: FactName | str) -> ExtractedFact | None:
        key = FactName(name)
        return next((item for item in self.facts if item.fact is key), None)

    @property
    def understood(self) -> bool:
        return bool(self.facts)


@dataclass
class _PlaceRole:
    mention: PlaceMention
    role: str
    negated: bool
    only: bool


@dataclass
class _Signals:
    hand_pos: bool = False
    hand_neg: bool = False
    machine_pos: bool = False
    machine_neg: bool = False
    both: bool = False
    percentage: int | None = None
    ecommerce_pos: bool = False
    ecommerce_neg: bool = False
    platforms: list[str] = field(default_factory=list)
    goods: bool = False
    services: bool = False
    job_work: bool = False
    inter_state_pos: bool = False
    inter_state_neg: bool = False
    places: list[_PlaceRole] = field(default_factory=list)
    evidence: dict[str, str] = field(default_factory=dict)


class RuleBasedExtractor:
    def __init__(self, rulebook: Rulebook) -> None:
        self.rulebook = rulebook
        self.gazetteer = Gazetteer(rulebook)

    def extract(
        self,
        text: str,
        *,
        expected: FactName | str | None = None,
        known: KnownFacts | None = None,
    ) -> ExtractionResult:
        expected = FactName(expected) if expected is not None else None
        original = " ".join(text.split())[:MAX_TEXT_LENGTH]
        normalized = normalize(original)
        known = known or KnownFacts()
        found: dict[FactName, ExtractedFact] = {}
        signals = _Signals()
        for clause in clauses(normalized):
            self._scan_clause(clause, original, expected, signals, found)
        self._finish_manufacturing(signals, found)
        self._finish_supply(signals, found)
        self._finish_ecommerce(signals, found)
        bare_place = expected is not None and expected not in PLACE_FACTS and _only_places(signals, normalized)
        self._finish_places(signals, known, None if bare_place else expected, found, ignore_unknown=bare_place)
        self._products(normalized, expected, found)
        self._identity(original, found)
        self._hsn(normalized, found)
        if expected is not None and expected not in found:
            contextual = self._contextual(expected, normalized, original)
            if contextual is not None:
                found[expected] = contextual
        if (
            expected in (FactName.STATE, FactName.INTER_STATE_DESTINATIONS)
            and expected in found
            and found[expected].value is not None
            and len(tokens(normalized)) <= FUZZY_ANSWER_WORDS
        ):
            found[expected] = replace(found[expected], closed_set=True)
        return ExtractionResult(tuple(found.values()))

    def _scan_clause(
        self,
        clause: str,
        original: str,
        expected: FactName | None,
        signals: _Signals,
        found: dict[FactName, ExtractedFact],
    ) -> None:
        parts = segments(clause)
        for segment in parts:
            self._scan_segment(segment, original, signals, found)
        self._money(clause, expected, found)
        self._places(clause, parts, original, signals)

    def _scan_segment(
        self,
        segment: str,
        original: str,
        signals: _Signals,
        found: dict[FactName, ExtractedFact],
    ) -> None:
        for match in find(lx.HANDMADE, segment):
            if is_negated(segment, match):
                signals.hand_neg = True
            else:
                signals.hand_pos = True
                signals.evidence.setdefault("manufacturing", segment)
                percentages = find_percentages(segment)
                if percentages:
                    signals.percentage = percentages[-1]
        for match in find(lx.MACHINE, segment):
            if is_negated(segment, match):
                signals.machine_neg = True
            else:
                signals.machine_pos = True
                signals.evidence.setdefault("manufacturing", segment)
        if contains(lx.BOTH, segment) and (contains(lx.HANDMADE, segment) or contains(lx.MACHINE, segment)):
            signals.both = True
        for match in [*find(lx.PLATFORM, segment), *find(lx.ONLINE, segment)]:
            if is_negated(segment, match):
                signals.ecommerce_neg = True
                continue
            signals.ecommerce_pos = True
            signals.evidence.setdefault("ecommerce", segment)
            platform = lx.ECOMMERCE_PLATFORMS.get(" ".join(match.text.split()))
            if platform and platform not in signals.platforms:
                signals.platforms.append(platform)
        for match in find(lx.JOB_WORK, segment):
            if not is_negated(segment, match):
                signals.job_work = True
        if contains(lx.GOODS_NOUNS, segment):
            signals.goods = True
        for match in find(lx.GOODS, segment):
            if not is_negated(segment, match):
                signals.goods = True
        for match in find(lx.SERVICES, segment):
            if not is_negated(segment, match):
                signals.services = True
        for match in find(lx.INTRA_ONLY, segment):
            if not is_negated(segment, match):
                signals.inter_state_neg = True
                signals.evidence.setdefault("inter_state", segment)
        for match in find(lx.INTER_STATE, segment):
            if is_negated(segment, match):
                signals.inter_state_neg = True
            else:
                signals.inter_state_pos = True
            signals.evidence.setdefault("inter_state", segment)
        self._documents(segment, original, found)
        self._existing_registration(segment, found)
        self._premises(segment, found)

    def _documents(self, segment: str, original: str, found: dict[FactName, ExtractedFact]) -> None:
        if PAN_PATTERN.search(original.upper()):
            found[FactName.PAN_AVAILABLE] = ExtractedFact(FactName.PAN_AVAILABLE, True, ANSWER_CONFIDENCE)
        elif not contains(lx.PAN_EXCLUDED, segment):
            value = _possession(segment, find(lx.PAN, segment))
            if value is not None:
                found[FactName.PAN_AVAILABLE] = ExtractedFact(FactName.PAN_AVAILABLE, value, evidence=segment)
        aadhaar_matches = find(lx.AADHAAR, segment)
        if AADHAAR_PATTERN.search(original):
            found[FactName.AADHAAR_AVAILABLE] = ExtractedFact(FactName.AADHAAR_AVAILABLE, True, ANSWER_CONFIDENCE)
        elif aadhaar_matches:
            value = _possession(segment, aadhaar_matches)
            if value is not None:
                found[FactName.AADHAAR_AVAILABLE] = ExtractedFact(FactName.AADHAAR_AVAILABLE, value, evidence=segment)
        if aadhaar_matches and contains(lx.MOBILE, segment):
            links = find(lx.MOBILE_LINK, segment)
            if links:
                linked = not any(is_negated(segment, link) for link in links)
                found[FactName.AADHAAR_MOBILE_LINKED] = ExtractedFact(
                    FactName.AADHAAR_MOBILE_LINKED, linked, evidence=segment
                )
                if linked and FactName.AADHAAR_AVAILABLE not in found:
                    found[FactName.AADHAAR_AVAILABLE] = ExtractedFact(
                        FactName.AADHAAR_AVAILABLE, True, INFERRED_CONFIDENCE, evidence=segment
                    )

    def _existing_registration(self, segment: str, found: dict[FactName, ExtractedFact]) -> None:
        matches = find(lx.GST_REGISTRATION, segment)
        if not matches or contains(lx.QUESTION_CUES, segment):
            return
        negated = any(is_negated(segment, m) for m in matches)
        if negated:
            value = False
        elif contains(lx.POSSESSION, segment) or any("gstin" in m.text for m in matches):
            value = True
        else:
            return
        found[FactName.EXISTING_GST_REGISTRATION] = ExtractedFact(
            FactName.EXISTING_GST_REGISTRATION, value, evidence=segment
        )

    def _premises(self, segment: str, found: dict[FactName, ExtractedFact]) -> None:
        if not contains(lx.PREMISES, segment):
            return
        if contains(lx.RENTED, segment):
            found[FactName.PREMISES_STATUS] = ExtractedFact(FactName.PREMISES_STATUS, "rented", evidence=segment)
        elif contains(lx.OWNED, segment):
            found[FactName.PREMISES_STATUS] = ExtractedFact(FactName.PREMISES_STATUS, "owned", evidence=segment)

    def _money(self, clause: str, expected: FactName | None, found: dict[FactName, ExtractedFact]) -> None:
        amounts = find_amounts(clause)
        if not amounts:
            return
        amount = amounts[-1].value
        monthly = contains(lx.MONTHLY_CUES, clause)
        tax = contains(lx.TAX_CUES, clause) and not contains(lx.TURNOVER_CUES, clause)
        if tax and (contains(lx.B2B_CUES, clause) or expected is FactName.B2B_MONTHLY_OUTPUT_TAX):
            found[FactName.B2B_MONTHLY_OUTPUT_TAX] = ExtractedFact(
                FactName.B2B_MONTHLY_OUTPUT_TAX, amount, KEYWORD_CONFIDENCE, evidence=clause
            )
            return
        turnover_cue = contains(lx.TURNOVER_CUES, clause)
        if contains(lx.PURCHASE_CUES, clause) and not contains(lx.STRONG_TURNOVER_CUES, clause):
            return
        if tax:
            return
        if turnover_cue or expected is FactName.ANNUAL_TURNOVER:
            if monthly:
                found[FactName.ANNUAL_TURNOVER] = ExtractedFact(
                    FactName.ANNUAL_TURNOVER, amount * 12, INFERRED_CONFIDENCE, evidence=clause
                )
            else:
                confidence = KEYWORD_CONFIDENCE if turnover_cue else ANSWER_CONFIDENCE
                found[FactName.ANNUAL_TURNOVER] = ExtractedFact(
                    FactName.ANNUAL_TURNOVER, amount, confidence, evidence=clause
                )

    def _places(self, clause: str, parts: list[str], original: str, signals: _Signals) -> None:
        mentions = self.gazetteer.find(clause, original)
        if not mentions:
            return
        only = contains(lx.ONLY, clause)
        cue_by_segment = [(segment, _segment_cues(segment)) for segment in parts]
        for mention in mentions:
            segment_index = _segment_index(clause, parts, mention)
            segment = parts[segment_index] if segment_index is not None else clause
            local = _local_match(segment, mention)
            negated = is_negated(segment, local) if local else False
            role = _role(segment, local, cue_by_segment, segment_index)
            signals.places.append(_PlaceRole(mention, role, negated, only))

    def _finish_manufacturing(self, signals: _Signals, found: dict[FactName, ExtractedFact]) -> None:
        evidence = signals.evidence.get("manufacturing", "")
        if signals.percentage is not None:
            found[FactName.HANDMADE_PERCENTAGE] = ExtractedFact(
                FactName.HANDMADE_PERCENTAGE, signals.percentage, evidence=evidence
            )
            method = "handmade" if signals.percentage >= 100 else "machine" if signals.percentage <= 0 else "mixed"
            found[FactName.MANUFACTURING_METHOD] = ExtractedFact(
                FactName.MANUFACTURING_METHOD, method, evidence=evidence
            )
            return
        if (signals.hand_pos and signals.machine_pos) or (signals.both and (signals.hand_pos or signals.machine_pos)):
            value, confidence = "mixed", KEYWORD_CONFIDENCE
        elif signals.hand_pos:
            value, confidence = "handmade", KEYWORD_CONFIDENCE
        elif signals.machine_pos:
            value, confidence = "machine", KEYWORD_CONFIDENCE
        elif signals.machine_neg:
            value, confidence = "handmade", INFERRED_CONFIDENCE
        elif signals.hand_neg:
            value, confidence = "machine", INFERRED_CONFIDENCE
        else:
            return
        found[FactName.MANUFACTURING_METHOD] = ExtractedFact(
            FactName.MANUFACTURING_METHOD, value, confidence, evidence=evidence
        )

    def _finish_supply(self, signals: _Signals, found: dict[FactName, ExtractedFact]) -> None:
        if signals.job_work:
            value = "job_work"
        elif signals.goods and signals.services:
            value = "mixed"
        elif signals.services:
            value = "services"
        elif signals.goods:
            value = "goods"
        else:
            return
        found[FactName.SUPPLY_CATEGORY] = ExtractedFact(FactName.SUPPLY_CATEGORY, value)

    def _finish_ecommerce(self, signals: _Signals, found: dict[FactName, ExtractedFact]) -> None:
        evidence = signals.evidence.get("ecommerce", "")
        if signals.ecommerce_pos:
            found[FactName.ECOMMERCE_SALES] = ExtractedFact(FactName.ECOMMERCE_SALES, True, evidence=evidence)
            if signals.platforms:
                found[FactName.MARKETPLACE_NAME] = ExtractedFact(
                    FactName.MARKETPLACE_NAME, list(signals.platforms), evidence=evidence
                )
        elif signals.ecommerce_neg:
            found[FactName.ECOMMERCE_SALES] = ExtractedFact(FactName.ECOMMERCE_SALES, False, evidence=evidence)

    def _finish_places(
        self,
        signals: _Signals,
        known: KnownFacts,
        expected: FactName | None,
        found: dict[FactName, ExtractedFact],
        *,
        ignore_unknown: bool = False,
    ) -> None:
        roles = [p for p in signals.places if not p.negated and not (ignore_unknown and p.role == "unknown")]
        if expected is FactName.STATE:
            roles = [_PlaceRole(p.mention, "location", p.negated, p.only) if p.role == "unknown" else p for p in roles]
        location = next((p for p in roles if p.role == "location"), None)
        location_confidence = KEYWORD_CONFIDENCE
        base_state = location.mention.state if location else known.state
        if location is None and base_state is None:
            fallback = next((p for p in roles if p.role in ("sales", "unknown")), None)
            if fallback is not None:
                location = fallback
                location_confidence = INFERRED_CONFIDENCE if fallback.role == "sales" else KEYWORD_CONFIDENCE
                base_state = fallback.mention.state
        if location is not None:
            found[FactName.STATE] = ExtractedFact(FactName.STATE, location.mention.state, location_confidence)
            if location.mention.district:
                found[FactName.DISTRICT] = ExtractedFact(
                    FactName.DISTRICT, location.mention.district, location_confidence
                )
        destinations: list[str] = []
        local_only = location is not None and location.role == "sales" and location.only
        for place in roles:
            if place is location:
                continue
            state = place.mention.state
            if place.role == "destination" or (place.role in ("sales", "unknown") and state != base_state):
                destinations.append(state)
            elif place.role == "sales" and state == base_state and place.only:
                local_only = True
        evidence = signals.evidence.get("inter_state", "")
        if destinations and base_state is None:
            merged = sorted(set(known.destinations) | set(destinations))
            found[FactName.INTER_STATE_DESTINATIONS] = ExtractedFact(FactName.INTER_STATE_DESTINATIONS, merged)
        elif base_state is not None:
            pool = set(destinations) | (set(known.destinations) if location is not None else set())
            other = sorted(state for state in pool if state != base_state)
            if other:
                found[FactName.INTER_STATE_SALES] = ExtractedFact(FactName.INTER_STATE_SALES, True, evidence=evidence)
                found[FactName.INTER_STATE_DESTINATIONS] = ExtractedFact(
                    FactName.INTER_STATE_DESTINATIONS, sorted(set(known.destinations) | set(other))
                )
                return
            if destinations:
                found[FactName.INTRA_STATE_SALES] = ExtractedFact(FactName.INTRA_STATE_SALES, True)
        if signals.inter_state_pos:
            found[FactName.INTER_STATE_SALES] = ExtractedFact(FactName.INTER_STATE_SALES, True, evidence=evidence)
        elif signals.inter_state_neg or local_only:
            found[FactName.INTER_STATE_SALES] = ExtractedFact(FactName.INTER_STATE_SALES, False, evidence=evidence)
            found[FactName.INTRA_STATE_SALES] = ExtractedFact(FactName.INTRA_STATE_SALES, True)

    def _products(self, normalized: str, expected: FactName | None, found: dict[FactName, ExtractedFact]) -> None:
        expanded = normalized
        for match in find(lx.GENERAL_PRODUCT, normalized):
            expanded = f"{expanded} {lx.GENERAL_PRODUCTS[' '.join(match.text.split())]}"
        item = self.rulebook.match_handicraft(expanded)
        if item is not None:
            present = sorted(
                {k.casefold() for k in item.keywords if k.casefold() in expanded},
                key=lambda k: expanded.find(k),
            )
            words = [k for k in present if not any(k != other and k in other for other in present)]
            found[FactName.PRODUCT_CATEGORY] = ExtractedFact(FactName.PRODUCT_CATEGORY, " ".join(words))
            return
        general = find(lx.GENERAL_PRODUCT, normalized)
        if general and expected is not FactName.PRODUCT_CATEGORY:
            found[FactName.PRODUCT_CATEGORY] = ExtractedFact(
                FactName.PRODUCT_CATEGORY, lx.GENERAL_PRODUCTS[" ".join(general[0].text.split())]
            )

    def _identity(self, original: str, found: dict[FactName, ExtractedFact]) -> None:
        owner = _OWNER_NAME.search(original)
        if owner:
            name = _clean_name(owner.group(1))
            if name:
                found[FactName.OWNER_NAME] = ExtractedFact(FactName.OWNER_NAME, name)
        business = _BUSINESS_NAME.search(original)
        if business:
            name = _clean_name(business.group(1), title=False)
            if name:
                found[FactName.BUSINESS_NAME] = ExtractedFact(FactName.BUSINESS_NAME, name)

    def _hsn(self, normalized: str, found: dict[FactName, ExtractedFact]) -> None:
        match = _HSN.search(normalized)
        if match:
            digits = re.sub(r"\D", "", match.group(1))
            if 2 <= len(digits) <= 8:
                found[FactName.HSN_CODE] = ExtractedFact(FactName.HSN_CODE, digits, ANSWER_CONFIDENCE)

    def _closest_place(self, expected: FactName, original: str, normalized: str) -> ExtractedFact | None:
        if contains(lx.YES, normalized) or contains(lx.NO, normalized):
            return None
        ranked = self.gazetteer.rank_states(original)
        if not ranked or ranked[0][1] < CLOSED_SET_SUGGEST:
            return None
        best, score = ranked[0]
        runner_up = ranked[1] if len(ranked) > 1 else None
        clear = runner_up is None or score - runner_up[1] >= CLOSED_SET_MARGIN
        if len(tokens(normalized)) > CLOSED_SET_SHORT_WORDS:
            if score >= CLOSED_SET_LONG_ACCEPT and clear:
                return ExtractedFact(
                    expected,
                    _wrap_place(expected, best),
                    CLOSED_SET_CONFIDENCE,
                    evidence=original.strip(),
                    closed_set=True,
                )
            return None
        if score >= CLOSED_SET_ACCEPT and clear:
            return ExtractedFact(
                expected, _wrap_place(expected, best), CLOSED_SET_CONFIDENCE, evidence=original.strip(), closed_set=True
            )
        options = [best] + ([runner_up[0]] if runner_up and runner_up[1] >= CLOSED_SET_SUGGEST else [])
        return ExtractedFact(
            expected,
            None,
            SUGGESTION_CONFIDENCE,
            candidates=tuple(_wrap_place(expected, state) for state in options),
            evidence=original.strip(),
        )

    def _contextual(self, expected: FactName, normalized: str, original: str) -> ExtractedFact | None:
        if contains(lx.UNKNOWN, normalized):
            return ExtractedFact(expected, declared_unknown=True, confidence=1.0)
        spec = fact_spec(expected)
        short = len(tokens(normalized)) <= SHORT_ANSWER_TOKENS
        if spec.kind is FactKind.BOOLEAN:
            if not short:
                return None
            if contains(lx.NO, normalized):
                return (
                    None if contains(lx.YES_STRICT, normalized) else ExtractedFact(expected, False, ANSWER_CONFIDENCE)
                )
            if contains(lx.YES, normalized):
                return ExtractedFact(expected, True, ANSWER_CONFIDENCE)
            return None
        if spec.kind is FactKind.CHOICE:
            for choice, words in lx.CHOICE_SYNONYMS.get(expected.value, {}).items():
                if contains(lx.keyword_pattern(words), normalized):
                    return ExtractedFact(expected, choice, ANSWER_CONFIDENCE)
            return None
        if spec.kind is FactKind.MONEY:
            return _money_answer(expected, normalized)
        if spec.kind is FactKind.PERCENTAGE:
            percentages = find_percentages(normalized)
            numbers = [int(n) for n in find_plain_numbers(normalized) if 0 <= n <= 100 and n == int(n)]
            values = percentages or numbers
            return ExtractedFact(expected, values[0], ANSWER_CONFIDENCE) if values else None
        if spec.kind is FactKind.COUNT:
            return _count_answer(expected, normalized)
        if spec.kind is FactKind.HSN:
            digits = re.sub(r"[\s.]", "", normalized)
            if digits.isdigit() and 2 <= len(digits) <= 8:
                return ExtractedFact(expected, digits, ANSWER_CONFIDENCE)
            return None
        if expected in (FactName.STATE, FactName.INTER_STATE_DESTINATIONS):
            return self._closest_place(expected, original, normalized)
        if spec.kind is FactKind.TEXT and expected is not FactName.STATE:
            cleaned = " ".join(original.split()).strip(" .,!?")
            if 2 <= len(cleaned) <= 80 and any(ch.isalpha() for ch in cleaned):
                return ExtractedFact(expected, cleaned, ANSWER_CONFIDENCE)
        return None


def _only_places(signals: _Signals, normalized: str) -> bool:
    if not signals.places:
        return False
    covered = sum(len(tokens(place.mention.text.casefold())) for place in signals.places)
    return len(tokens(normalized)) - covered <= 1


def _wrap_place(expected: FactName, state: str) -> Any:
    return state if expected is FactName.STATE else [state]


def _possession(segment: str, matches: list[Match]) -> bool | None:
    if not matches or contains(lx.QUESTION_CUES, segment):
        return None
    if any(is_negated(segment, m) for m in matches):
        return False
    if contains(lx.POSSESSION, segment):
        return True
    return None


def _segment_cues(segment: str) -> tuple[bool, bool, bool]:
    return (
        contains(lx.DESTINATION_CUES, segment),
        contains(lx.LOCATION_CUES, segment),
        contains(lx.SELL_CUES, segment),
    )


def _segment_index(clause: str, parts: list[str], mention: PlaceMention) -> int | None:
    for index, segment in enumerate(parts):
        if mention.text in segment:
            position = clause.find(segment)
            if position <= mention.start <= position + len(segment):
                return index
    for index, segment in enumerate(parts):
        if mention.text in segment:
            return index
    return None


def _local_match(segment: str, mention: PlaceMention) -> Match | None:
    position = segment.find(mention.text)
    if position < 0:
        return None
    return Match(position, position + len(mention.text), mention.text)


def _role(
    segment: str,
    local: Match | None,
    cue_by_segment: list[tuple[str, tuple[bool, bool, bool]]],
    index: int | None,
) -> str:
    if local is None:
        return "unknown"
    after = tokens(segment[local.end :])
    before = tokens(segment[: local.start])
    following = after[0] if after else ""
    previous = before[-1] if before else ""
    if following in _FROM_WORDS or previous == "from":
        return "location"
    if following in _TO_WORDS or previous == "to":
        return "destination"
    destination, location, selling = _segment_cues(segment)
    if not (destination or location or selling) and (following in _IN_WORDS or previous in _IN_WORDS):
        return "location"
    if not (destination or location or selling) and index is not None:
        for _, cues in cue_by_segment[index + 1 :]:
            if any(cues):
                destination, location, selling = cues
                break
    if destination and location:
        return "location" if following in _IN_WORDS else "destination"
    if destination:
        return "destination"
    if location:
        return "location"
    if selling:
        return "sales"
    if following in _IN_WORDS or previous in _IN_WORDS:
        return "location"
    return "unknown"


def _clean_name(raw: str, *, title: bool = True) -> str | None:
    words = []
    for word in raw.split():
        if word.casefold() in _NAME_STOPWORDS:
            break
        words.append(word)
    if not words:
        return None
    name = " ".join(words).strip(" .,")
    return name.title() if title and name.isascii() else name


def _money_answer(expected: FactName, normalized: str) -> ExtractedFact | None:
    amounts = find_amounts(normalized)
    monthly = contains(lx.MONTHLY_CUES, normalized) and expected is FactName.ANNUAL_TURNOVER
    if amounts:
        value = amounts[-1].value
        if monthly:
            return ExtractedFact(expected, value * 12, INFERRED_CONFIDENCE)
        return ExtractedFact(expected, value, ANSWER_CONFIDENCE)
    numbers = [n for n in find_plain_numbers(normalized) if n > 0]
    if not numbers:
        return None
    number = numbers[0]
    if number >= 1000:
        return ExtractedFact(expected, int(number), ANSWER_CONFIDENCE)
    guess = int(number * Decimal(100_000))
    return ExtractedFact(expected, None, GUESS_CONFIDENCE, candidates=(guess,))


def _count_answer(expected: FactName, normalized: str) -> ExtractedFact | None:
    if contains(lx.ZERO, normalized):
        return ExtractedFact(expected, 0, ANSWER_CONFIDENCE)
    numbers = [n for n in find_plain_numbers(normalized) if n == int(n) and 0 <= n <= 50]
    if numbers:
        return ExtractedFact(expected, int(numbers[0]), ANSWER_CONFIDENCE)
    if contains(lx.ONE, normalized):
        return ExtractedFact(expected, 1, ANSWER_CONFIDENCE)
    if contains(lx.TWO, normalized):
        return ExtractedFact(expected, 2, ANSWER_CONFIDENCE)
    if contains(lx.NO, normalized):
        return ExtractedFact(expected, 0, ANSWER_CONFIDENCE)
    return None
