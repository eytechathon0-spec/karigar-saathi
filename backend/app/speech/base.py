from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class SpeechError(Exception):
    def __init__(self, message: str, *, code: str = "speech_failed", retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str | None
    confidence: float | None
    no_speech_probability: float | None
    duration_seconds: float | None
    provider: str
    model: str
    latency_ms: int


class Transcriber(Protocol):
    provider: str
    model: str

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str,
        content_type: str,
        language: str | None,
        prompt: str,
    ) -> Transcript: ...
