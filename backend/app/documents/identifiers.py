from __future__ import annotations

import re

PAN_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{3})([ABCFGHJLPT])([A-Z])(\d{4})([A-Z])(?![A-Z0-9])")
AADHAAR_RE = re.compile(r"(?<!\d)([2-9]\d{3})[\s-]?(\d{4})[\s-]?(\d{4})(?!\d)")
IFSC_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{4})[0O]([A-Z0-9]{6})(?![A-Z0-9])")
ACCOUNT_RE = re.compile(r"(?<!\d)(\d{9,18})(?!\d)")
PIN_RE = re.compile(r"(?<!\d)([1-9]\d{2})\s?(\d{3})(?!\d)")

PAN_HOLDER_TYPES = {
    "P": "individual",
    "F": "firm",
    "C": "company",
    "H": "hindu_undivided_family",
    "A": "association_of_persons",
    "T": "trust",
    "B": "body_of_individuals",
    "L": "local_authority",
    "J": "artificial_juridical_person",
    "G": "government",
}

_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


def verhoeff_valid(digits: str) -> bool:
    if not digits.isdigit():
        return False
    check = 0
    for index, char in enumerate(reversed(digits)):
        check = _VERHOEFF_D[check][_VERHOEFF_P[index % 8][int(char)]]
    return check == 0


def find_pans(text: str) -> list[str]:
    return ["".join(match.groups()) for match in PAN_RE.finditer(text.upper())]


def pan_holder_type(pan: str) -> str:
    return PAN_HOLDER_TYPES.get(pan[3], "unknown")


def mask_pan(pan: str) -> str:
    return f"XXXXXX{pan[6:9]}{pan[9]}" if len(pan) == 10 else "XXXXXXXXXX"


def find_aadhaar_numbers(text: str) -> list[str]:
    found = []
    for match in AADHAAR_RE.finditer(text):
        digits = "".join(match.groups())
        if verhoeff_valid(digits):
            found.append(digits)
    return found


def mask_aadhaar(number: str) -> str:
    return f"XXXX XXXX {number[-4:]}"


def _branch_code(raw: str) -> str:
    return raw.replace("O", "0") if any(char.isdigit() for char in raw) else raw


def find_ifsc(text: str) -> list[str]:
    return [f"{m.group(1)}0{_branch_code(m.group(2))}" for m in IFSC_RE.finditer(text.upper())]


def mask_account(number: str) -> str:
    return f"{'X' * (len(number) - 4)}{number[-4:]}"


def find_pin_codes(text: str) -> list[str]:
    return [f"{m.group(1)}{m.group(2)}" for m in PIN_RE.finditer(text)]


_PAN_ANY_CASE = re.compile(PAN_RE.pattern, re.IGNORECASE)


def mask_identifiers(text: str) -> str:
    masked = _PAN_ANY_CASE.sub(lambda m: mask_pan("".join(m.groups()).upper()), text)
    masked = AADHAAR_RE.sub(lambda m: mask_aadhaar("".join(m.groups())), masked)
    return ACCOUNT_RE.sub(lambda m: mask_account(m.group(1)), masked)
