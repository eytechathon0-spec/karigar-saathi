from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from datetime import date

from app.documents.dates import find_dates
from app.documents.identifiers import (
    ACCOUNT_RE,
    find_aadhaar_numbers,
    find_ifsc,
    find_pans,
    find_pin_codes,
    mask_aadhaar,
    mask_account,
    mask_identifiers,
    mask_pan,
    pan_holder_type,
)
from app.documents.models import DocumentType, ReadFact, ReadField, ReadIssue, ReadResult
from app.domain.catalog import FactName
from app.engine.formatting import format_inr_exact
from app.engine.rulebook import Rulebook
from app.extraction.money import find_amounts
from app.extraction.places import Gazetteer
from app.extraction.text import normalize

KEYWORDS: dict[DocumentType, tuple[str, ...]] = {
    DocumentType.PAN_CARD: (
        "income tax department",
        "permanent account number",
        "आयकर विभाग",
        "स्थायी लेखा संख्या",
        "e-permanent account",
    ),
    DocumentType.AADHAAR: (
        "aadhaar",
        "aadhar",
        "आधार",
        "unique identification authority",
        "uidai",
        "भारतीय विशिष्ट पहचान",
        "enrolment no",
    ),
    DocumentType.UTILITY_BILL: (
        "electricity",
        "बिजली",
        "विद्युत",
        "vidyut",
        "kwh",
        "units consumed",
        "consumer no",
        "consumer number",
        "account no",
        "उपभोक्ता",
        "power corporation",
        "pvvnl",
        "uppcl",
        "water bill",
        "jal kal",
        "जलकल",
        "meter",
        "due date",
        "bill date",
        "sanctioned load",
    ),
    DocumentType.PROPERTY_TAX: (
        "property tax",
        "house tax",
        "गृहकर",
        "भवन कर",
        "नगर निगम",
        "nagar nigam",
        "municipal corporation",
        "khata",
        "assessment year",
        "annual rental value",
    ),
    DocumentType.RENT_AGREEMENT: (
        "rent agreement",
        "lease agreement",
        "lease deed",
        "किरायानामा",
        "किराया अनुबंध",
        "lessor",
        "lessee",
        "landlord",
        "tenant",
        "किरायेदार",
        "मकान मालिक",
        "monthly rent",
        "security deposit",
    ),
    DocumentType.RENT_UNDERTAKING: (
        "undertaking",
        "annexure v",
        "annexure-v",
        "no rent agreement",
        "without a rent agreement",
        "वचनपत्र",
    ),
    DocumentType.CONSENT_LETTER: (
        "consent letter",
        "consent for use of premises",
        "no objection",
        "annexure vi",
        "annexure-vi",
        "सहमति पत्र",
        "अनापत्ति",
        "noc",
    ),
    DocumentType.BANK_PROOF: (
        "ifsc",
        "cancelled",
        "cheque",
        "passbook",
        "पासबुक",
        "a/c no",
        "account statement",
        "statement of account",
        "branch",
        "bank",
        "बैंक",
    ),
    DocumentType.SALES_REGISTER: (
        "sales register",
        "sales book",
        "sales summary",
        "बिक्री रजिस्टर",
        "बिक्री",
        "total sales",
        "gross sales",
        "invoice no",
        "turnover",
        "grand total",
        "party name",
    ),
}

NAME_LABEL = re.compile(r"(?<![a-z])(name|नाम)(?![a-z])", re.IGNORECASE)
NOT_OWN_NAME = re.compile(r"father|पिता|mother|माता|husband|पति|bank|branch", re.IGNORECASE)
ADDRESS_LABEL = re.compile(r"(?<![a-z])(address|addr\.?|पता|premises|परिसर)(?![a-z])", re.IGNORECASE)
LABELLED = re.compile(r"^[^:]{2,40}:")
UPPER_NAME = re.compile(r"^[A-Z][A-Z .']{2,48}$")
DISTRICT_LABEL = re.compile(
    r"(?:district|distt\.?|dist\.?|जिला|जनपद)\s*[:\-]?\s*([A-Za-z\u0900-\u097F]{3,30})", re.IGNORECASE
)
BILL_DATE_LABEL = re.compile(
    r"bill\s*date|date\s*of\s*bill|bill\s*dt|issue\s*date|बिल\s*दिनांक|बिल\s*तिथि", re.IGNORECASE
)
VALID_TO_LABEL = re.compile(r"valid\s*(?:till|upto|up to|to)|expir|ending\s*on|till|तक", re.IGNORECASE)
RENT_LABEL = re.compile(r"rent|किराया", re.IGNORECASE)
TOTAL_LABEL = re.compile(r"grand\s*total|total|कुल|net\s*sales|turnover|योग", re.IGNORECASE)
YEAR_RANGE = re.compile(r"(?<!\d)(20\d{2})\s*[-–/]\s*(20\d{2}|\d{2})(?!\d)")
REGISTERED = re.compile(r"sub[\s-]*registrar|registered\s+(?:at|with|before)|उप\s*निबंधक|पंजीकृत", re.IGNORECASE)
ADDRESS_STOP = re.compile(
    r"rent|valid|date|bill|due|units|amount|consumer|meter|tariff|load|signature|witness|किराया|दिनांक|तिथि",
    re.IGNORECASE,
)
ACCOUNT_LABEL = re.compile(r"a/?c|account|खाता", re.IGNORECASE)

UTTARAKHAND_PREFIXES = frozenset({"246", "247", "248", "249", "263"})
PIN_STATES: dict[str, str] = {
    "11": "Delhi",
    "12": "Haryana",
    "13": "Haryana",
    "14": "Punjab",
    "15": "Punjab",
    "17": "Himachal Pradesh",
    "30": "Rajasthan",
    "31": "Rajasthan",
    "32": "Rajasthan",
    "33": "Rajasthan",
    "34": "Rajasthan",
    "36": "Gujarat",
    "37": "Gujarat",
    "38": "Gujarat",
    "39": "Gujarat",
    "40": "Maharashtra",
    "41": "Maharashtra",
    "42": "Maharashtra",
    "43": "Maharashtra",
    "44": "Maharashtra",
    "45": "Madhya Pradesh",
    "46": "Madhya Pradesh",
    "47": "Madhya Pradesh",
    "48": "Madhya Pradesh",
    "49": "Chhattisgarh",
    "56": "Karnataka",
    "57": "Karnataka",
    "58": "Karnataka",
    "59": "Karnataka",
    "60": "Tamil Nadu",
    "61": "Tamil Nadu",
    "62": "Tamil Nadu",
    "63": "Tamil Nadu",
    "64": "Tamil Nadu",
    "67": "Kerala",
    "68": "Kerala",
    "69": "Kerala",
    "70": "West Bengal",
    "71": "West Bengal",
    "72": "West Bengal",
    "73": "West Bengal",
    "74": "West Bengal",
    "75": "Odisha",
    "76": "Odisha",
    "77": "Odisha",
    "78": "Assam",
}
UP_PREFIXES = frozenset(str(code) for code in range(20, 29))
BILL_MAX_AGE_DAYS = 62


def classify(text: str) -> tuple[DocumentType, int]:
    lowered = text.casefold()
    scores: Counter[DocumentType] = Counter()
    for document_type, words in KEYWORDS.items():
        scores[document_type] = sum(1 for word in words if _has_word(lowered, word))
    if find_pans(text):
        scores[DocumentType.PAN_CARD] += 2
    if find_aadhaar_numbers(text):
        scores[DocumentType.AADHAAR] += 2
    if find_ifsc(text):
        scores[DocumentType.BANK_PROOF] += 2
    if scores[DocumentType.RENT_UNDERTAKING] and scores[DocumentType.RENT_AGREEMENT]:
        scores[DocumentType.RENT_UNDERTAKING] += 1
    best, score = max(scores.items(), key=lambda item: (item[1], -list(KEYWORDS).index(item[0])))
    return (best, score) if score >= 2 else (DocumentType.UNKNOWN, score)


def _has_word(lowered: str, word: str) -> bool:
    if word.isascii():
        return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", lowered) is not None
    return word in lowered


def state_from_pin(pin: str) -> str | None:
    if pin[:3] in UTTARAKHAND_PREFIXES:
        return "Uttarakhand"
    if pin[:2] in UP_PREFIXES:
        return "Uttar Pradesh"
    return PIN_STATES.get(pin[:2])


def _lines(text: str) -> list[str]:
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def _value_after_label(lines: list[str], label: re.Pattern[str], exclude: re.Pattern[str] | None = None) -> str | None:
    for index, line in enumerate(lines):
        match = label.search(line)
        if not match or (exclude and exclude.search(line)):
            continue
        rest = line[match.end() :].lstrip(" :/-|").strip()
        rest = re.sub(r"^(name|नाम)\s*[:/\-]?\s*", "", rest, flags=re.IGNORECASE).strip()
        if len(rest) >= 3 and not LABELLED.match(rest):
            return rest
        if index + 1 < len(lines) and not LABELLED.match(lines[index + 1]):
            return lines[index + 1]
    return None


def _address(lines: list[str]) -> str | None:
    for index, line in enumerate(lines):
        match = ADDRESS_LABEL.search(line)
        if not match:
            continue
        parts = [line[match.end() :].lstrip(" :/-|").strip()]
        for following in lines[index + 1 : index + 3]:
            if LABELLED.match(following) or ADDRESS_STOP.search(following):
                break
            parts.append(following)
        address = ", ".join(part for part in parts if part)
        if len(address) >= 8:
            return mask_identifiers(address)[:200]
    return None


def _clean_name(raw: str) -> str | None:
    name = re.sub(r"[^A-Za-z\u0900-\u097F .']", " ", raw)
    name = " ".join(name.split())
    if len(name) < 3 or len(name) > 60:
        return None
    return name.title() if name.isascii() else name


class DocumentReader:
    def __init__(self, rulebook: Rulebook, today: Callable[[], date]) -> None:
        self.gazetteer = Gazetteer(rulebook)
        self.today = today

    def read(self, text: str, declared: DocumentType | None = None) -> ReadResult:
        detected, score = classify(text)
        document_type = detected
        issues: list[ReadIssue] = []
        if declared and declared is not DocumentType.UNKNOWN:
            if detected is DocumentType.UNKNOWN:
                document_type = declared
            elif detected is not declared and score >= 3:
                issues.append(
                    ReadIssue(
                        "type_mismatch",
                        "warning",
                        "This looks like a different document from the one you chose. "
                        "It has been read as what it appears to be.",
                    )
                )
            else:
                document_type = declared
        readers = {
            DocumentType.PAN_CARD: self._pan,
            DocumentType.AADHAAR: self._aadhaar,
            DocumentType.UTILITY_BILL: self._utility_bill,
            DocumentType.PROPERTY_TAX: self._property_tax,
            DocumentType.RENT_AGREEMENT: self._rent_agreement,
            DocumentType.RENT_UNDERTAKING: self._undertaking,
            DocumentType.CONSENT_LETTER: self._consent,
            DocumentType.BANK_PROOF: self._bank,
            DocumentType.SALES_REGISTER: self._sales,
        }
        result = ReadResult(document_type, score)
        result.issues.extend(issues)
        reader = readers.get(document_type)
        if reader is None:
            result.issues.append(
                ReadIssue(
                    "type_unknown",
                    "problem",
                    "The document type could not be recognised. Choose the type and upload a clearer photo.",
                )
            )
            return result
        reader(text, _lines(text), result)
        return result

    def _pan(self, text: str, lines: list[str], result: ReadResult) -> None:
        pans = find_pans(text)
        if not pans:
            result.issues.append(
                ReadIssue("pan_not_found", "problem", "No PAN could be read. Retake the photo in good light.")
            )
            return
        pan = pans[0]
        holder = pan_holder_type(pan)
        result.fields.append(ReadField("pan", "PAN", mask_pan(pan), 0.9))
        result.fields.append(ReadField("pan_holder", "PAN holder type", holder.replace("_", " "), 0.9))
        result.facts.append(ReadFact(FactName.PAN_AVAILABLE, True, 0.9, f"PAN {mask_pan(pan)}"))
        if holder != "individual":
            result.issues.append(
                ReadIssue(
                    "pan_not_individual",
                    "warning",
                    "This PAN is not an individual's PAN. A proprietorship registers on the proprietor's own PAN.",
                )
            )
        name = self._pan_name(lines)
        if name:
            result.fields.append(ReadField("name", "Name", name, 0.7))
            result.facts.append(ReadFact(FactName.OWNER_NAME, name, 0.7, f"Name on PAN: {name}"))

    @staticmethod
    def _pan_name(lines: list[str]) -> str | None:
        for index, line in enumerate(lines):
            if NAME_LABEL.search(line) and not NOT_OWN_NAME.search(line):
                for candidate in lines[index + 1 : index + 3]:
                    if UPPER_NAME.match(candidate.strip()):
                        return _clean_name(candidate)
        for index, line in enumerate(lines):
            if "INCOME TAX" in line.upper():
                for candidate in lines[index + 1 : index + 4]:
                    upper = candidate.upper()
                    if UPPER_NAME.match(candidate.strip()) and "INDIA" not in upper and "GOVT" not in upper:
                        return _clean_name(candidate)
        return None

    def _aadhaar(self, text: str, lines: list[str], result: ReadResult) -> None:
        result.keep_text = False
        numbers = find_aadhaar_numbers(text)
        if numbers:
            masked = mask_aadhaar(numbers[0])
            result.fields.append(ReadField("aadhaar", "Aadhaar", masked, 0.9))
            result.facts.append(ReadFact(FactName.AADHAAR_AVAILABLE, True, 0.9, f"Aadhaar {masked}"))
        else:
            result.facts.append(ReadFact(FactName.AADHAAR_AVAILABLE, True, 0.7, "Aadhaar document uploaded"))
        result.issues.append(
            ReadIssue(
                "aadhaar_not_uploaded",
                "info",
                "Aadhaar is not uploaded with the GST application. It is used for authentication after you file. "
                "Only the last four digits were kept, and the file was not stored.",
            )
        )

    def _place(self, text: str, lines: list[str], result: ReadResult, address: str | None) -> None:
        mentions = self.gazetteer.find(normalize(text), text)
        states = Counter(mention.state for mention in mentions)
        districts = Counter(mention.district for mention in mentions if mention.district)
        pins = find_pin_codes(address or "") or find_pin_codes(text)
        if pins:
            result.fields.append(ReadField("pin_code", "PIN code", pins[0], 0.8))
        evidence = address or (mentions[0].text if mentions else "")
        if states:
            state = states.most_common(1)[0][0]
            result.fields.append(ReadField("state", "State", state, 0.8))
            result.facts.append(ReadFact(FactName.STATE, state, 0.8, f"Address: {evidence}"[:160]))
        elif pins and (state := state_from_pin(pins[0])):
            result.fields.append(ReadField("state", "State", state, 0.65))
            result.facts.append(ReadFact(FactName.STATE, state, 0.65, f"PIN code {pins[0]}"))
        district = districts.most_common(1)[0][0] if districts else None
        if district is None:
            match = DISTRICT_LABEL.search(text)
            district = _clean_name(match.group(1)) if match else None
        if district:
            result.fields.append(ReadField("district", "District", district, 0.7))
            result.facts.append(ReadFact(FactName.DISTRICT, district, 0.7, f"Address: {evidence}"[:160]))

    def _common_address(self, text: str, lines: list[str], result: ReadResult) -> None:
        name = _value_after_label(lines, NAME_LABEL, NOT_OWN_NAME)
        if name and (clean := _clean_name(name)):
            result.fields.append(ReadField("name", "Name", clean, 0.65))
        address = _address(lines)
        if address:
            result.fields.append(ReadField("address", "Address", address, 0.65))
        else:
            result.issues.append(
                ReadIssue(
                    "address_missing",
                    "warning",
                    "The full address could not be read. The address on the document must match the address in "
                    "your application.",
                )
            )
        self._place(text, lines, result, address)

    def _utility_bill(self, text: str, lines: list[str], result: ReadResult) -> None:
        self._common_address(text, lines, result)
        bill_date = self._labelled_date(text, BILL_DATE_LABEL)
        today = self.today()
        if bill_date is None:
            past = [item.value for item in find_dates(text) if item.value <= today]
            bill_date = max(past) if past else None
        if bill_date is None:
            result.issues.append(
                ReadIssue("bill_date_missing", "warning", "The bill date could not be read. Use the latest bill.")
            )
            return
        result.fields.append(ReadField("bill_date", "Bill date", bill_date.isoformat(), 0.75))
        age = (today - bill_date).days
        if age > BILL_MAX_AGE_DAYS:
            result.issues.append(
                ReadIssue(
                    "bill_old",
                    "warning",
                    f"This bill is {age} days old. Upload the latest bill; an old bill can lead to a query from "
                    "the officer.",
                )
            )

    def _property_tax(self, text: str, lines: list[str], result: ReadResult) -> None:
        self._common_address(text, lines, result)

    def _rent_agreement(self, text: str, lines: list[str], result: ReadResult) -> None:
        self._common_address(text, lines, result)
        result.facts.append(ReadFact(FactName.PREMISES_STATUS, "rented", 0.85, "Rent or lease agreement uploaded"))
        rent = self._rent_amount(lines)
        if rent:
            result.fields.append(ReadField("monthly_rent", "Rent", format_inr_exact(rent), 0.6))
        result.fields.append(
            ReadField(
                "registered",
                "Registered with the Sub-Registrar",
                "yes" if REGISTERED.search(text) else "not stated",
                0.6,
            )
        )
        valid_to = self._labelled_date(text, VALID_TO_LABEL)
        if valid_to:
            result.fields.append(ReadField("valid_to", "Valid until", valid_to.isoformat(), 0.6))
            if valid_to < self.today():
                result.issues.append(
                    ReadIssue(
                        "agreement_expired",
                        "warning",
                        "The agreement appears to have ended. Renew it, or use an undertaking in the Annexure V "
                        "format with the latest electricity or water bill.",
                    )
                )

    def _undertaking(self, text: str, lines: list[str], result: ReadResult) -> None:
        self._common_address(text, lines, result)
        result.facts.append(
            ReadFact(FactName.PREMISES_STATUS, "rented", 0.7, "Undertaking for premises without a rent agreement")
        )

    def _consent(self, text: str, lines: list[str], result: ReadResult) -> None:
        self._common_address(text, lines, result)
        result.facts.append(ReadFact(FactName.PREMISES_STATUS, "consent", 0.85, "Consent letter from the owner"))

    def _bank(self, text: str, lines: list[str], result: ReadResult) -> None:
        codes = find_ifsc(text)
        if codes:
            result.fields.append(ReadField("ifsc", "IFSC", codes[0], 0.85))
        accounts = [
            match.group(1) for line in lines if ACCOUNT_LABEL.search(line) for match in ACCOUNT_RE.finditer(line)
        ]
        if accounts:
            result.fields.append(ReadField("account", "Account number", mask_account(accounts[0]), 0.7))
        if not codes and not accounts:
            result.issues.append(
                ReadIssue("bank_details_missing", "warning", "The IFSC and account number could not be read.")
            )
        result.issues.append(
            ReadIssue(
                "bank_after_registration",
                "info",
                "Bank details are optional when you apply. They must be added within 30 days of registration, "
                "or before your first GSTR-1, whichever is earlier.",
            )
        )

    def _sales(self, text: str, lines: list[str], result: ReadResult) -> None:
        totals = [
            amount.value
            for line in lines
            if TOTAL_LABEL.search(line)
            for amount in find_amounts(normalize(line))
            if amount.value >= 1000
        ]
        period = YEAR_RANGE.search(text)
        if period:
            end = period.group(2)
            end = end if len(end) == 4 else period.group(1)[:2] + end
            result.fields.append(ReadField("period", "Financial year", f"{period.group(1)}-{end[-2:]}", 0.7))
        if not totals:
            result.issues.append(
                ReadIssue("total_not_found", "warning", "No total could be read. Make sure the total row is visible.")
            )
            return
        total = max(totals)
        result.fields.append(ReadField("total", "Total sales", format_inr_exact(total), 0.65))
        result.facts.append(
            ReadFact(
                FactName.ANNUAL_TURNOVER,
                total,
                0.7 if period else 0.6,
                f"Sales register total {format_inr_exact(total)}",
            )
        )
        result.issues.append(
            ReadIssue(
                "check_period",
                "info" if period else "warning",
                "Turnover means all sales on your PAN in a full financial year, including exempt and other-State "
                "sales. Check that this total covers that.",
            )
        )

    @staticmethod
    def _labelled_date(text: str, label: re.Pattern[str]) -> date | None:
        dates = find_dates(text)
        for match in label.finditer(text):
            following = [item for item in dates if 0 <= item.start - match.end() <= 40]
            if following:
                return following[0].value
        return None

    @staticmethod
    def _rent_amount(lines: list[str]) -> int | None:
        for line in lines:
            if RENT_LABEL.search(line):
                amounts = [
                    amount.value for amount in find_amounts(normalize(line)) if 500 <= amount.value <= 10_000_000
                ]
                if amounts:
                    return amounts[0]
        return None
