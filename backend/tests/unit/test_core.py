from __future__ import annotations

import json
import logging

import pytest

from app.core.logging import RedactingJsonFormatter
from app.core.rate_limit import TokenBucketLimiter
from app.core.redaction import redact, redact_text


def test_pan_and_aadhaar_are_masked() -> None:
    text = "PAN ABCDE1234F and Aadhaar 1234 5678 9012"
    masked = redact_text(text)
    assert "ABCDE1234F" not in masked
    assert "1234 5678 9012" not in masked
    assert "XXXXXX234F" in masked
    assert "XXXX XXXX 9012" in masked


def test_sensitive_keys_are_removed_recursively() -> None:
    payload = {"pan": "ABCDE1234F", "nested": [{"aadhaar_number": "123456789012", "note": "ok"}]}
    assert redact(payload) == {"pan": "[REDACTED]", "nested": [{"aadhaar_number": "[REDACTED]", "note": "ok"}]}


def test_log_formatter_redacts_message_and_extra_fields() -> None:
    record = logging.makeLogRecord({"msg": "uploaded PAN ABCDE1234F", "levelno": 20, "levelname": "INFO"})
    record.path = "/api/documents/123456789012"
    line = json.loads(RedactingJsonFormatter().format(record))
    assert "ABCDE1234F" not in line["message"]
    assert line["path"].endswith("XXXX XXXX 9012")


def test_rate_limiter_allows_burst_then_blocks_then_refills() -> None:
    now = [0.0]
    limiter = TokenBucketLimiter(per_minute=3, clock=lambda: now[0])
    assert [limiter.allow("a")[0] for _ in range(3)] == [True, True, True]
    allowed, retry_after = limiter.allow("a")
    assert not allowed
    assert retry_after == pytest.approx(20.0)
    assert limiter.allow("b")[0]
    now[0] = 20.0
    assert limiter.allow("a")[0]


def test_rate_limiter_evicts_when_full() -> None:
    now = [0.0]
    limiter = TokenBucketLimiter(per_minute=60, clock=lambda: now[0], max_keys=2)
    limiter.allow("a")
    limiter.allow("b")
    limiter.allow("c")
    assert len(limiter._buckets) == 2
