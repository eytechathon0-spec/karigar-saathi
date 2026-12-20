from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.extraction.text import WORD_CHARS

UNITS: dict[str, int] = {
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "laakh": 100_000,
    "lakh rupaye": 100_000,
    "लाख": 100_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "cr": 10_000_000,
    "karod": 10_000_000,
    "करोड़": 10_000_000,
    "करोड": 10_000_000,
    "thousand": 1_000,
    "hazar": 1_000,
    "hazaar": 1_000,
    "hajar": 1_000,
    "हज़ार": 1_000,
    "हजार": 1_000,
    "k": 1_000,
    "l": 100_000,
}

NUMBER_WORDS: dict[str, Decimal] = {
    "dedh": Decimal("1.5"),
    "डेढ़": Decimal("1.5"),
    "dhai": Decimal("2.5"),
    "ढाई": Decimal("2.5"),
    "das": Decimal(10),
    "दस": Decimal(10),
    "pandrah": Decimal(15),
    "पंद्रह": Decimal(15),
    "bees": Decimal(20),
    "बीस": Decimal(20),
    "pachchis": Decimal(25),
    "पच्चीस": Decimal(25),
    "tees": Decimal(30),
    "तीस": Decimal(30),
    "chalis": Decimal(40),
    "chaalis": Decimal(40),
    "चालीस": Decimal(40),
    "pachas": Decimal(50),
    "pachaas": Decimal(50),
    "पचास": Decimal(50),
}

_ATTACHED_ONLY = frozenset({"k", "l"})
_CURRENCY = r"(?:₹|rs\.?|inr|rupees?|rupaye|रुपये|रुपए)"
_NUMBER = r"\d+(?:,\d+)*(?:\.\d+)?"
_WORDS = "|".join(sorted((re.escape(w) for w in NUMBER_WORDS), key=len, reverse=True))
_UNITS = "|".join(sorted((re.escape(u).replace(r"\ ", r"\s+") for u in UNITS), key=len, reverse=True))
_MONEY = re.compile(
    rf"(?<![{WORD_CHARS}])(?P<cur>{_CURRENCY}\s*)?(?P<num>{_NUMBER}|{_WORDS})(?P<gap>\s*)(?P<unit>{_UNITS})?(?![{WORD_CHARS}])"
)
_PERCENT = re.compile(
    rf"(?<![{WORD_CHARS}.])(?P<num>\d{{1,3}})\s*(?:%|percent|per\s+cent|pratishat|प्रतिशत|fisadi|feesadi)"
)
_PLAIN_NUMBER = re.compile(rf"(?<![{WORD_CHARS}.,])(?P<num>{_NUMBER})(?![{WORD_CHARS}])")


@dataclass(frozen=True)
class Amount:
    value: int
    start: int
    end: int
    explicit: bool
    text: str


def _to_decimal(raw: str) -> Decimal | None:
    if raw in NUMBER_WORDS:
        return NUMBER_WORDS[raw]
    try:
        return Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None


def find_amounts(text: str) -> list[Amount]:
    amounts: list[Amount] = []
    for match in _MONEY.finditer(text):
        number = _to_decimal(match.group("num"))
        if number is None:
            continue
        unit = match.group("unit")
        if unit is not None:
            unit_key = " ".join(unit.split())
            if unit_key in _ATTACHED_ONLY and match.group("gap"):
                unit = None
        currency = match.group("cur") is not None
        digits = match.group("num").replace(",", "").split(".")[0]
        if unit is not None:
            value = number * UNITS[" ".join(unit.split())]
        elif currency or (digits.isdigit() and len(digits) >= 5):
            value = number
        else:
            continue
        amounts.append(
            Amount(
                value=int(value.to_integral_value()),
                start=match.start(),
                end=match.end(),
                explicit=True,
                text=match.group(0).strip(),
            )
        )
    return amounts


def find_percentages(text: str) -> list[int]:
    return [int(m.group("num")) for m in _PERCENT.finditer(text) if int(m.group("num")) <= 100]


def find_plain_numbers(text: str) -> list[Decimal]:
    numbers = []
    for match in _PLAIN_NUMBER.finditer(text):
        value = _to_decimal(match.group("num"))
        if value is not None:
            numbers.append(value)
    for word, value in NUMBER_WORDS.items():
        if re.search(rf"(?<![{WORD_CHARS}]){re.escape(word)}(?![{WORD_CHARS}])", text):
            numbers.append(value)
    return numbers
