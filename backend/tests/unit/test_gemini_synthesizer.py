from __future__ import annotations

import asyncio
import base64
import json

import pytest

from app.speech.synthesis import GeminiSynthesizer, SynthesisError, wav_from_pcm

httpx = pytest.importorskip("httpx")

PCM = b"\x01\x00" * 1200


def audio_body(data: bytes, mime: str = "audio/wav") -> dict:
    return {
        "candidates": [
            {"content": {"parts": [{"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}}]}}
        ]
    }


def synthesizer(handler) -> GeminiSynthesizer:
    return GeminiSynthesizer("key-1", transport=httpx.MockTransport(handler))


def test_request_shape_and_wav_output() -> None:
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers["x-goog-api-key"]
        seen["body"] = json.loads(request.read())
        return httpx.Response(200, json=audio_body(wav_from_pcm(PCM)))

    audio = asyncio.run(synthesizer(handler).synthesize("வணக்கம்"))
    assert audio.audio[:4] == b"RIFF" and audio.content_type == "audio/wav"
    assert seen["url"].endswith("/models/gemini-3.8-flash-lite-tts:generateContent")
    assert seen["key"] == "key-1"
    part = seen["body"]["contents"][0]["parts"][0]
    assert part["text"] == "வணக்கம்" and "style" in part["speech_metadata"]
    config = seen["body"]["generationConfig"]
    assert config["responseModalities"] == ["AUDIO"]
    assert config["speechConfig"]["voiceConfig"] == {"voice": "Kore"}


def test_falls_back_to_prebuilt_voice_config() -> None:
    bodies = []

    def handler(request):
        body = json.loads(request.read())
        bodies.append(body)
        if "voice" in body["generationConfig"]["speechConfig"]["voiceConfig"]:
            return httpx.Response(400, json={"error": {"message": "Unknown name voice"}})
        return httpx.Response(200, json=audio_body(PCM, "audio/L16;codec=pcm;rate=24000"))

    audio = asyncio.run(synthesizer(handler).synthesize("hello"))
    assert audio.audio[:4] == b"RIFF"
    assert bodies[1]["generationConfig"]["speechConfig"]["voiceConfig"] == {
        "prebuiltVoiceConfig": {"voiceName": "Kore"}
    }
    assert "speech_metadata" not in bodies[1]["contents"][0]["parts"][0]


@pytest.mark.parametrize(("status", "code"), [(403, "tts_auth"), (429, "tts_rate_limited"), (500, "tts_failed")])
def test_errors_are_mapped(status: int, code: str) -> None:
    with pytest.raises(SynthesisError) as caught:
        asyncio.run(synthesizer(lambda request: httpx.Response(status, json={})).synthesize("hello"))
    assert caught.value.code == code


def test_timeout_is_retryable() -> None:
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(SynthesisError) as caught:
        asyncio.run(synthesizer(handler).synthesize("hello"))
    assert caught.value.code == "tts_timeout" and caught.value.retryable
