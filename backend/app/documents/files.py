from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.documents.errors import DocumentError

MAX_PIXELS = 30_000_000
MIN_TEXT_LAYER_CHARS = 40
RENDER_DPI = 200


@dataclass
class LoadedFile:
    file_format: str
    images: list[np.ndarray] = field(default_factory=list)
    text_pages: list[str] = field(default_factory=list)

    @property
    def page_count(self) -> int:
        return len(self.images) + len(self.text_pages)


def detect_format(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.lstrip()[:5] == b"%PDF-":
        return "pdf"
    return None


def load_file(data: bytes, max_pages: int, pdf_renderer: str | None = None) -> LoadedFile:
    file_format = detect_format(data)
    if file_format is None:
        raise DocumentError("document_bad_format", "Upload a JPEG, PNG or WebP photo, or a PDF.")
    if file_format == "pdf":
        return _load_pdf(data, max_pages, pdf_renderer)
    return LoadedFile(file_format, images=[decode_image(data)])


def decode_image(data: bytes) -> np.ndarray:
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(io.BytesIO(data)) as raw:
            image = ImageOps.exif_transpose(raw).convert("RGB")
    except (Image.DecompressionBombError, OSError, ValueError) as exc:
        raise DocumentError("document_unreadable", "The image could not be opened. Try another photo.") from exc
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def _load_pdf(data: bytes, max_pages: int, pdf_renderer: str | None) -> LoadedFile:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocumentError("document_unreadable", "The PDF is password protected. Upload an unlocked copy.")
        pages = list(reader.pages)
    except (PdfReadError, ValueError, KeyError) as exc:
        raise DocumentError("document_unreadable", "The PDF could not be opened.") from exc
    if len(pages) > max_pages:
        raise DocumentError("document_too_many_pages", f"Upload at most {max_pages} pages at a time.")
    texts = [(page.extract_text() or "").strip() for page in pages]
    if sum(len(text) for text in texts) >= MIN_TEXT_LAYER_CHARS * len(pages):
        return LoadedFile("pdf", text_pages=texts)
    renderer = pdf_renderer or shutil.which("pdftoppm")
    if renderer is None:
        raise DocumentError("document_unreadable", "This PDF is a scan. Upload a photo of each page instead.")
    return LoadedFile("pdf", images=_render_pdf(data, renderer, len(pages)))


def _render_pdf(data: bytes, renderer: str, pages: int) -> list[np.ndarray]:
    with tempfile.TemporaryDirectory() as workdir:
        source = Path(workdir) / "document.pdf"
        source.write_bytes(data)
        try:
            subprocess.run(
                [renderer, "-r", str(RENDER_DPI), "-l", str(pages), "-png", str(source), str(Path(workdir) / "page")],
                check=True,
                capture_output=True,
                timeout=60,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise DocumentError("document_unreadable", "The PDF pages could not be read.") from exc
        rendered = sorted(Path(workdir).glob("page*.png"))
        return [decode_image(path.read_bytes()) for path in rendered]
