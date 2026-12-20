from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.accounts.errors import AccountError
from app.accounts.security import TokenSigner, hash_pin, mask_phone, normalize_phone, validate_pin, verify_pin

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize("raw", ["9876543210", "+91 98765 43210", "09876543210", "91-9876-543-210"])
def test_phone_normalisation(raw: str) -> None:
    assert normalize_phone(raw) == "+919876543210"


@pytest.mark.parametrize("raw", ["12345", "5876543210", "98765432101", "abc"])
def test_invalid_phones(raw: str) -> None:
    with pytest.raises(AccountError) as error:
        normalize_phone(raw)
    assert error.value.code == "invalid_phone"


def test_phone_mask_hides_middle_digits() -> None:
    assert mask_phone("+919876543210") == "+91 98XXXXXX10"


@pytest.mark.parametrize(
    ("pin", "code"),
    [
        ("12", "invalid_pin"),
        ("12a4", "invalid_pin"),
        ("1111", "weak_pin"),
        ("1234", "weak_pin"),
        ("9876", "weak_pin"),
        ("123456", "weak_pin"),
    ],
)
def test_weak_or_invalid_pins(pin: str, code: str) -> None:
    with pytest.raises(AccountError) as error:
        validate_pin(pin)
    assert error.value.code == code


def test_pin_hash_round_trip() -> None:
    validate_pin("4827")
    stored = hash_pin("4827")
    assert stored.startswith("scrypt$")
    assert "4827" not in stored
    assert verify_pin("4827", stored)
    assert not verify_pin("4828", stored)
    assert not verify_pin("4827", "garbage")
    assert hash_pin("4827") != stored


def test_tokens() -> None:
    signer = TokenSigner(b"x" * 32, timedelta(hours=1))
    token, expires = signer.issue("user-1", NOW)
    assert expires == NOW + timedelta(hours=1)
    assert signer.verify(token, NOW + timedelta(minutes=59)) == "user-1"
    with pytest.raises(AccountError) as expired:
        signer.verify(token, NOW + timedelta(hours=2))
    assert expired.value.code == "token_expired"
    header, payload, signature = token.split(".")
    with pytest.raises(AccountError) as tampered:
        signer.verify(f"{header}.{payload}x.{signature}", NOW)
    assert tampered.value.code == "invalid_token"
    other = TokenSigner(b"y" * 32, timedelta(hours=1))
    with pytest.raises(AccountError):
        other.verify(token, NOW)
    with pytest.raises(AccountError):
        signer.verify("not-a-token", NOW)
    with pytest.raises(ValueError):
        TokenSigner(b"short", timedelta(hours=1))
