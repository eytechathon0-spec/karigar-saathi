from __future__ import annotations

import pytest

from app.engine.formatting import UNKNOWN_TEXT, format_inr, render


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (4_000_000, "₹40 lakh"),
        (2_500_000, "₹25 lakh"),
        (250_000, "₹2.5 lakh"),
        (15_000_000, "₹1.5 crore"),
        (75_000_000, "₹7.5 crore"),
        (166_666.67, "₹1.67 lakh"),
        (50_000, "₹50,000"),
        (999, "₹999"),
        (None, UNKNOWN_TEXT),
    ],
)
def test_format_inr(amount, expected: str) -> None:
    assert format_inr(amount) == expected


def test_render_fills_missing_values_safely() -> None:
    assert (
        render("Limit {threshold} for {state}", {"state": "Uttar Pradesh"}) == f"Limit {UNKNOWN_TEXT} for Uttar Pradesh"
    )


def test_render_collapses_whitespace() -> None:
    assert render("a\n   b  {x}", {"x": "c"}) == "a b c"
