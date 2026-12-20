from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.speech import Transcript


@dataclass
class FakeTranscriber:
    text: str = "Main Moradabad mein peetal ka artware haath se banata hoon. Jaipur bhi bhejta hoon."
    confidence: float | None = 0.92
    no_speech_probability: float | None = 0.01
    duration_seconds: float | None = 5.0
    provider: str = "groq"
    model: str = "whisper-large-v3"
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str,
        content_type: str,
        language: str | None,
        prompt: str,
    ) -> Transcript:
        self.calls.append(
            {
                "bytes": len(audio),
                "filename": filename,
                "content_type": content_type,
                "language": language,
                "prompt": prompt,
            }
        )
        return Transcript(
            text=self.text,
            language=language,
            confidence=self.confidence,
            no_speech_probability=self.no_speech_probability,
            duration_seconds=self.duration_seconds,
            provider=self.provider,
            model=self.model,
            latency_ms=420,
        )


AUDIO = b"\x1a\x45\xdf\xa3" + b"\x00" * 4000
