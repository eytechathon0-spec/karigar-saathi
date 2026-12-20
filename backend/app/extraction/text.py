from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

WORD_CHARS = r"\w\u0900-\u097F"
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_CLAUSE_SPLIT = re.compile(
    rf"[.!?;|\u0964\n]+(?!\d)|(?<![{WORD_CHARS}])(?:lekin|but|magar|however|लेकिन|मगर|परंतु)(?![{WORD_CHARS}])"
)
_SEGMENT_SPLIT = re.compile(rf",(?!\d)|(?<![{WORD_CHARS}])(?:aur|and|also|और|तथा|plus)(?![{WORD_CHARS}])")
_TOKEN = re.compile(rf"[{WORD_CHARS}₹%]+")

NEGATION_AFTER = frozenset({"nahi", "nahin", "nai", "nhi", "mat", "नहीं", "नही", "मत", "not"})
NEGATION_BEFORE = frozenset(
    {
        "not",
        "no",
        "never",
        "dont",
        "don't",
        "doesnt",
        "doesn't",
        "didnt",
        "didn't",
        "isnt",
        "isn't",
        "without",
        "bina",
        "बिना",
        "nahi",
        "nahin",
        "nai",
        "nhi",
        "नहीं",
        "नही",
    }
)
CLAUSE_VERBS = frozenset(
    {
        "hai",
        "hain",
        "hoon",
        "hu",
        "hun",
        "tha",
        "thi",
        "the",
        "है",
        "हैं",
        "हूँ",
        "हूं",
        "था",
        "bechta",
        "bechte",
        "bechti",
        "bhejta",
        "bhejte",
        "bhejti",
        "banata",
        "banate",
        "banati",
        "karta",
        "karte",
        "karti",
        "deta",
        "dete",
        "sell",
        "sells",
        "make",
        "makes",
        "send",
        "sends",
    }
)
NEGATION_WINDOW_AFTER = 6
UNKNOWN_WORDS = frozenset({"pata", "maloom", "malum", "पता", "मालूम", "idea", "sure", "know"})


@dataclass(frozen=True)
class Match:
    start: int
    end: int
    text: str


_CONTRACTION = re.compile(r"n't(?![\w])")


def normalize(text: str) -> str:
    converted = text.translate(_DEVANAGARI_DIGITS).replace("’", "'").replace("‘", "'")
    converted = converted.replace("₹", " ₹ ").casefold()
    converted = _CONTRACTION.sub(" not", converted)
    return " ".join(converted.split())


def clauses(text: str) -> list[str]:
    return [part.strip() for part in _CLAUSE_SPLIT.split(text) if part and part.strip()]


def segments(clause: str) -> list[str]:
    return [part.strip() for part in _SEGMENT_SPLIT.split(clause) if part and part.strip()]


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text)


def keyword_pattern(keywords: Iterable[str]) -> re.Pattern[str]:
    parts = []
    for keyword in sorted(set(keywords), key=len, reverse=True):
        stem = keyword.endswith("*")
        body = re.escape(keyword.rstrip("*")).replace(r"\ ", r"\s+")
        suffix = f"[{WORD_CHARS}]*" if stem else ""
        parts.append(f"{body}{suffix}")
    return re.compile(rf"(?<![{WORD_CHARS}])(?:{'|'.join(parts)})(?![{WORD_CHARS}])")


def find(pattern: re.Pattern[str], text: str) -> list[Match]:
    return [Match(m.start(), m.end(), m.group(0)) for m in pattern.finditer(text)]


def contains(pattern: re.Pattern[str], text: str) -> bool:
    return pattern.search(text) is not None


def _is_unknown_phrase(words: list[str], index: int) -> bool:
    neighbours = words[max(0, index - 1) : index + 2]
    return any(word in UNKNOWN_WORDS for word in neighbours)


def is_negated(segment: str, match: Match) -> bool:
    before = tokens(segment[: match.start])
    after = tokens(segment[match.end :])
    window_after = after[:NEGATION_WINDOW_AFTER]
    for index, word in enumerate(window_after):
        if word in NEGATION_AFTER and not _is_unknown_phrase(window_after, index):
            return True
        if word in CLAUSE_VERBS:
            break
    window_before = before[-3:]
    for index, word in enumerate(window_before):
        if word in NEGATION_BEFORE and not _is_unknown_phrase(window_before, index):
            return True
    return False


def negated_anywhere(segment: str) -> bool:
    words = tokens(segment)
    return any(
        (word in NEGATION_AFTER or word in NEGATION_BEFORE) and not _is_unknown_phrase(words, index)
        for index, word in enumerate(words)
    )
