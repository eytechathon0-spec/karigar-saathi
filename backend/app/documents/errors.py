from __future__ import annotations

STATUS = {
    "document_too_large": 413,
    "document_bad_format": 415,
    "document_too_many_pages": 413,
    "document_unreadable": 422,
    "document_limit": 422,
    "document_not_found": 404,
    "ocr_unavailable": 503,
    "ocr_timeout": 503,
    "ocr_busy": 503,
}


class DocumentError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    @property
    def status_code(self) -> int:
        return STATUS.get(self.code, 422)
