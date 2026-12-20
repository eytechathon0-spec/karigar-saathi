from __future__ import annotations

import re
from typing import Any

PAN_PATTERN = re.compile(r"\b([A-Z]{5})(\d{4})([A-Z])\b")
AADHAAR_PATTERN = re.compile(r"\b(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})\b")
SENSITIVE_KEYS = frozenset({"pan", "pan_number", "aadhaar", "aadhaar_number", "password", "api_key", "token"})


def redact_text(text: str) -> str:
    masked = PAN_PATTERN.sub(lambda m: f"XXXXXX{m.group(2)[-3:]}{m.group(3)}", text)
    return AADHAAR_PATTERN.sub(lambda m: f"XXXX XXXX {m.group(3)}", masked)


def redact(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {
            key: ("[REDACTED]" if str(key).casefold() in SENSITIVE_KEYS else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return type(value)(redact(item) for item in value)
    return value
