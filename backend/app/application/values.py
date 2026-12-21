from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from app.application.definition import FormField
from app.documents.identifiers import PAN_RE, mask_pan
from app.extraction.phonetic import to_devanagari, transliterate

NAME_RE = re.compile(r"^[A-Za-z]+(?:[ .'\-]+[A-Za-z]+)*\.?$")
NON_LATIN_LETTER = re.compile(r"[^\W\d_A-Za-z]")
INDIC_SCRIPT = re.compile(r"[\u0900-\u0D7F]")
EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9\-]+(?:\.[a-z0-9\-]+)*\.[a-z]{2,}$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
HSN_RE = re.compile(r"^\d{4}(\d{2}){0,2}$")
SAC_RE = re.compile(r"^99\d{2}(\d{2})?$")
PIN_RE = re.compile(r"^[1-9]\d{5}$")
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
LANDLINE_RE = re.compile(r"^0\d{2,4}-?\d{6,8}$")
PASSPORT_RE = re.compile(r"^[A-Z0-9]{6,12}$")

TEXT_LIMIT = 160
NAME_LIMIT = 80
HSN_LIST_LIMIT = 4
EARLIEST = date(1900, 1, 1)
FUTURE_ALLOWANCE = timedelta(days=366)

_INDIC_DIGITS = {
    ord(char): str(index)
    for block in (0x0966, 0x09E6, 0x0A66, 0x0AE6, 0x0B66, 0x0BE6, 0x0C66, 0x0CE6, 0x0D66, 0x06F0, 0x0660)
    for index, char in enumerate(chr(block + offset) for offset in range(10))
}

_DIGIT_WORDS = {
    "zero": "0",
    "shunya": "0",
    "sunya": "0",
    "shoonya": "0",
    "oh": "0",
    "one": "1",
    "ek": "1",
    "two": "2",
    "do": "2",
    "three": "3",
    "teen": "3",
    "tin": "3",
    "four": "4",
    "char": "4",
    "chaar": "4",
    "five": "5",
    "paanch": "5",
    "panch": "5",
    "six": "6",
    "chhe": "6",
    "chhah": "6",
    "che": "6",
    "seven": "7",
    "saat": "7",
    "sat": "7",
    "eight": "8",
    "aath": "8",
    "ath": "8",
    "nine": "9",
    "nau": "9",
    "nao": "9",
    "शून्य": "0",
    "एक": "1",
    "दो": "2",
    "तीन": "3",
    "चार": "4",
    "पांच": "5",
    "पाँच": "5",
    "छह": "6",
    "छः": "6",
    "छे": "6",
    "सात": "7",
    "आठ": "8",
    "नौ": "9",
}
_REPEATERS = {"double": 2, "triple": 3, "डबल": 2, "ट्रिपल": 3}
_EMAIL_WORDS = (
    (re.compile(r"\s*(?:at the rate(?: of)?|at-the-rate|एट द रेट|ऐट द रेट)\s*", re.IGNORECASE), "@"),
    (re.compile(r"\s+(?:at)\s+", re.IGNORECASE), "@"),
    (re.compile(r"\s*(?:\bdot\b|डॉट)\s*", re.IGNORECASE), "."),
    (re.compile(r"\s*(?:\bunderscore\b|अंडरस्कोर)\s*", re.IGNORECASE), "_"),
    (re.compile(r"\s*(?:\bhyphen\b|\bdash\b)\s*", re.IGNORECASE), "-"),
)
_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
    "जनवरी": 1,
    "फरवरी": 2,
    "फ़रवरी": 2,
    "मार्च": 3,
    "अप्रैल": 4,
    "मई": 5,
    "जून": 6,
    "जुलाई": 7,
    "अगस्त": 8,
    "सितंबर": 9,
    "सितम्बर": 9,
    "अक्टूबर": 10,
    "अक्तूबर": 10,
    "नवंबर": 11,
    "नवम्बर": 11,
    "दिसंबर": 12,
    "दिसम्बर": 12,
}
_NUMERIC_DATE = re.compile(r"^(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4})$")
_NAMED_DATE = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]*([^\d\s,./\-]+)[\s\-/.,]*(\d{4})$", re.IGNORECASE)
_YES = {"yes", "y", "haan", "han", "ha", "haa", "ji", "ji haan", "hanji", "हाँ", "हां", "जी", "जी हाँ", "true"}
_NO = {"no", "n", "nahi", "nahin", "na", "nai", "नहीं", "नही", "ना", "false"}
_PAN_SEARCH = re.compile(r"[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]")
_IFSC_SEARCH = re.compile(r"[A-Z]{4}[0O][A-Z0-9]{6}")


class FieldValueError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Checked:
    value: Any
    note: str | None = None


def _clean(raw: Any) -> str:
    text = unicodedata.normalize("NFKC", str(raw)).translate(_INDIC_DIGITS)
    return " ".join(text.split())


def spoken_digits(text: str) -> str:
    tokens = re.findall(r"[^\s,.\-]+", _clean(text).casefold())
    out: list[str] = []
    repeat = 1
    for token in tokens:
        if token in _REPEATERS:
            repeat = _REPEATERS[token]
            continue
        piece = _DIGIT_WORDS.get(token, token if token.isdigit() else "")
        if piece:
            out.append(piece[0] * repeat + piece[1:] if repeat > 1 else piece)
        repeat = 1
    return "".join(out)


def spoken_email(text: str) -> str:
    value = _clean(text)
    for pattern, replacement in _EMAIL_WORDS:
        value = pattern.sub(replacement, value)
    return value.replace(" ", "").casefold().strip(".")


def romanise(text: str) -> str:
    def word(match: re.Match[str]) -> str:
        latin = transliterate(to_devanagari(match.group(0)))
        for long, short in (("aa", "a"), ("ee", "i"), ("oo", "u")):
            latin = latin.replace(long, short)
        return latin[:1].upper() + latin[1:]

    return re.sub(r"[\u0900-\u0D7F]+", word, text)


def from_speech(field: FormField, transcript: str) -> str:
    text = _clean(transcript).strip(" .!?।")
    kind = field.kind
    if kind in ("name", "text") and INDIC_SCRIPT.search(text):
        text = romanise(text)
    if kind == "name":
        return " ".join(part[:1].upper() + part[1:] for part in text.split())
    if kind in ("mobile", "pin", "aadhaar_last4", "account_last4", "landline", "hsn", "sac"):
        digits = spoken_digits(text)
        return digits or text
    if kind == "hsn_list":
        return ", ".join(spoken_digits(part) or part for part in re.split(r"[,;]| and | aur ", text) if part.strip())
    if kind == "email":
        return spoken_email(text)
    if kind in ("pan", "ifsc"):
        tokens = [_DIGIT_WORDS.get(token.casefold(), token) for token in re.findall(r"[A-Za-z0-9]+", text)]
        compact = "".join(tokens).upper()
        pattern = _PAN_SEARCH if kind == "pan" else _IFSC_SEARCH
        found = re.findall(f"(?=({pattern.pattern}))", compact)
        return found[-1] if found else compact
    return text


def _digits_only(raw: str) -> str:
    return re.sub(r"\D", "", raw)


def _parse_date(text: str) -> date:
    numeric = _NUMERIC_DATE.fullmatch(text)
    named = _NAMED_DATE.fullmatch(text)
    try:
        if numeric:
            return date(int(numeric.group(3)), int(numeric.group(2)), int(numeric.group(1)))
        if named:
            word = named.group(2).casefold()
            month = _MONTHS.get(word) or _MONTHS.get(word[:3])
            if month:
                return date(int(named.group(3)), month, int(named.group(1)))
    except ValueError as exc:
        raise FieldValueError("invalid_date", "This is not a valid date.") from exc
    raise FieldValueError("invalid_date", "Give the date as day, month and year, like 15/08/2019.")


def _date(raw: Any, today: date, *, birth: bool) -> date:
    if isinstance(raw, date):
        found = raw
    else:
        text = _clean(raw)
        iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
        if iso:
            try:
                found = date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
            except ValueError as exc:
                raise FieldValueError("invalid_date", "This is not a valid date.") from exc
        else:
            found = _parse_date(text)
    if found < EARLIEST:
        raise FieldValueError("invalid_date", "This date is too far in the past.")
    if birth and found >= today:
        raise FieldValueError("future_date", "A date of birth must be in the past.")
    if found > today + FUTURE_ALLOWANCE:
        raise FieldValueError("future_date", "This date is too far in the future.")
    return found


def _yes_no(raw: Any) -> str:
    if isinstance(raw, bool):
        return "yes" if raw else "no"
    text = _clean(raw).casefold().strip(" .!?।")
    if text in _YES:
        return "yes"
    if text in _NO:
        return "no"
    raise FieldValueError("invalid_choice", "Answer yes or no.")


def _choice(field: FormField, raw: Any) -> str:
    text = _clean(raw).casefold()
    for option in field.options:
        if text in (option.value.casefold(), option.label.casefold()):
            return option.value
    raise FieldValueError("invalid_choice", "Pick one of the listed options.")


def check_value(field: FormField, raw: Any, *, today: date, states: list[str]) -> Checked:
    kind = field.kind
    if kind in ("fixed",):
        raise FieldValueError("read_only", "This detail is filled in for you.")
    if kind == "multi":
        items = raw if isinstance(raw, list) else [part for part in re.split(r"[,;]", _clean(raw)) if part.strip()]
        values = []
        for item in items:
            value = _choice(field, item)
            if value not in values:
                values.append(value)
        if not values:
            raise FieldValueError("invalid_choice", "Pick at least one option.")
        return Checked(values)
    if kind == "hsn_list":
        items = raw if isinstance(raw, list) else re.split(r"[,;\s]+", _clean(raw))
        codes = []
        for item in items:
            code = _digits_only(str(item))
            if not code:
                continue
            if not HSN_RE.fullmatch(code):
                raise FieldValueError("invalid_hsn", "Each HSN code has 4, 6 or 8 digits.")
            if code not in codes:
                codes.append(code)
        if len(codes) > HSN_LIST_LIMIT:
            raise FieldValueError("too_many", "The portal takes at most 5 goods, so add up to 4 more codes.")
        return Checked(codes)
    if kind in ("yesno", "option"):
        return Checked(_yes_no(raw))
    if kind == "choice":
        return Checked(_choice(field, raw))
    if kind in ("date", "birth_date"):
        return Checked(_date(raw, today, birth=kind == "birth_date").isoformat())

    text = _clean(raw)
    if kind in ("name", "text") and NON_LATIN_LETTER.search(text):
        raise FieldValueError("use_english", "The GST portal takes English letters only. Type this in English.")
    if kind == "name":
        if len(text) > NAME_LIMIT:
            raise FieldValueError("too_long", "This name is too long.")
        if not NAME_RE.fullmatch(text):
            raise FieldValueError("invalid_name", "Use letters only, as printed on your PAN.")
        return Checked(text)
    if kind == "text":
        if len(text) > TEXT_LIMIT:
            raise FieldValueError("too_long", "Keep this under 160 characters.")
        if field.id == "passport":
            compact = text.replace(" ", "").upper()
            if not PASSPORT_RE.fullmatch(compact):
                raise FieldValueError("invalid_passport", "A passport number has 6 to 12 letters and digits.")
            return Checked(compact)
        return Checked(text)
    if kind == "state":
        lookup = {state.casefold(): state for state in states}
        match = lookup.get(text.casefold())
        if match is None:
            raise FieldValueError("unknown_state", "Pick a State from the list.")
        return Checked(match)
    if kind == "pan":
        pan = re.sub(r"[\s\-]", "", text).upper()
        match = PAN_RE.fullmatch(pan)
        if match is None:
            raise FieldValueError("invalid_pan", "A PAN has 5 letters, 4 digits and 1 letter, like ABCPE1234F.")
        if pan[3] != "P":
            raise FieldValueError("pan_not_individual", "A proprietor's PAN has P as the fourth letter.")
        return Checked(pan)
    if kind == "email":
        email = text.replace(" ", "").casefold()
        if not EMAIL_RE.fullmatch(email):
            raise FieldValueError("invalid_email", "This does not look like an email address.")
        return Checked(email)
    if kind == "mobile":
        digits = _digits_only(text)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if not MOBILE_RE.fullmatch(digits):
            raise FieldValueError(
                "invalid_mobile", "An Indian mobile number has 10 digits and starts with 6, 7, 8 or 9."
            )
        return Checked(digits)
    if kind == "landline":
        compact = re.sub(r"[\s()]", "", text)
        if not LANDLINE_RE.fullmatch(compact):
            raise FieldValueError("invalid_landline", "Give the STD code starting with 0, then the number.")
        return Checked(compact)
    if kind == "pin":
        digits = _digits_only(text)
        if not PIN_RE.fullmatch(digits):
            raise FieldValueError("invalid_pin", "A PIN code has 6 digits and does not start with 0.")
        return Checked(digits)
    if kind in ("aadhaar_last4", "account_last4"):
        digits = _digits_only(text)
        if len(digits) > 4 and (kind == "account_last4" or len(digits) == 12):
            return Checked(digits[-4:], note="trimmed")
        if len(digits) != 4:
            raise FieldValueError("invalid_last4", "Give only the last 4 digits.")
        return Checked(digits)
    if kind == "ifsc":
        code = re.sub(r"\s", "", text).upper()
        if len(code) == 11 and code[4] == "O":
            code = f"{code[:4]}0{code[5:]}"
        if not IFSC_RE.fullmatch(code):
            raise FieldValueError(
                "invalid_ifsc", "An IFSC has 11 characters: 4 letters, a zero, then 6 letters or digits."
            )
        return Checked(code)
    if kind == "hsn":
        code = _digits_only(text)
        if not HSN_RE.fullmatch(code):
            raise FieldValueError("invalid_hsn", "An HSN code has 4, 6 or 8 digits.")
        return Checked(code)
    if kind == "sac":
        code = _digits_only(text)
        if not SAC_RE.fullmatch(code):
            raise FieldValueError("invalid_sac", "A service code starts with 99 and has 4 or 6 digits.")
        return Checked(code)
    raise FieldValueError("unsupported", "This detail cannot be changed here.")


def mask(field: FormField, value: Any) -> str:
    if value is None:
        return ""
    if field.kind == "pan":
        return mask_pan(str(value))
    if field.kind == "aadhaar_last4":
        return f"XXXX XXXX {value}"
    if field.kind == "account_last4":
        return f"XXXXXXXX{value}"
    return str(value)
