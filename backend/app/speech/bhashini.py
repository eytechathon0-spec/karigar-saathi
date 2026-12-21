from __future__ import annotations

import asyncio
import base64
import struct
import time
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.speech.base import SpeechError, Transcript
from app.speech.synthesis import SynthesisError, SynthesizedAudio, wav_from_pcm

CONFIG_URL = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
INFERENCE_URL = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"
MEITY_PIPELINE_ID = "64392f96daac500b55c543cd"
CONFIG_TTL_SECONDS = 3600.0
ASR_FORMATS = {"audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav", "audio/flac": "flac"}
ASR_LANGUAGES = frozenset({"hi", "bn", "mr", "gu", "ta", "te", "ur"})
TTS_LANGUAGES = frozenset({"hi", "bn", "mr", "gu", "ta", "te"})
TTS_SAMPLING_RATE = 22050
DEFAULT_SAMPLING_RATE = 16000

Task = Literal["asr", "tts"]

FALLBACK_SERVICES: dict[Task, dict[str, str]] = {
    "asr": {
        "hi": "ai4bharat/conformer-hi-gpu--t4",
        "bn": "ai4bharat/conformer-multilingual-indo_aryan-gpu--t4",
        "mr": "ai4bharat/conformer-multilingual-indo_aryan-gpu--t4",
        "gu": "ai4bharat/conformer-multilingual-indo_aryan-gpu--t4",
        "ur": "ai4bharat/conformer-multilingual-indo_aryan-gpu--t4",
        "ta": "ai4bharat/conformer-multilingual-dravidian-gpu--t4",
        "te": "ai4bharat/conformer-multilingual-dravidian-gpu--t4",
    },
    "tts": {
        "hi": "ai4bharat/indic-tts-coqui-indo_aryan-gpu--t4",
        "bn": "ai4bharat/indic-tts-coqui-indo_aryan-gpu--t4",
        "mr": "ai4bharat/indic-tts-coqui-indo_aryan-gpu--t4",
        "gu": "ai4bharat/indic-tts-coqui-indo_aryan-gpu--t4",
        "ta": "ai4bharat/indic-tts-coqui-dravidian-gpu--t4",
        "te": "ai4bharat/indic-tts-coqui-dravidian-gpu--t4",
    },
}


class BhashiniError(Exception):
    def __init__(self, message: str, *, code: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class Route:
    url: str
    header: str
    key: str
    service_id: str


def wav_sampling_rate(audio: bytes) -> int:
    if audio[:4] == b"RIFF" and audio[8:12] == b"WAVE" and len(audio) >= 28:
        rate = struct.unpack("<I", audio[24:28])[0]
        if 8000 <= rate <= 48000:
            return rate
    return DEFAULT_SAMPLING_RATE


def _service_ids(config: dict[str, Any], task: Task) -> dict[str, str]:
    found: dict[str, str] = {}
    for block in config.get("pipelineResponseConfig") or []:
        if block.get("taskType") != task:
            continue
        for item in block.get("config") or []:
            language = ((item.get("language") or {}).get("sourceLanguage") or "").strip()
            service = (item.get("serviceId") or "").strip()
            if language and service and language not in found:
                found[language] = service
    return found


class BhashiniClient:
    def __init__(
        self,
        *,
        user_id: str | None,
        ulca_api_key: str | None,
        inference_key: str | None,
        pipeline_id: str = MEITY_PIPELINE_ID,
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not (user_id and ulca_api_key) and not inference_key:
            raise ValueError("Bhashini needs a user ID with a ULCA API key, or an inference API key")
        self._user_id = user_id
        self._ulca_api_key = ulca_api_key
        self._inference_key = inference_key
        self._pipeline_id = pipeline_id
        self._timeout = timeout_seconds
        self._transport = transport
        self._routes: dict[tuple[Task, str], tuple[float, Route]] = {}
        self._lock = asyncio.Lock()

    async def _post(self, url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.post(url, headers={"Content-Type": "application/json", **headers}, json=body)
        except httpx.TimeoutException as exc:
            raise BhashiniError("Bhashini timed out.", code="timeout", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise BhashiniError("Bhashini could not be reached.", code="unreachable", retryable=True) from exc
        if response.status_code in (401, 403):
            raise BhashiniError("Bhashini rejected the credentials.", code="auth")
        if response.status_code == 429:
            raise BhashiniError("Bhashini is busy. Please try again.", code="rate_limited", retryable=True)
        if response.status_code >= 400:
            raise BhashiniError(
                f"Bhashini returned an error ({response.status_code}).",
                code="failed",
                retryable=response.status_code >= 500,
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise BhashiniError("Bhashini returned an unreadable answer.", code="bad_response") from exc
        if not isinstance(payload, dict):
            raise BhashiniError("Bhashini returned an unreadable answer.", code="bad_response")
        return payload

    async def route(self, task: Task, language: str) -> Route:
        key = (task, language)
        cached = self._routes.get(key)
        if cached is not None and time.monotonic() - cached[0] < CONFIG_TTL_SECONDS:
            return cached[1]
        async with self._lock:
            cached = self._routes.get(key)
            if cached is not None and time.monotonic() - cached[0] < CONFIG_TTL_SECONDS:
                return cached[1]
            route = await self._resolve(task, language)
            self._routes[key] = (time.monotonic(), route)
            return route

    async def _resolve(self, task: Task, language: str) -> Route:
        if self._user_id and self._ulca_api_key:
            config = await self._post(
                CONFIG_URL,
                {"userID": self._user_id, "ulcaApiKey": self._ulca_api_key},
                {
                    "pipelineTasks": [{"taskType": task, "config": {"language": {"sourceLanguage": language}}}],
                    "pipelineRequestConfig": {"pipelineId": self._pipeline_id},
                },
            )
            endpoint = config.get("pipelineInferenceAPIEndPoint") or {}
            auth = endpoint.get("inferenceApiKey") or {}
            service = _service_ids(config, task).get(language)
            if not service:
                raise BhashiniError(f"Bhashini has no {task} model for this language.", code="language")
            return Route(
                url=str(endpoint.get("callbackUrl") or INFERENCE_URL),
                header=str(auth.get("name") or "Authorization"),
                key=str(auth.get("value") or self._inference_key or ""),
                service_id=service,
            )
        service = FALLBACK_SERVICES[task].get(language)
        if not service:
            raise BhashiniError(f"Bhashini has no {task} model for this language.", code="language")
        return Route(url=INFERENCE_URL, header="Authorization", key=self._inference_key or "", service_id=service)

    async def compute(self, task: Task, language: str, config: dict[str, Any], input_data: dict[str, Any]) -> dict:
        route = await self.route(task, language)
        body = {
            "pipelineTasks": [
                {
                    "taskType": task,
                    "config": {"language": {"sourceLanguage": language}, "serviceId": route.service_id, **config},
                }
            ],
            "inputData": input_data,
        }
        try:
            payload = await self._post(route.url, {route.header: route.key}, body)
        except BhashiniError as exc:
            if exc.code == "auth":
                self._routes.pop((task, language), None)
            raise
        responses = payload.get("pipelineResponse") or []
        if not responses or not isinstance(responses[0], dict):
            raise BhashiniError("Bhashini returned an empty answer.", code="bad_response")
        return responses[0]


class BhashiniTranscriber:
    provider = "bhashini"
    model = "bhashini-asr"

    def __init__(self, client: BhashiniClient, languages: frozenset[str] = ASR_LANGUAGES) -> None:
        self.client = client
        self.languages = languages

    def supports(self, language: str | None, content_type: str) -> bool:
        return language in self.languages and content_type in ASR_FORMATS

    async def transcribe(
        self,
        audio: bytes,
        *,
        filename: str,
        content_type: str,
        language: str | None,
        prompt: str,
    ) -> Transcript:
        if language not in self.languages:
            raise SpeechError("Bhashini does not cover this language here.", code="speech_language", retryable=True)
        audio_format = ASR_FORMATS.get(content_type)
        if audio_format is None:
            raise SpeechError("Bhashini needs WAV or FLAC audio.", code="speech_bad_format", retryable=True)
        started = time.perf_counter()
        try:
            result = await self.client.compute(
                "asr",
                language,
                {"audioFormat": audio_format, "samplingRate": wav_sampling_rate(audio)},
                {"audio": [{"audioContent": base64.b64encode(audio).decode("ascii")}]},
            )
        except BhashiniError as exc:
            raise SpeechError(exc.message, code=f"speech_{exc.code}", retryable=True) from exc
        output = result.get("output") or []
        text = str((output[0] or {}).get("source") or "").strip() if output else ""
        duration = None
        if audio[:4] == b"RIFF":
            rate = wav_sampling_rate(audio)
            duration = max(len(audio) - 44, 0) / (rate * 2)
        return Transcript(
            text=text,
            language=language,
            confidence=None,
            no_speech_probability=None,
            duration_seconds=duration,
            provider=self.provider,
            model=self.model,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


class BhashiniSynthesizer:
    provider = "bhashini"
    model = "bhashini-tts"
    voice = "female"

    def __init__(self, client: BhashiniClient, languages: frozenset[str] = TTS_LANGUAGES) -> None:
        self.client = client
        self.languages = languages

    def supports(self, language: str) -> bool:
        return language in self.languages

    async def synthesize(self, text: str, language: str = "hi") -> SynthesizedAudio:
        if language not in self.languages:
            raise SynthesisError("Bhashini does not read this language here.", code="tts_language")
        started = time.perf_counter()
        try:
            result = await self.client.compute(
                "tts",
                language,
                {"gender": self.voice, "samplingRate": TTS_SAMPLING_RATE},
                {"input": [{"source": text}]},
            )
        except BhashiniError as exc:
            code = {"auth": "tts_auth", "timeout": "tts_timeout", "unreachable": "tts_unreachable"}.get(
                exc.code, "tts_rate_limited" if exc.code == "rate_limited" else "tts_failed"
            )
            raise SynthesisError(exc.message, code=code, retryable=exc.retryable) from exc
        clips = result.get("audio") or []
        content = (clips[0] or {}).get("audioContent") if clips else None
        if not content:
            raise SynthesisError("Bhashini returned no audio.", code="tts_bad_response")
        try:
            raw = base64.b64decode(content)
        except ValueError as exc:
            raise SynthesisError("Bhashini returned unreadable audio.", code="tts_bad_response") from exc
        audio = raw if raw[:4] == b"RIFF" else wav_from_pcm(raw, TTS_SAMPLING_RATE)
        return SynthesizedAudio(audio, "audio/wav", self.model, self.voice, int((time.perf_counter() - started) * 1000))
