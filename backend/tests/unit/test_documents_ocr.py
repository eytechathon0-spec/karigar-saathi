from __future__ import annotations

from datetime import date

import pytest

from app.documents.files import load_file
from app.documents.models import DocumentType
from app.documents.ocr import TesseractOcr, preprocess, skew_angle
from app.documents.reader import DocumentReader
from app.domain.catalog import FactName
from tests.document_images import BILL, CHEQUE, SALES, jpeg_bytes, render_page

pytest.importorskip("cv2")
pytest.importorskip("pytesseract")

OCR = TesseractOcr()
needs_tesseract = pytest.mark.skipif(not OCR.available(), reason="Tesseract with English and Hindi is not installed")


def test_preprocessing_straightens_a_tilted_page() -> None:
    import cv2
    import numpy as np

    tilted = cv2.cvtColor(np.asarray(render_page(BILL, angle=4)), cv2.COLOR_RGB2BGR)
    prepared = preprocess(tilted)
    assert prepared.ndim == 2 and max(prepared.shape) >= 2000
    assert abs(skew_angle(prepared)) < 1.5


@needs_tesseract
@pytest.mark.parametrize(
    ("lines", "kind", "fact", "value"),
    [
        (BILL, DocumentType.UTILITY_BILL, FactName.STATE, "Uttar Pradesh"),
        (SALES, DocumentType.SALES_REGISTER, FactName.ANNUAL_TURNOVER, 1840500),
    ],
)
def test_photos_are_read_end_to_end(rulebook, lines, kind, fact, value) -> None:
    loaded = load_file(jpeg_bytes(lines, angle=2), max_pages=3)
    text = OCR.read(loaded.images[0])
    assert text.confidence > 0.7
    result = DocumentReader(rulebook, lambda: date(2026, 12, 20)).read(text.text)
    assert result.document_type is kind
    assert {item.fact: item.value for item in result.facts}[fact] == value


@needs_tesseract
def test_cheque_details_are_masked(rulebook) -> None:
    loaded = load_file(jpeg_bytes(CHEQUE), max_pages=3)
    result = DocumentReader(rulebook, lambda: date(2026, 12, 20)).read(OCR.read(loaded.images[0]).text)
    fields = {item.key: item.value for item in result.fields}
    assert fields["ifsc"] == "SBIN0000684"
    assert fields["account"].endswith("4567") and fields["account"].startswith("XXXX")
