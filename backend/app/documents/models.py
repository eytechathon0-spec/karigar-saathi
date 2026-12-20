from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from app.domain.catalog import FactName


class DocumentType(StrEnum):
    PAN_CARD = "pan_card"
    AADHAAR = "aadhaar"
    UTILITY_BILL = "utility_bill"
    PROPERTY_TAX = "property_tax"
    RENT_AGREEMENT = "rent_agreement"
    RENT_UNDERTAKING = "rent_undertaking"
    CONSENT_LETTER = "consent_letter"
    BANK_PROOF = "bank_proof"
    SALES_REGISTER = "sales_register"
    UNKNOWN = "unknown"


DOCUMENT_LABELS: dict[DocumentType, str] = {
    DocumentType.PAN_CARD: "PAN card",
    DocumentType.AADHAAR: "Aadhaar",
    DocumentType.UTILITY_BILL: "Electricity or water bill",
    DocumentType.PROPERTY_TAX: "Property tax receipt or municipal khata",
    DocumentType.RENT_AGREEMENT: "Rent or lease agreement",
    DocumentType.RENT_UNDERTAKING: "Undertaking for premises without a rent agreement",
    DocumentType.CONSENT_LETTER: "Consent letter from the owner",
    DocumentType.BANK_PROOF: "Cancelled cheque, passbook or bank statement",
    DocumentType.SALES_REGISTER: "Sales register or sales summary",
    DocumentType.UNKNOWN: "Document",
}

Severity = Literal["info", "warning", "problem"]


@dataclass(frozen=True)
class ReadField:
    key: str
    label: str
    value: str
    confidence: float


@dataclass(frozen=True)
class ReadFact:
    fact: FactName
    value: Any
    confidence: float
    evidence: str


@dataclass(frozen=True)
class ReadIssue:
    code: str
    severity: Severity
    message: str


@dataclass
class ReadResult:
    document_type: DocumentType
    type_score: int
    fields: list[ReadField] = field(default_factory=list)
    facts: list[ReadFact] = field(default_factory=list)
    issues: list[ReadIssue] = field(default_factory=list)
    keep_text: bool = True
