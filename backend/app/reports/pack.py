from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.documents.checklist import ChecklistItem
from app.domain.catalog import FactName, fact_spec
from app.domain.decision import Citation, DecisionStatus, RequirementResult, UnresolvedCaseResult, Verdict
from app.domain.facts import FactStatus, SourceType
from app.engine.formatting import display_value
from app.schemas.conversation import DRAFT_NOTICE, FactView, SessionView
from app.schemas.documents import DocumentView

FieldStatus = Literal["ready", "confirm", "missing", "on_portal"]

DISCLAIMERS = (
    "DRAFT ONLY. Nothing in this pack has been submitted to the GST portal or any government system.",
    "This is not a GST registration, approval or GSTIN. Only the GST department can grant registration.",
    "Results come from a published rulebook and the facts you gave. Check them with a chartered accountant or "
    "GST practitioner before you file.",
)

SOURCE_LABELS = {
    SourceType.SPOKEN: "Said in the conversation",
    SourceType.TYPED: "Typed in the conversation",
    SourceType.DOCUMENT: "Read from a document",
    SourceType.MANUAL_EDIT: "Corrected by you",
    SourceType.SEED: "Demo data",
}

STATUS_LABELS = {
    FactStatus.CONFIRMED: "Confirmed",
    FactStatus.UNCERTAIN: "Not sure",
    FactStatus.CONFLICTING: "Conflicting",
    FactStatus.PENDING: "Not asked yet",
}

VERDICT_LABELS = {
    Verdict.APPLICABLE: "Applies",
    Verdict.CONDITIONAL: "Applies if conditions are met",
    Verdict.NOT_APPLICABLE: "Does not apply",
    Verdict.UNRESOLVED: "Needs a professional's view",
}

POSSESSION = {"owned": "Own", "rented": "Leased / rented", "consent": "Consent", "shared": "Shared"}
ADDRESS_DOCUMENTS = ("utility_bill", "property_tax", "rent_agreement", "rent_undertaking", "consent_letter")


class PackFact(BaseModel):
    label: str
    value: str
    status: str
    source: str


class PackVerdict(BaseModel):
    id: str
    title: str
    verdict: Verdict
    verdict_label: str
    explanation: str
    conditions: list[str] = Field(default_factory=list)


class PackField(BaseModel):
    field: str
    value: str
    status: FieldStatus
    note: str | None = None


class PackSection(BaseModel):
    title: str
    fields: list[PackField]


class ReadinessSummary(BaseModel):
    ready: int
    confirm: int
    missing: int
    on_portal: int
    documents_ready: int
    documents_needed: int


class ReadinessPack(BaseModel):
    title: str = "GST registration readiness pack"
    subtitle: str = "FORM GST REG-01 · Proprietorship · Karigar Saathi"
    draft_notice: str = DRAFT_NOTICE
    disclaimers: list[str] = Field(default_factory=lambda: list(DISCLAIMERS))
    reference: str
    generated_at: datetime
    ruleset_version: str
    as_of: str
    status: DecisionStatus
    headline: str
    summary: str
    registration: PackVerdict
    options: list[PackVerdict]
    requirements: list[PackVerdict]
    facts: list[PackFact]
    checklist: list[ChecklistItem]
    reg01: list[PackSection]
    readiness: ReadinessSummary
    conflicts: list[str]
    unresolved: list[UnresolvedCaseResult]
    escalations: list[str]
    open_questions: list[str]
    citations: list[Citation]


def _verdict(result: RequirementResult) -> PackVerdict:
    return PackVerdict(
        id=result.id,
        title=result.title,
        verdict=result.verdict,
        verdict_label=VERDICT_LABELS[result.verdict],
        explanation=result.explanation,
        conditions=list(result.conditions),
    )


class _Facts:
    def __init__(self, facts: list[FactView]) -> None:
        self.by_name = {fact.name: fact for fact in facts}

    def view(self, name: FactName) -> FactView | None:
        return self.by_name.get(name)

    def confirmed(self, name: FactName) -> Any:
        fact = self.by_name.get(name)
        return fact.value if fact is not None and fact.status is FactStatus.CONFIRMED else None

    def status(self, name: FactName) -> FactStatus:
        fact = self.by_name.get(name)
        return fact.status if fact is not None else FactStatus.PENDING


def _field_from_fact(facts: _Facts, name: FactName, label: str, missing_note: str | None = None) -> PackField:
    fact = facts.view(name)
    if fact is None or fact.status is FactStatus.PENDING:
        return PackField(field=label, value="Not given yet", status="missing", note=missing_note)
    value = display_value(fact.kind.value, fact.value if fact.value is not None else fact.candidates or None)
    if fact.status is FactStatus.CONFIRMED:
        return PackField(field=label, value=value, status="ready")
    note = "Values disagree; resolve before filing." if fact.status is FactStatus.CONFLICTING else "Not certain yet."
    return PackField(field=label, value=value, status="confirm", note=note)


def _latest(documents: list[DocumentView], types: tuple[str, ...]) -> DocumentView | None:
    usable = [d for d in documents if d.document_type.value in types and d.status != "unreadable"]
    return usable[-1] if usable else None


def _document_field(document: DocumentView | None, key: str) -> str | None:
    if document is None:
        return None
    for item in document.fields:
        if item.key == key:
            return item.value
    return None


def _reason(facts: _Facts, registration: RequirementResult) -> PackField:
    reasons = []
    if facts.confirmed(FactName.INTER_STATE_SALES) is True:
        reasons.append("Inter-State supply")
    if facts.confirmed(FactName.ECOMMERCE_SALES) is True:
        reasons.append("Supplies through an e-commerce operator")
    if registration.verdict is Verdict.APPLICABLE and not reasons:
        reasons.append("Crossing the threshold")
    if registration.verdict is Verdict.NOT_APPLICABLE:
        return PackField(
            field="Reason to obtain registration",
            value="Voluntary basis, only if you choose to register",
            status="confirm",
            note="The rulebook found registration is not required on the facts given.",
        )
    if not reasons:
        return PackField(field="Reason to obtain registration", value="Not yet clear", status="missing")
    return PackField(
        field="Reason to obtain registration",
        value="; ".join(reasons),
        status="confirm",
        note="Suggested from your answers. Confirm the drop-down choice with your CA.",
    )


def _reg01(view: SessionView) -> list[PackSection]:
    facts = _Facts(view.facts)
    decision = view.decision
    documents = view.documents
    pan_document = _latest(documents, ("pan_card",))
    masked_pan = _document_field(pan_document, "pan")
    pan_available = facts.confirmed(FactName.PAN_AVAILABLE)
    if masked_pan:
        pan = PackField(field="PAN", value=f"{masked_pan} (enter the full PAN yourself)", status="on_portal")
    elif pan_available is True:
        pan = PackField(field="PAN", value="You have a PAN; enter it on the portal", status="on_portal")
    elif pan_available is False:
        pan = PackField(field="PAN", value="No PAN yet", status="missing", note="Apply for a PAN before you start.")
    else:
        pan = PackField(field="PAN", value="Not given yet", status="missing")
    part_a = PackSection(
        title="Part A",
        fields=[
            _field_from_fact(
                facts,
                FactName.OWNER_NAME,
                "Legal name of the business (as in PAN)",
                "For a proprietorship this is the proprietor's own name as printed on the PAN.",
            ),
            pan,
            PackField(
                field="Email address and mobile number",
                value="Enter on the portal; each is verified by an OTP sent to you",
                status="on_portal",
            ),
            _field_from_fact(facts, FactName.STATE, "State"),
            _field_from_fact(facts, FactName.DISTRICT, "District"),
        ],
    )
    options = {option.id: option for option in decision.options}
    composition = options.get("COMPOSITION")
    composition_field = (
        PackField(
            field="Option for composition",
            value=VERDICT_LABELS[composition.verdict],
            status="confirm" if composition.verdict is not Verdict.NOT_APPLICABLE else "ready",
            note=composition.explanation,
        )
        if composition
        else PackField(field="Option for composition", value="Not evaluated", status="missing")
    )
    business = PackSection(
        title="Part B · Business details",
        fields=[
            _field_from_fact(facts, FactName.BUSINESS_NAME, "Trade name (optional)")
            if facts.view(FactName.BUSINESS_NAME) is not None
            else PackField(
                field="Trade name (optional)", value="Optional; add one on the portal if you use it", status="on_portal"
            ),
            PackField(field="Constitution of business", value="Proprietorship", status="confirm"),
            composition_field,
            _reason(facts, decision.registration),
            PackField(field="Date of commencement of business", value="Enter on the portal", status="on_portal"),
        ],
    )
    address_document = _latest(documents, ADDRESS_DOCUMENTS)
    address = _document_field(address_document, "address")
    pin = _document_field(address_document, "pin_code")
    premises = facts.confirmed(FactName.PREMISES_STATUS)
    proof_items = [item for item in view.checklist.items if item.id.startswith("PPOB")] if view.checklist else []
    proof_ready = bool(proof_items) and all(item.status == "ready" for item in proof_items)
    place = PackSection(
        title="Part B · Principal place of business",
        fields=[
            PackField(
                field="Address",
                value=f"{address}{'' if not pin or pin in address else ', ' + pin}"
                if address
                else "Not read from a document yet",
                status="confirm" if address else "missing",
                note="Must match your proof of address exactly."
                if address
                else "Upload your latest bill or agreement.",
            ),
            PackField(
                field="Nature of possession of premises",
                value=POSSESSION.get(premises, "Not given yet") if premises else "Not given yet",
                status="ready" if premises else "missing",
            ),
            PackField(
                field="Proof of principal place of business",
                value=", ".join(f"{item.title}: {item.status.replace('_', ' ')}" for item in proof_items)
                or "See checklist",
                status="ready" if proof_ready else "missing",
            ),
        ],
    )
    goods = PackSection(
        title="Part B · Goods and services",
        fields=[
            _field_from_fact(facts, FactName.HSN_CODE, "HSN code of the main goods"),
            _field_from_fact(facts, FactName.PRODUCT_CATEGORY, "Description of goods"),
        ],
    )
    requirements = {requirement.id: requirement for requirement in decision.requirements}
    aadhaar = requirements.get("AADHAAR_AUTHENTICATION")
    bank_document = _latest(documents, ("bank_proof",))
    ifsc = _document_field(bank_document, "ifsc")
    account = _document_field(bank_document, "account")
    closing = PackSection(
        title="Part B · Authentication, bank and verification",
        fields=[
            PackField(
                field="Aadhaar authentication",
                value=aadhaar.explanation if aadhaar else "After filing, follow the authentication link you receive",
                status="on_portal",
            ),
            PackField(
                field="Bank account",
                value=" · ".join(part for part in (f"IFSC {ifsc}" if ifsc else None, account) if part)
                or "Optional now; due within 30 days of registration",
                status="confirm" if ifsc or account else "on_portal",
                note="Rule 10A: within 30 days of registration or before the first GSTR-1, whichever is earlier.",
            ),
            PackField(
                field="Verification",
                value="Signed by you on the portal with EVC or DSC. Karigar Saathi never submits anything.",
                status="on_portal",
            ),
        ],
    )
    return [part_a, business, place, goods, closing]


def _headline(view: SessionView) -> tuple[str, str]:
    decision = view.decision
    if decision.status is DecisionStatus.HUMAN_REVIEW:
        return (
            "A tax professional should review this before you act",
            "Some facts disagree or a question has no settled answer. The points for your CA are listed in this pack.",
        )
    if decision.status is DecisionStatus.INCOMPLETE:
        return (
            "More information is needed",
            "Answer the open questions in the app to get a result. The draft below shows what is ready so far.",
        )
    return (decision.pathway_label or "Result ready", decision.registration.explanation)


def build_pack(view: SessionView, generated_at: datetime) -> ReadinessPack:
    decision = view.decision
    reg01 = _reg01(view)
    statuses = [field.status for section in reg01 for field in section.fields]
    checklist = view.checklist.items if view.checklist else []
    needed = [item for item in checklist if item.need == "required"]
    headline, summary = _headline(view)
    citations: dict[tuple[str, str], Citation] = {}
    for citation in [*decision.citations, *(item.citation for item in checklist if item.citation)]:
        citations.setdefault((citation.notification, citation.clause), citation)
    conflicts = [
        f"{next((f.label for f in view.facts if f.name == conflict.fact), conflict.fact)}: "
        + " vs ".join(
            f"{display_value(fact_spec(conflict.fact).kind.value, item.value)} "
            f"({SOURCE_LABELS.get(item.source_type, item.source_type)})"
            for item in conflict.observations
        )
        for conflict in decision.conflicts
    ]
    return ReadinessPack(
        reference=hashlib.sha256(view.id.encode()).hexdigest()[:8].upper(),
        generated_at=generated_at,
        ruleset_version=decision.ruleset_version,
        as_of=decision.as_of.isoformat(),
        status=decision.status,
        headline=headline,
        summary=summary,
        registration=_verdict(decision.registration),
        options=[_verdict(option) for option in decision.options],
        requirements=[_verdict(requirement) for requirement in decision.requirements],
        facts=[
            PackFact(
                label=fact.label,
                value=display_value(fact.kind.value, fact.value) if fact.status is not FactStatus.PENDING else "–",
                status=STATUS_LABELS[fact.status],
                source=SOURCE_LABELS.get(fact.source_type, "–") if fact.source_type else "–",
            )
            for fact in view.facts
        ],
        checklist=checklist,
        reg01=reg01,
        readiness=ReadinessSummary(
            ready=statuses.count("ready"),
            confirm=statuses.count("confirm"),
            missing=statuses.count("missing"),
            on_portal=statuses.count("on_portal"),
            documents_ready=sum(1 for item in needed if item.status == "ready"),
            documents_needed=len(needed),
        ),
        conflicts=conflicts,
        unresolved=list(decision.unresolved_cases),
        escalations=[reason.message for reason in decision.escalation_reasons],
        open_questions=[question.label for question in decision.open_questions],
        citations=list(citations.values()),
    )
