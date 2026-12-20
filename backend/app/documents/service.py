from __future__ import annotations

import re
import secrets
import threading
import time
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from functools import cached_property
from typing import TYPE_CHECKING, Any

from app.documents.errors import DocumentError
from app.documents.files import load_file
from app.documents.models import DOCUMENT_LABELS, DocumentType, ReadResult
from app.documents.ocr import OcrEngine
from app.documents.reader import DocumentReader
from app.domain.catalog import fact_spec
from app.engine.formatting import display_value
from app.schemas.conversation import DocumentUploadResponse
from app.schemas.documents import DocumentFact, DocumentField, DocumentIssue, DocumentReadStatus, DocumentView

if TYPE_CHECKING:
    from app.services.conversation_service import ConversationService

ACCEPTED = ["image/jpeg", "image/png", "image/webp", "application/pdf"]
TEXT_LAYER_CONFIDENCE = 0.97
UNREADABLE_CONFIDENCE = 0.35
REVIEW_CONFIDENCE = 0.65
POOR_FACT_CEILING = 0.55
MIN_TEXT_CHARS = 20


def utc_now() -> datetime:
    return datetime.now(UTC)


def safe_file_name(name: str | None) -> str | None:
    if not name:
        return None
    base = re.split(r"[\\/]", name)[-1]
    cleaned = "".join(
        char for char in base if char.isalnum() or char in ".- _" or unicodedata.category(char).startswith("M")
    ).strip()
    return cleaned[:80] or None


def quality_of(confidence: float) -> str:
    if confidence >= 0.8:
        return "good"
    if confidence >= 0.6:
        return "fair"
    return "poor"


class DocumentService:
    def __init__(
        self,
        conversations: ConversationService,
        ocr: OcrEngine | None,
        reader: DocumentReader,
        *,
        max_bytes: int = 8_000_000,
        max_pages: int = 3,
        max_concurrent: int = 2,
        wait_seconds: float = 20.0,
        clock: Callable[[], datetime] = utc_now,
        pdf_renderer: str | None = None,
    ) -> None:
        self.conversations = conversations
        self.ocr = ocr
        self.reader = reader
        self.max_bytes = max_bytes
        self.max_pages = max_pages
        self.wait_seconds = wait_seconds
        self.clock = clock
        self.pdf_renderer = pdf_renderer
        self._slots = threading.BoundedSemaphore(max_concurrent)

    @cached_property
    def ocr_available(self) -> bool:
        return self.ocr is not None and self.ocr.available()

    def status(self) -> DocumentReadStatus:
        languages = getattr(self.ocr, "languages", "")
        return DocumentReadStatus(
            available=self.ocr_available,
            reader=getattr(self.ocr, "name", "none"),
            languages=[language for language in languages.split("+") if language],
            max_bytes=self.max_bytes,
            max_pages=self.max_pages,
            per_session=self.conversations.max_documents,
            accepted=ACCEPTED,
            checklist_version=self.conversations.checklist.definition.version,
        )

    def analyze(
        self,
        session_id: str,
        data: bytes,
        *,
        declared: DocumentType | None = None,
        file_name: str | None = None,
    ) -> DocumentUploadResponse:
        self.conversations.ensure(session_id)
        if not data:
            raise DocumentError("document_unreadable", "The file is empty.")
        if len(data) > self.max_bytes:
            raise DocumentError("document_too_large", f"Upload a file under {self.max_bytes // 1_000_000} MB.")
        if not self._slots.acquire(timeout=self.wait_seconds):
            raise DocumentError("ocr_busy", "Many documents are being read right now. Please try again shortly.")
        try:
            document = self._read(data, declared, file_name)
        finally:
            self._slots.release()
        session = self.conversations.attach_document(session_id, document)
        return DocumentUploadResponse(document=document, session=session)

    def _read(self, data: bytes, declared: DocumentType | None, file_name: str | None) -> DocumentView:
        started = time.perf_counter()
        loaded = load_file(data, self.max_pages, self.pdf_renderer)
        if loaded.text_pages:
            text = "\n".join(loaded.text_pages)
            confidence = TEXT_LAYER_CONFIDENCE
            reader_name = "pdf-text"
        else:
            if not self.ocr_available or self.ocr is None:
                raise DocumentError("ocr_unavailable", "Reading photos of documents is not set up on this server.")
            results = [self.ocr.read(image) for image in loaded.images]
            text = "\n".join(result.text for result in results)
            weights = [max(len(result.text), 1) for result in results]
            confidence = round(sum(r.confidence * w for r, w in zip(results, weights, strict=True)) / sum(weights), 3)
            reader_name = self.ocr.name
        readable = len(text.strip()) >= MIN_TEXT_CHARS and confidence >= UNREADABLE_CONFIDENCE
        result = self.reader.read(text, declared) if readable else ReadResult(declared or DocumentType.UNKNOWN, 0)
        del text
        return self._view(
            result,
            declared,
            file_name,
            loaded.file_format,
            loaded.page_count,
            reader_name,
            confidence,
            readable,
            started,
        )

    def _view(
        self,
        result: ReadResult,
        declared: DocumentType | None,
        file_name: str | None,
        file_format: str,
        pages: int,
        reader_name: str,
        confidence: float,
        readable: bool,
        started: float,
    ) -> DocumentView:
        issues = [DocumentIssue(code=i.code, severity=i.severity, message=i.message) for i in result.issues]
        facts: list[DocumentFact] = []
        if not readable:
            status = "unreadable"
            issues.insert(
                0,
                DocumentIssue(
                    code="unreadable",
                    severity="problem",
                    message=(
                        "The document could not be read. Retake the photo flat, in good light, with all edges visible."
                    ),
                ),
            )
        else:
            ceiling = POOR_FACT_CEILING if confidence < REVIEW_CONFIDENCE else 1.0
            for item in result.facts:
                spec = fact_spec(item.fact)
                facts.append(
                    DocumentFact(
                        fact=item.fact,
                        label=spec.label,
                        value=item.value,
                        display=display_value(spec.kind.value, item.value),
                        confidence=round(min(item.confidence, ceiling), 2),
                        evidence=item.evidence,
                    )
                )
            needs_review = (
                confidence < REVIEW_CONFIDENCE
                or result.document_type is DocumentType.UNKNOWN
                or any(issue.severity != "info" for issue in issues)
            )
            status = "needs_review" if needs_review else "read"
        return DocumentView(
            id=secrets.token_urlsafe(9),
            document_type=result.document_type,
            label=DOCUMENT_LABELS[result.document_type],
            declared_type=declared,
            file_name=safe_file_name(file_name),
            file_format=file_format,
            pages=pages,
            reader=reader_name,
            read_confidence=confidence,
            quality=quality_of(confidence),
            status=status,
            fields=[
                DocumentField(key=f.key, label=f.label, value=f.value, confidence=f.confidence) for f in result.fields
            ],
            facts=facts,
            issues=issues,
            latency_ms=int((time.perf_counter() - started) * 1000),
            uploaded_at=self.clock(),
            stored=False,
        )


def build_document_service(settings: Any, conversations: ConversationService, rulebook: Any) -> DocumentService:
    from app.documents.ocr import TesseractOcr
    from app.services.conversation_service import india_today

    ocr = TesseractOcr(settings.ocr_languages, settings.ocr_timeout_seconds) if settings.ocr_enabled else None
    return DocumentService(
        conversations,
        ocr,
        DocumentReader(rulebook, india_today),
        max_bytes=settings.document_max_bytes,
        max_pages=settings.document_max_pages,
        max_concurrent=settings.ocr_max_concurrent,
    )
