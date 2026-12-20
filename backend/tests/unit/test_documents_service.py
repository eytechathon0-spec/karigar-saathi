from __future__ import annotations

import io
from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.errors import NotFoundError, UnprocessableError
from app.documents.checklist import ChecklistEvaluator, UploadedDocument, load_checklist
from app.documents.errors import DocumentError
from app.documents.models import DocumentType
from app.documents.ocr import OcrResult
from app.documents.reader import DocumentReader
from app.documents.service import DocumentService, safe_file_name
from app.domain.catalog import FactName
from app.domain.decision import DecisionStatus
from app.domain.facts import FactSheet, SourceType
from app.engine import evaluate_gst_pathway
from app.schemas.conversation import InputMode, TurnKind
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore
from tests.document_images import png_bytes

TODAY = date(2026, 12, 20)
SALES_TEXT = "SALES REGISTER FY 2025-26\nInvoice No Party Name Amount\nGrand Total Rs. 32,00,000.00"
BILL_TEXT = (
    "Electricity Bill PVVNL\nConsumer Name: MOHD SALIM\nAddress: 12 Peetal Basti\n"
    "Moradabad 244001\nBill Date: 01/12/2026 kWh"
)


class FakeOcr:
    name = "fake"
    languages = "eng+hin"

    def __init__(self, text: str, confidence: float = 0.9) -> None:
        self.text = text
        self.confidence = confidence
        self.calls = 0

    def available(self) -> bool:
        return True

    def read(self, image) -> OcrResult:
        self.calls += 1
        return OcrResult(self.text, self.confidence, self.name, 5)


def build(rulebook, ocr) -> tuple[ConversationService, DocumentService]:
    conversations = ConversationService(
        rulebook, SessionStore(ttl=timedelta(hours=1), max_sessions=10), today=lambda: TODAY, max_documents=3
    )
    documents = DocumentService(
        conversations,
        ocr,
        DocumentReader(rulebook, lambda: TODAY),
        max_bytes=2_000_000,
        clock=lambda: datetime(2026, 12, 20, tzinfo=UTC),
    )
    return conversations, documents


def text_pdf(lines: list[str]) -> bytes:
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for index, line in enumerate(lines):
        pdf.drawString(72, 760 - index * 18, line)
    pdf.save()
    return buffer.getvalue()


def test_checklist_follows_premises(rulebook) -> None:
    evaluator = ChecklistEvaluator(load_checklist())
    sheet = FactSheet()
    decision = evaluate_gst_pathway(sheet, as_of=TODAY, rulebook=rulebook)
    unknown = [item.id for item in evaluator.evaluate(sheet, decision, []).items]
    assert "PPOB_UNKNOWN" in unknown and "PPOB_OWNED" not in unknown
    sheet.observe(FactName.PREMISES_STATUS, "rented", source_type=SourceType.TYPED)
    rented = evaluator.evaluate(sheet, decision, [])
    ids = [item.id for item in rented.items]
    assert {"PPOB_RENT_AGREEMENT", "PPOB_RENT_OWNERSHIP"} <= set(ids) and "PPOB_UNKNOWN" not in ids
    assert all(item.citation is not None for item in rented.items if item.id != "TURNOVER_RECORDS")


def test_checklist_status_from_documents(rulebook) -> None:
    evaluator = ChecklistEvaluator(load_checklist())
    sheet = FactSheet()
    decision = evaluate_gst_pathway(sheet, as_of=TODAY, rulebook=rulebook)
    uploads = [
        UploadedDocument(id="a", document_type=DocumentType.PAN_CARD, status="read"),
        UploadedDocument(id="b", document_type=DocumentType.BANK_PROOF, status="needs_review"),
        UploadedDocument(id="c", document_type=DocumentType.SALES_REGISTER, status="unreadable"),
    ]
    items = {item.id: item for item in evaluator.evaluate(sheet, decision, uploads).items}
    assert items["PAN"].status == "ready" and items["PAN"].document_ids == ["a"]
    assert items["BANK"].status == "check"
    assert items["TURNOVER_RECORDS"].status == "optional"
    assert items["PPOB_UNKNOWN"].status == "missing"
    assert items["PHOTO"].status == "keep_ready"
    assert items["AADHAAR_AUTH"].status == "not_uploaded"


def test_photo_is_read_and_facts_wait_for_confirmation(rulebook) -> None:
    conversations, documents = build(rulebook, FakeOcr(BILL_TEXT))
    session = conversations.start()
    response = documents.analyze(session.id, png_bytes(["x"]), file_name="C:\\Users\\me\\bill<1>.png")
    document = response.document
    assert document.document_type is DocumentType.UTILITY_BILL
    assert document.status == "read" and document.quality == "good"
    assert document.file_name == "bill1.png" and document.stored is False
    assert [fact.fact for fact in document.facts] == [FactName.STATE, FactName.DISTRICT]
    assert response.session.documents[0].id == document.id
    state = next(fact for fact in response.session.facts if fact.name == FactName.STATE)
    assert state.status == "pending"


def test_applying_document_facts_records_their_source(rulebook) -> None:
    conversations, documents = build(rulebook, FakeOcr(BILL_TEXT))
    session = conversations.start()
    document = documents.analyze(session.id, png_bytes(["x"])).document
    turn = conversations.apply_document(session.id, document.id, [FactName.STATE])
    assert turn.turn.kind is TurnKind.DOCUMENT and turn.turn.document_id == document.id
    assert [fact.fact for fact in turn.turn.captured] == [FactName.STATE]
    state = next(fact for fact in turn.session.facts if fact.name == FactName.STATE)
    assert state.status == "confirmed" and state.source_type == "document"
    assert state.source_reference == f"document:{document.id}"
    stored = turn.session.documents[0]
    assert [fact.applied for fact in stored.facts] == [True, False]
    again = conversations.apply_document(session.id, document.id, None)
    assert [fact.fact for fact in again.turn.captured] == [FactName.DISTRICT]
    with pytest.raises(UnprocessableError):
        conversations.apply_document(session.id, document.id, None)


def test_register_total_that_disagrees_with_the_user_needs_review(rulebook) -> None:
    conversations, documents = build(rulebook, FakeOcr(SALES_TEXT))
    session = conversations.start()
    conversations.send_message(
        session.id, "Moradabad UP mein peetal ka saaman haath se banata hoon, turnover 15 lakh", InputMode.TYPED
    )
    document = documents.analyze(session.id, png_bytes(["x"])).document
    result = conversations.apply_document(session.id, document.id, None)
    turnover = next(fact for fact in result.session.facts if fact.name == FactName.ANNUAL_TURNOVER)
    assert turnover.status == "conflicting"
    assert result.session.decision.status is DecisionStatus.HUMAN_REVIEW


def test_pdf_text_layer_is_read_without_ocr(rulebook) -> None:
    ocr = FakeOcr("unused")
    conversations, documents = build(rulebook, ocr)
    session = conversations.start()
    pdf = text_pdf(["SALES REGISTER FY 2025-26", "Invoice No Party Name Amount", "Grand Total Rs. 9,50,000.00"])
    document = documents.analyze(session.id, pdf, declared=DocumentType.SALES_REGISTER).document
    assert ocr.calls == 0 and document.reader == "pdf-text"
    assert document.facts[0].value == 950000


def test_blurry_photo_is_unreadable(rulebook) -> None:
    conversations, documents = build(rulebook, FakeOcr("x1 ~~", confidence=0.2))
    session = conversations.start()
    document = documents.analyze(session.id, png_bytes(["x"])).document
    assert document.status == "unreadable" and document.facts == []
    assert document.issues[0].code == "unreadable"


def test_low_confidence_facts_stay_uncertain(rulebook) -> None:
    conversations, documents = build(rulebook, FakeOcr(BILL_TEXT, confidence=0.5))
    session = conversations.start()
    document = documents.analyze(session.id, png_bytes(["x"])).document
    assert document.status == "needs_review" and document.quality == "poor"
    assert all(fact.confidence <= 0.55 for fact in document.facts)
    result = conversations.apply_document(session.id, document.id, None)
    state = next(fact for fact in result.session.facts if fact.name == FactName.STATE)
    assert state.status == "uncertain"


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"", "document_unreadable"),
        (b"hello", "document_bad_format"),
        (b"\x89PNG\r\n\x1a\n" + b"0" * 3_000_000, "document_too_large"),
    ],
)
def test_bad_uploads_are_rejected(rulebook, data: bytes, code: str) -> None:
    conversations, documents = build(rulebook, FakeOcr("x"))
    session = conversations.start()
    with pytest.raises(DocumentError) as caught:
        documents.analyze(session.id, data)
    assert caught.value.code == code


def test_document_limit_and_removal(rulebook) -> None:
    conversations, documents = build(rulebook, FakeOcr(BILL_TEXT))
    session = conversations.start()
    ids = [documents.analyze(session.id, png_bytes(["x"])).document.id for _ in range(3)]
    with pytest.raises(UnprocessableError):
        documents.analyze(session.id, png_bytes(["x"]))
    view = conversations.discard_document(session.id, ids[0])
    assert [document.id for document in view.documents] == ids[1:]
    with pytest.raises(NotFoundError):
        conversations.discard_document(session.id, ids[0])


def test_ocr_missing_is_reported(rulebook) -> None:
    conversations, documents = build(rulebook, None)
    session = conversations.start()
    assert documents.status().available is False
    with pytest.raises(DocumentError) as caught:
        documents.analyze(session.id, png_bytes(["x"]))
    assert caught.value.code == "ocr_unavailable"


def test_file_names_are_sanitised() -> None:
    assert safe_file_name("../../etc/passwd") == "passwd"
    assert safe_file_name(None) is None
    assert safe_file_name("बिल फोटो.jpg") == "बिल फोटो.jpg"
