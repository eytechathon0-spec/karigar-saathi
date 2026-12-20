from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

UNKNOWN = "UNKNOWN"
_PUNCTUATION = re.compile(r"[^\w\s\u0900-\u097F\u0600-\u06FF\u0980-\u09FF\u0A80-\u0AFF\u0B80-\u0BFF\u0C00-\u0C7F]")


def normalize_transcript(text: str) -> str:
    folded = unicodedata.normalize("NFC", text).casefold().replace("\u0964", " ")
    return " ".join(_PUNCTUATION.sub(" ", folded).split())


def edit_distance(reference: Sequence[str], hypothesis: Sequence[str]) -> int:
    previous = list(range(len(hypothesis) + 1))
    for i, ref in enumerate(reference, start=1):
        current = [i] + [0] * len(hypothesis)
        for j, hyp in enumerate(hypothesis, start=1):
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ref != hyp))
        previous = current
    return previous[-1]


def word_error_rate(reference: str, hypothesis: str) -> float:
    ref = normalize_transcript(reference).split()
    hyp = normalize_transcript(hypothesis).split()
    if not ref:
        return 0.0 if not hyp else 1.0
    return edit_distance(ref, hyp) / len(ref)


def char_error_rate(reference: str, hypothesis: str) -> float:
    ref = list(normalize_transcript(reference).replace(" ", ""))
    hyp = list(normalize_transcript(hypothesis).replace(" ", ""))
    if not ref:
        return 0.0 if not hyp else 1.0
    return edit_distance(ref, hyp) / len(ref)


@dataclass
class FactScore:
    true_positive: int = 0
    false_positive: int = 0
    false_negative: int = 0

    @property
    def precision(self) -> float:
        denominator = self.true_positive + self.false_positive
        return self.true_positive / denominator if denominator else 1.0

    @property
    def recall(self) -> float:
        denominator = self.true_positive + self.false_negative
        return self.true_positive / denominator if denominator else 1.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0


@dataclass
class Scoreboard:
    per_fact: dict[str, FactScore] = field(default_factory=dict)
    exact_cases: int = 0
    total_cases: int = 0

    def add(self, expected: dict[str, Any], predicted: dict[str, Any]) -> list[str]:
        self.total_cases += 1
        problems = []
        for fact in sorted(set(expected) | set(predicted)):
            score = self.per_fact.setdefault(fact, FactScore())
            if fact in expected and fact in predicted and same(expected[fact], predicted[fact]):
                score.true_positive += 1
                continue
            if fact in predicted:
                score.false_positive += 1
                problems.append(
                    f"{fact}: got {predicted[fact]!r}" + (f", expected {expected[fact]!r}" if fact in expected else "")
                )
            if fact in expected:
                score.false_negative += 1
                if fact not in predicted:
                    problems.append(f"{fact}: missed, expected {expected[fact]!r}")
        if not problems:
            self.exact_cases += 1
        return problems

    @property
    def micro(self) -> FactScore:
        total = FactScore()
        for score in self.per_fact.values():
            total.true_positive += score.true_positive
            total.false_positive += score.false_positive
            total.false_negative += score.false_negative
        return total


def same(expected: Any, predicted: Any) -> bool:
    if isinstance(expected, bool) or isinstance(predicted, bool):
        return expected is predicted
    if isinstance(expected, (int, float)) and isinstance(predicted, (int, float)):
        return abs(expected - predicted) < 0.5
    return str(expected).casefold() == str(predicted).casefold()
