from __future__ import annotations

import asyncio
import base64
import struct

import pytest

from app.speech.synthesis import (
    AudioCache,
    SynthesisError,
    SynthesisService,
    SynthesizedAudio,
    audio_from_response,
    clean_text,
    wav_from_pcm,
)
from tests.speech_fakes_tts import PCM, FakeSynthesizer


def run(coroutine):
    return asyncio.run(coroutine)


def test_wav_header_describes_24khz_mono_pcm() -> None:
    wav = wav_from_pcm(PCM)
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    channels, rate = struct.unpack("<HI", wav[22:28])
    bits = struct.unpack("<H", wav[34:36])[0]
    assert (channels, rate, bits) == (1, 24_000, 16)
    assert struct.unpack("<I", wav[40:44])[0] == len(PCM)


def test_raw_pcm_is_wrapped_and_wav_is_kept() -> None:
    raw = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": "audio/L16;codec=pcm;rate=16000",
                                "data": base64.b64encode(PCM).decode(),
                            }
                        }
                    ]
                }
            }
        ]
    }
    wrapped = audio_from_response(raw)
    assert wrapped[:4] == b"RIFF"
    assert struct.unpack("<I", wrapped[24:28])[0] == 16_000
    wav = wav_from_pcm(PCM)
    ready = {
        "candidates": [
            {
                "content": {
                    "parts": [{"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode()}}]
                }
            }
        ]
    }
    assert audio_from_response(ready) == wav


def test_missing_audio_is_an_error() -> None:
    with pytest.raises(SynthesisError) as caught:
        audio_from_response({"candidates": [{"content": {"parts": [{"text": "no"}]}}]})
    assert caught.value.code == "tts_bad_response"


def test_text_is_cleaned_and_cut_at_a_sentence() -> None:
    assert clean_text("  नमस्ते\u200b   आप\tकैसे हैं? ", 100) == "नमस्ते आप कैसे हैं?"
    long = "உங்கள் வணிகம் எந்த மாநிலத்தில் உள்ளது. " * 30
    cut = clean_text(long, 120)
    assert len(cut) <= 120 and cut.endswith(".")


def test_cache_evicts_oldest() -> None:
    cache = AudioCache(max_bytes=250)
    for key in "abc":
        cache.put(key, SynthesizedAudio(b"x" * 100, "audio/wav", "m", "v", 1))
    assert cache.get("a") is None and cache.get("c") is not None
    assert len(cache) == 2


def test_service_caches_repeated_text() -> None:
    fake = FakeSynthesizer()
    service = SynthesisService(fake)
    first = run(service.speak("உங்கள் வணிகம் எந்த மாநிலத்தில் உள்ளது?", "ta", "1.1.1.1"))
    second = run(service.speak("உங்கள் வணிகம்  எந்த மாநிலத்தில் உள்ளது?", "ta", "1.1.1.1"))
    assert first.audio[:4] == b"RIFF"
    assert second.cached and len(fake.calls) == 1


def test_service_rejects_unknown_language_and_empty_text() -> None:
    service = SynthesisService(FakeSynthesizer())
    with pytest.raises(SynthesisError) as unknown:
        run(service.speak("hello", "fr", "ip"))
    assert unknown.value.code == "tts_language"
    with pytest.raises(SynthesisError) as empty:
        run(service.speak("\u200b ", "en", "ip"))
    assert empty.value.code == "tts_empty"


def test_service_limits_each_client() -> None:
    service = SynthesisService(FakeSynthesizer(), per_minute=2)
    run(service.speak("one", "en", "ip"))
    run(service.speak("two", "en", "ip"))
    with pytest.raises(SynthesisError) as limited:
        run(service.speak("three", "en", "ip"))
    assert limited.value.code == "tts_rate_limited"
    run(service.speak("one", "en", "ip"))
    run(service.speak("three", "en", "other"))


def test_unavailable_without_key() -> None:
    service = SynthesisService(None)
    assert not service.available and service.model is None
    with pytest.raises(SynthesisError) as caught:
        run(service.speak("hello", "en", "ip"))
    assert caught.value.code == "tts_unavailable"


def test_joiners_needed_by_indic_scripts_are_kept() -> None:
    assert clean_text("ক্\u200dষ র\u200cয", 20) == "ক্\u200dষ র\u200cয"
