from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}

_NUMERIC = re.compile(r"(?<!\d)(\d{1,2})\s?[/.\-]\s?(\d{1,2})\s?[/.\-]\s?(\d{4}|\d{2})(?!\d)")
_NAMED = re.compile(
    r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]*(jan|feb|mar|apr|may|jun|jul|aug|sept|sep|oct|nov|dec)[a-z]*[\s\-/.,]*(\d{4}|\d{2})(?!\d)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FoundDate:
    value: date
    start: int
    end: int


def _year(raw: str) -> int:
    year = int(raw)
    return year + 2000 if year < 100 else year


def _build(day: int, month: int, year: int) -> date | None:
    try:
        found = date(year, month, day)
    except ValueError:
        return None
    return found if 1990 <= found.year <= 2100 else None


def find_dates(text: str) -> list[FoundDate]:
    found: list[FoundDate] = []
    for match in _NUMERIC.finditer(text):
        value = _build(int(match.group(1)), int(match.group(2)), _year(match.group(3)))
        if value:
            found.append(FoundDate(value, match.start(), match.end()))
    for match in _NAMED.finditer(text):
        value = _build(int(match.group(1)), MONTHS[match.group(2).lower()[:3]], _year(match.group(3)))
        if value:
            found.append(FoundDate(value, match.start(), match.end()))
    return sorted(found, key=lambda item: item.start)
