from __future__ import annotations

import string
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

UNKNOWN_TEXT = "not yet confirmed"


def _trim(amount: Decimal) -> str:
    quantized = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    text = format(quantized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _indian_grouping(number: int) -> str:
    digits = str(number)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join([*groups, tail])


def format_inr(amount: int | float | None) -> str:
    if amount is None:
        return UNKNOWN_TEXT
    value = Decimal(str(amount))
    if value >= Decimal(10_000_000):
        return f"₹{_trim(value / Decimal(10_000_000))} crore"
    if value >= Decimal(100_000):
        return f"₹{_trim(value / Decimal(100_000))} lakh"
    return f"₹{_indian_grouping(int(value.to_integral_value(rounding=ROUND_HALF_UP)))}"


def format_inr_exact(amount: int) -> str:
    return f"₹{_indian_grouping(int(amount))}"


def display_value(kind: str, value: Any) -> str:
    if value is None:
        return UNKNOWN_TEXT
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if kind == "money" and isinstance(value, int | float):
        return format_inr_exact(int(value))
    if kind == "percentage" and isinstance(value, int | float):
        return f"{value:g}%"
    if isinstance(value, list | tuple):
        return ", ".join(str(item) for item in value)
    return str(value).replace("_", " ")


class _TemplateValues(dict):
    def __missing__(self, key: str) -> str:
        return UNKNOWN_TEXT


def render(template: str, values: dict[str, Any]) -> str:
    formatter = string.Formatter()
    return " ".join(formatter.vformat(template, (), _TemplateValues(values)).split())
