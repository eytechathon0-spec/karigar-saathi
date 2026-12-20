from __future__ import annotations

import math
import time
from typing import Any

import httpx

from app.speech.base import SpeechError, Transcript

GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
UNREACHABLE = "The speech service could not be reached."
BUSY = "The speech service is busy. Please try again."


def confidence_from_segments(segments: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    weighted = 0.0
    total = 0.0
    no_speech: list[float] = []
    for segment in segments:
        start = float(segment.get("start") or 0.0)
        end = float(segment.get("end") or start)
        weight = max(end - start, 0.01)
        if segment.get("avg_logprob") is not None:
            weighted += float(segment["avg_logprob"]) * weight
            total += weight
        if segment.get("no_speech_prob") is not None:
            no_speech.append(float(segment["no_speech_prob"]))
    confidence = None if total == 0 else max(0.0, min(1.0, math.exp(weighted / total)))
    no_speech_probability = None if not no_speech else max(no_speech)
    return confidence, no_speech_probability


class GroqTranscriber:
    provider = "groq"

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "whisper-large-v3",
        timeout_seconds: float = 20.0,
        url: str = GROQ_TRANSCRIPTION_URL,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._url = url
        self._transport = transport

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str,
        content_type: str,
        language: str | None,
        prompt: str,
    ) -> Transcript:
        data = {
            "model": self.model,
            "response_format": "verbose_json",
            "temperature": "0",
            "prompt": prompt,
        }
        if language:
            data["language"] = language
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.post(
                    self._url,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    data=data,
                    files={"file": (filename, audio, content_type)},
                )
        except httpx.TimeoutException as exc:
            raise SpeechError("The speech service timed out.", code="speech_timeout", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise SpeechError(UNREACHABLE, code="speech_unreachable", retryable=True) from exc
        latency_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code == 401:
            raise SpeechError("The speech service rejected the API key.", code="speech_auth")
        if response.status_code == 429:
            raise SpeechError(BUSY, code="speech_rate_limited", retryable=True)
        if response.status_code == 413:
            raise SpeechError("The recording is too large.", code="speech_too_large")
        if response.status_code >= 400:
            raise SpeechError(
                f"The speech service returned an error ({response.status_code}).",
                code="speech_failed",
                retryable=response.status_code >= 500,
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise SpeechError("The speech service returned an unreadable response.") from exc
        segments = body.get("segments") or []
        confidence, no_speech = confidence_from_segments(segments)
        duration = body.get("duration")
        return Transcript(
            text=str(body.get("text") or "").strip(),
            language=body.get("language"),
            confidence=confidence,
            no_speech_probability=no_speech,
            duration_seconds=float(duration) if duration is not None else None,
            provider=self.provider,
            model=self.model,
            latency_ms=latency_ms,
        )
