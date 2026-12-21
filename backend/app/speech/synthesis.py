from __future__ import annotations

import base64
import hashlib
import struct
import threading
import time
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.core.rate_limit import TokenBucketLimiter

if TYPE_CHECKING:
    import httpx

    from app.core.config import Settings

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SPEAKING_STYLE = (
    "Warm, calm and clear, at an unhurried pace, like a helpful local advisor speaking to a small business owner."
)
PCM_RATE = 24_000

SYNTHESIS_LANGUAGES = ("en", "hi", "hi-Latn", "bn", "mr", "gu", "ta", "te", "ur")
UNLISTED_LANGUAGES = frozenset({"ur"})


class SynthesisError(Exception):
    def __init__(self, message: str, *, code: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class SynthesizedAudio:
    audio: bytes
    content_type: str
    model: str
    voice: str
    latency_ms: int
    cached: bool = False


def wav_from_pcm(pcm: bytes, rate: int = PCM_RATE, channels: int = 1, width: int = 2) -> bytes:
    header = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVE"
    header += b"fmt " + struct.pack(
        "<IHHIIHH", 16, 1, channels, rate, rate * channels * width, channels * width, 8 * width
    )
    return header + b"data" + struct.pack("<I", len(pcm)) + pcm


def _rate_from_mime(mime: str) -> int:
    for part in mime.split(";"):
        key, _, value = part.strip().partition("=")
        if key == "rate" and value.isdigit():
            return int(value)
    return PCM_RATE


def audio_from_response(payload: dict[str, Any]) -> bytes:
    for candidate in payload.get("candidates") or []:
        for part in (candidate.get("content") or {}).get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data")
            if not inline or not inline.get("data"):
                continue
            raw = base64.b64decode(inline["data"])
            if raw[:4] == b"RIFF":
                return raw
            mime = inline.get("mimeType") or inline.get("mime_type") or ""
            return wav_from_pcm(raw, _rate_from_mime(mime))
    raise SynthesisError("The voice service returned no audio.", code="tts_bad_response")


JOINERS = frozenset({"\u200c", "\u200d"})


def _keep(char: str) -> str:
    if char.isspace():
        return " "
    if unicodedata.category(char).startswith("C") and char not in JOINERS:
        return ""
    return char


def clean_text(text: str, max_chars: int) -> str:
    cleaned = "".join(_keep(char) for char in unicodedata.normalize("NFC", text))
    cleaned = " ".join(cleaned.split())
    if len(cleaned) <= max_chars:
        return cleaned
    cut = cleaned[:max_chars]
    stop = max(cut.rfind(mark) for mark in (".", "?", "!", "।", "۔"))
    return cut[: stop + 1] if stop > max_chars // 2 else cut


class GeminiSynthesizer:
    provider = "gemini"

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "gemini-3.8-flash-lite-tts",
        voice: str = "Kore",
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.voice = voice
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._transport = transport

    def _body(self, text: str, legacy_voice: bool) -> dict[str, Any]:
        voice_config: dict[str, Any] = (
            {"prebuiltVoiceConfig": {"voiceName": self.voice}} if legacy_voice else {"voice": self.voice}
        )
        part: dict[str, Any] = {"text": text}
        if not legacy_voice:
            part["speech_metadata"] = {"style": SPEAKING_STYLE}
        return {
            "contents": [{"role": "user", "parts": [part]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": voice_config}},
        }

    def supports(self, language: str) -> bool:
        return language in SYNTHESIS_LANGUAGES

    async def synthesize(self, text: str, language: str = "en") -> SynthesizedAudio:
        import httpx

        started = time.perf_counter()
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            response = await self._post(client, text, legacy_voice=False)
            if response.status_code == 400:
                response = await self._post(client, text, legacy_voice=True)
        if response.status_code in (401, 403):
            raise SynthesisError("The voice service rejected the API key.", code="tts_auth")
        if response.status_code == 429:
            raise SynthesisError(
                "The voice service is busy. Please try again.", code="tts_rate_limited", retryable=True
            )
        if response.status_code >= 400:
            raise SynthesisError("The voice service could not read this aloud.", code="tts_failed", retryable=True)
        try:
            payload = response.json()
        except ValueError as exc:
            raise SynthesisError("The voice service returned an unreadable answer.", code="tts_bad_response") from exc
        audio = audio_from_response(payload)
        return SynthesizedAudio(audio, "audio/wav", self.model, self.voice, int((time.perf_counter() - started) * 1000))

    async def _post(self, client: httpx.AsyncClient, text: str, *, legacy_voice: bool) -> httpx.Response:
        import httpx

        try:
            return await client.post(
                GEMINI_URL.format(model=self.model),
                headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
                json=self._body(text, legacy_voice),
            )
        except httpx.TimeoutException as exc:
            raise SynthesisError("The voice service timed out.", code="tts_timeout", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise SynthesisError(
                "The voice service could not be reached.", code="tts_unreachable", retryable=True
            ) from exc


class ChainedSynthesizer:
    def __init__(self, synthesizers: list[Any]) -> None:
        self.synthesizers = synthesizers
        self.model = "+".join(item.model for item in synthesizers)
        self.voice = "+".join(item.voice for item in synthesizers)

    def supports(self, language: str) -> bool:
        return any(item.supports(language) for item in self.synthesizers)

    async def synthesize(self, text: str, language: str = "en") -> SynthesizedAudio:
        failure: SynthesisError | None = None
        for synthesizer in self.synthesizers:
            if not synthesizer.supports(language):
                continue
            try:
                return await synthesizer.synthesize(text, language)
            except SynthesisError as exc:
                failure = exc
        raise failure or SynthesisError("This language cannot be read aloud.", code="tts_language")


class AudioCache:
    def __init__(self, max_bytes: int) -> None:
        self.max_bytes = max_bytes
        self._items: OrderedDict[str, SynthesizedAudio] = OrderedDict()
        self._size = 0
        self._lock = threading.Lock()

    def get(self, key: str) -> SynthesizedAudio | None:
        with self._lock:
            item = self._items.get(key)
            if item is not None:
                self._items.move_to_end(key)
            return item

    def put(self, key: str, item: SynthesizedAudio) -> None:
        if len(item.audio) > self.max_bytes:
            return
        with self._lock:
            previous = self._items.pop(key, None)
            if previous is not None:
                self._size -= len(previous.audio)
            self._items[key] = item
            self._size += len(item.audio)
            while self._size > self.max_bytes and self._items:
                _, evicted = self._items.popitem(last=False)
                self._size -= len(evicted.audio)

    def __len__(self) -> int:
        return len(self._items)


class SynthesisService:
    def __init__(
        self,
        synthesizer: Any | None,
        *,
        max_chars: int = 600,
        per_minute: int = 20,
        cache_bytes: int = 40_000_000,
    ) -> None:
        self.synthesizer = synthesizer
        self.max_chars = max_chars
        self.cache = AudioCache(cache_bytes)
        self.limiter = TokenBucketLimiter(per_minute)

    @property
    def available(self) -> bool:
        return self.synthesizer is not None

    @property
    def model(self) -> str | None:
        return self.synthesizer.model if self.synthesizer else None

    async def speak(self, text: str, language: str, client_key: str) -> SynthesizedAudio:
        if self.synthesizer is None:
            raise SynthesisError("Reading aloud on the server is not set up.", code="tts_unavailable")
        if language not in SYNTHESIS_LANGUAGES:
            raise SynthesisError("This language cannot be read aloud.", code="tts_language")
        cleaned = clean_text(text, self.max_chars)
        if not cleaned:
            raise SynthesisError("There is nothing to read aloud.", code="tts_empty")
        signature = f"{self.synthesizer.model}|{self.synthesizer.voice}|{language}|{cleaned}"
        key = hashlib.sha256(signature.encode()).hexdigest()
        cached = self.cache.get(key)
        if cached is not None:
            return SynthesizedAudio(cached.audio, cached.content_type, cached.model, cached.voice, 0, cached=True)
        allowed, _ = self.limiter.allow(client_key)
        if not allowed:
            raise SynthesisError(
                "Too many read-aloud requests. Please wait a moment.", code="tts_rate_limited", retryable=True
            )
        audio = await self.synthesizer.synthesize(cleaned, language)
        self.cache.put(key, audio)
        return audio


def build_synthesis_service(settings: Settings, bhashini: Any = None) -> SynthesisService:
    chain: list[Any] = []
    if settings.tts_enabled and bhashini is not None:
        from app.speech.bhashini import BhashiniSynthesizer

        chain.append(BhashiniSynthesizer(bhashini))
    if settings.tts_enabled and settings.gemini_api_key is not None:
        chain.append(
            GeminiSynthesizer(
                settings.gemini_api_key.get_secret_value(),
                model=settings.tts_model,
                voice=settings.tts_voice,
                timeout_seconds=settings.tts_timeout_seconds,
            )
        )
    synthesizer = None if not chain else chain[0] if len(chain) == 1 else ChainedSynthesizer(chain)
    return SynthesisService(synthesizer, max_chars=settings.tts_max_chars, per_minute=settings.tts_per_minute)
