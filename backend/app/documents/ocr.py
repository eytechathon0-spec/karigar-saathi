from __future__ import annotations

import shutil
import time
from dataclasses import dataclass
from typing import Protocol

import cv2
import numpy as np

from app.documents.errors import DocumentError

TARGET_LONG_SIDE = 2000
MAX_LONG_SIDE = 3200
MAX_SKEW_DEGREES = 15.0


@dataclass(frozen=True)
class OcrResult:
    text: str
    confidence: float
    engine: str
    latency_ms: int


class OcrEngine(Protocol):
    name: str

    def available(self) -> bool: ...

    def read(self, image: np.ndarray) -> OcrResult: ...


def to_gray(image: np.ndarray) -> np.ndarray:
    return image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def rescale(gray: np.ndarray) -> np.ndarray:
    height, width = gray.shape[:2]
    long_side = max(height, width)
    if long_side < TARGET_LONG_SIDE:
        factor = TARGET_LONG_SIDE / long_side
        return cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
    if long_side > MAX_LONG_SIDE:
        factor = MAX_LONG_SIDE / long_side
        return cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)
    return gray


def skew_angle(binary: np.ndarray) -> float:
    points = cv2.findNonZero(255 - binary)
    if points is None or len(points) < 50:
        return 0.0
    angle = cv2.minAreaRect(points)[-1]
    if angle > 45:
        angle -= 90
    if angle < -45:
        angle += 90
    return angle if abs(angle) <= MAX_SKEW_DEGREES else 0.0


def rotate(image: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 0.3:
        return image
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(image, matrix, (width, height), flags=cv2.INTER_CUBIC, borderValue=255)


def preprocess(image: np.ndarray) -> np.ndarray:
    gray = rescale(to_gray(image))
    gray = cv2.medianBlur(gray, 3)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return rotate(binary, skew_angle(binary))


class TesseractOcr:
    name = "tesseract"

    def __init__(self, languages: str = "eng+hin", timeout_seconds: int = 30, binary: str | None = None) -> None:
        self.languages = languages
        self.timeout_seconds = timeout_seconds
        self.binary = binary or shutil.which("tesseract")

    def available(self) -> bool:
        if self.binary is None:
            return False
        try:
            import pytesseract
        except ImportError:
            return False
        pytesseract.pytesseract.tesseract_cmd = self.binary
        try:
            installed = set(pytesseract.get_languages(config=""))
        except Exception:
            return False
        return set(self.languages.split("+")) <= installed

    def read(self, image: np.ndarray) -> OcrResult:
        import pytesseract

        if self.binary is None:
            raise DocumentError("ocr_unavailable", "Document reading is not set up on this server.")
        pytesseract.pytesseract.tesseract_cmd = self.binary
        started = time.perf_counter()
        prepared = preprocess(image)
        try:
            data = pytesseract.image_to_data(
                prepared,
                lang=self.languages,
                config="--oem 1 --psm 3",
                output_type=pytesseract.Output.DICT,
                timeout=self.timeout_seconds,
            )
        except RuntimeError as exc:
            raise DocumentError("ocr_timeout", "Reading the document took too long. Try a clearer photo.") from exc
        except pytesseract.TesseractError as exc:
            raise DocumentError("ocr_unavailable", "Document reading failed on this server.") from exc
        text, confidence = _assemble(data)
        return OcrResult(text, confidence, self.name, int((time.perf_counter() - started) * 1000))


def _assemble(data: dict[str, list]) -> tuple[str, float]:
    lines: dict[tuple[int, int, int], list[str]] = {}
    weights = 0
    total = 0.0
    for index, word in enumerate(data["text"]):
        word = (word or "").strip()
        if not word:
            continue
        key = (data["block_num"][index], data["par_num"][index], data["line_num"][index])
        lines.setdefault(key, []).append(word)
        confidence = float(data["conf"][index])
        if confidence >= 0:
            weights += len(word)
            total += confidence * len(word)
    text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
    return text, round(total / weights / 100, 3) if weights else 0.0
