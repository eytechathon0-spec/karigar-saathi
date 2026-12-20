from __future__ import annotations

import re
from typing import Any

from app.extraction.money import find_amounts

_WORDS = {
    "manufacturing_method": [("handmade", r"haath|hath|हाथ|handmade|हैंडमेड"), ("machine", r"machine|मशीन")],
    "ecommerce_sales": [(True, r"amazon|flipkart|meesho|online|अमेज़न|ऑनलाइन")],
    "pan_available": [(True, r"\bpan\b|पैन")],
    "aadhaar_available": [(True, r"aadhaar|aadhar|आधार")],
    "existing_gst_registration": [(True, r"gst number|gstin")],
    "supply_category": [("goods", r"maal|saman|सामान|माल|banata|bechta|बनाता|बेचता")],
    "state": [("Uttar Pradesh", r"moradabad|मुरादाबाद|\bup\b")],
    "inter_state_sales": [(True, r"jaipur|delhi|दिल्ली|जयपुर|india|state")],
}


class KeywordBaseline:
    name = "Keyword baseline"

    def extract(
        self,
        text: str,
        expected_question: str | None = None,
        known_state: str | None = None,
        language: str | None = None,
    ) -> dict[str, Any]:
        lowered = text.casefold()
        found: dict[str, Any] = {}
        for fact, options in _WORDS.items():
            for value, pattern in options:
                if re.search(pattern, lowered):
                    found[fact] = value
                    break
        amounts = find_amounts(lowered)
        if amounts:
            found["annual_turnover"] = amounts[0].value
        return found
