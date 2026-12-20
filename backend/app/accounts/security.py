from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timedelta

from app.accounts.errors import AccountError

_PHONE = re.compile(r"^[6-9]\d{9}$")
_PIN = re.compile(r"^\d{4,6}$")
_COMMON_PINS = frozenset({"1234", "4321", "123456", "654321", "121212", "123123", "112233", "1122", "2580", "0852"})
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not _PHONE.match(digits):
        raise AccountError("invalid_phone", "Enter a 10-digit Indian mobile number.")
    return f"+91{digits}"


def mask_phone(phone: str) -> str:
    digits = phone.removeprefix("+91")
    return f"+91 {digits[:2]}XXXXXX{digits[-2:]}" if len(digits) == 10 else "XXXXXXXXXX"


def validate_pin(pin: str) -> None:
    if not _PIN.match(pin or ""):
        raise AccountError("invalid_pin", "The PIN must be 4 to 6 digits.")
    ascending = "01234567890"
    descending = "98765432109"
    if len(set(pin)) == 1 or pin in ascending or pin in descending or pin in _COMMON_PINS:
        raise AccountError("weak_pin", "This PIN is too easy to guess. Choose another.")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_pin(pin: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(pin.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_pin(pin: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        candidate = hashlib.scrypt(pin.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), dklen=32)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, _unb64(digest))


class TokenSigner:
    def __init__(self, secret: bytes, ttl: timedelta) -> None:
        if len(secret) < 32:
            raise ValueError("The token secret must be at least 32 bytes.")
        self._secret = secret
        self.ttl = ttl

    def _sign(self, message: bytes) -> str:
        return _b64(hmac.new(self._secret, message, hashlib.sha256).digest())

    def issue(self, subject: str, now: datetime) -> tuple[str, datetime]:
        expires = now + self.ttl
        header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
        claims = {"sub": subject, "iat": int(now.timestamp()), "exp": int(expires.timestamp())}
        payload = _b64(json.dumps(claims, separators=(",", ":")).encode())
        signing_input = f"{header}.{payload}"
        return f"{signing_input}.{self._sign(signing_input.encode())}", expires

    def verify(self, token: str, now: datetime) -> str:
        try:
            header, payload, signature = token.split(".")
            if not hmac.compare_digest(signature, self._sign(f"{header}.{payload}".encode())):
                raise ValueError("signature")
            if json.loads(_unb64(header)).get("alg") != "HS256":
                raise ValueError("algorithm")
            claims = json.loads(_unb64(payload))
            if int(claims["exp"]) <= int(now.timestamp()):
                raise AccountError("token_expired", "Your sign-in has expired. Please sign in again.")
            return str(claims["sub"])
        except AccountError:
            raise
        except (ValueError, KeyError, TypeError) as exc:
            raise AccountError("invalid_token", "Please sign in again.") from exc
