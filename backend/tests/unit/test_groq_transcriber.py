from __future__ import annotations

import asyncio
import math

import pytest

from app.speech import SpeechError

httpx = pytest.importorskip("httpx")
groq = pytest.importorskip("app.speech.groq")
GroqTranscriber = groq.GroqTranscriber
confidence_from_segments = groq.confidence_from_segments

VERBOSE = {
    "text": " Main Moradabad mein peetal ka artware banata hoon. ",
    "language": "hindi",
    "duration": 4.2,
    "segments": [
        {"start": 0.0, "end": 2.0, "avg_logprob": -0.2, "no_speech_prob": 0.01},
        {"start": 2.0, "end": 4.2, "avg_logprob": -0.4, "no_speech_prob": 0.05},
    ],
}


def transcriber(handler):
    return GroqTranscriber("secret-key", transport=httpx.MockTransport(handler))


def call(t, language: str | None = "hi"):
    return asyncio.run(
        t.transcribe(
            b"audio-bytes", filename="speech.webm", content_type="audio/webm", language=language, prompt="peetal"
        )
    )


def test_successful_transcription_and_request_shape() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = request.read().decode("latin-1")
        return httpx.Response(200, json=VERBOSE)

    result = call(transcriber(handler))
    assert result.text == "Main Moradabad mein peetal ka artware banata hoon."
    assert result.duration_seconds == 4.2
    assert result.provider == "groq"
    assert result.no_speech_probability == 0.05
    expected = math.exp((-0.2 * 2.0 + -0.4 * 2.2) / 4.2)
    assert result.confidence == pytest.approx(expected)
    assert seen["auth"] == "Bearer secret-key"
    for part in ('name="model"', "whisper-large-v3", 'name="response_format"', "verbose_json", 'name="language"'):
        assert part in seen["body"]


def test_language_is_omitted_for_auto_detection() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.read().decode("latin-1")
        return httpx.Response(200, json=VERBOSE)

    call(transcriber(handler), language=None)
    assert 'name="language"' not in seen["body"]


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (401, "speech_auth", False),
        (429, "speech_rate_limited", True),
        (413, "speech_too_large", False),
        (503, "speech_failed", True),
    ],
)
def test_http_errors_are_mapped(status: int, code: str, retryable: bool) -> None:
    with pytest.raises(SpeechError) as error:
        call(transcriber(lambda request: httpx.Response(status, json={"error": {"message": "x"}})))
    assert error.value.code == code
    assert error.value.retryable is retryable


def test_timeout_is_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(SpeechError) as error:
        call(transcriber(handler))
    assert error.value.code == "speech_timeout"
    assert error.value.retryable


def test_confidence_without_segments() -> None:
    assert confidence_from_segments([]) == (None, None)
