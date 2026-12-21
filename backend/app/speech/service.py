from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from app.speech.base import SpeechError, Transcriber, Transcript
from app.speech.vocabulary import domain_prompt, is_hallucination, whisper_language

if TYPE_CHECKING:
    from app.core.config import Settings

ALLOWED_CONTENT_TYPES = frozenset(
    {
        "audio/webm",
        "audio/ogg",
        "audio/mp4",
        "audio/m4a",
        "audio/x-m4a",
        "audio/aac",
        "audio/mpeg",
        "audio/mp3",
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/flac",
        "video/webm",
    }
)
EXTENSIONS = {
    "audio/webm": ".webm",
    "video/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
    "audio/m4a": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/aac": ".aac",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/wave": ".wav",
    "audio/flac": ".flac",
}
MIN_AUDIO_BYTES = 1_000
NO_SPEECH_THRESHOLD = 0.6
CONFIRM_BELOW_CONFIDENCE = 0.55
GROQ_PRICE_PER_HOUR_USD = {"whisper-large-v3": 0.111, "whisper-large-v3-turbo": 0.04}
GROQ_MINIMUM_BILLED_SECONDS = 10.0

ConfirmationReason = Literal["low_confidence", "possible_silence"]


@dataclass(frozen=True)
class TranscriptAssessment:
    transcript: Transcript
    needs_confirmation: bool
    reason: ConfirmationReason | None
    estimated_cost_usd: float | None


def base_content_type(content_type: str | None) -> str:
    return (content_type or "").split(";")[0].strip().lower()


def estimate_cost_usd(provider: str, model: str, duration_seconds: float | None) -> float | None:
    if provider != "groq" or duration_seconds is None:
        return 0.0 if provider == "faster-whisper" else None
    price = GROQ_PRICE_PER_HOUR_USD.get(model)
    if price is None:
        return None
    billed = max(duration_seconds, GROQ_MINIMUM_BILLED_SECONDS)
    return round(billed / 3600 * price, 6)


class SpeechService:
    def __init__(self, transcriber: Transcriber | None, *, max_bytes: int, max_seconds: int) -> None:
        self.transcriber = transcriber
        self.max_bytes = max_bytes
        self.max_seconds = max_seconds

    @property
    def available(self) -> bool:
        return self.transcriber is not None

    async def transcribe(
        self,
        audio: bytes,
        content_type: str | None,
        ui_language: str,
        expected: str | None = None,
        prompt: str | None = None,
    ) -> TranscriptAssessment:
        if self.transcriber is None:
            raise SpeechError("Server speech recognition is not configured.", code="speech_unavailable")
        kind = base_content_type(content_type)
        if kind not in ALLOWED_CONTENT_TYPES:
            raise SpeechError("This audio format is not supported.", code="speech_bad_format")
        if len(audio) < MIN_AUDIO_BYTES:
            raise SpeechError("The recording is too short.", code="speech_no_speech")
        if len(audio) > self.max_bytes:
            raise SpeechError("The recording is too long.", code="speech_too_large")
        transcript = await self.transcriber.transcribe(
            audio,
            filename=f"speech{EXTENSIONS.get(kind, '.webm')}",
            content_type=kind,
            language=whisper_language(ui_language),
            prompt=prompt or domain_prompt(ui_language, expected),
        )
        if not transcript.text or is_hallucination(transcript.text):
            raise SpeechError("No speech was detected.", code="speech_no_speech")
        if transcript.duration_seconds is not None and transcript.duration_seconds > self.max_seconds + 1:
            raise SpeechError("The recording is too long.", code="speech_too_large")
        reason: ConfirmationReason | None = None
        if transcript.no_speech_probability is not None and transcript.no_speech_probability > NO_SPEECH_THRESHOLD:
            reason = "possible_silence"
        elif transcript.confidence is not None and transcript.confidence < CONFIRM_BELOW_CONFIDENCE:
            reason = "low_confidence"
        return TranscriptAssessment(
            transcript=transcript,
            needs_confirmation=reason is not None,
            reason=reason,
            estimated_cost_usd=estimate_cost_usd(transcript.provider, transcript.model, transcript.duration_seconds),
        )


def build_transcriber(settings: Settings) -> Transcriber | None:
    from app.speech.local import FasterWhisperTranscriber, faster_whisper_installed

    provider = settings.stt_provider
    if provider == "none":
        return None
    if provider in ("auto", "groq") and settings.groq_api_key is not None:
        from app.speech.groq import GroqTranscriber

        return GroqTranscriber(
            settings.groq_api_key.get_secret_value(),
            model=settings.stt_model,
            timeout_seconds=settings.stt_timeout_seconds,
        )
    if provider in ("auto", "faster_whisper") and faster_whisper_installed():
        return FasterWhisperTranscriber(settings.stt_local_model)
    return None


def build_speech_service(settings: Settings) -> SpeechService:
    return SpeechService(
        build_transcriber(settings),
        max_bytes=settings.max_audio_bytes,
        max_seconds=settings.max_audio_seconds,
    )
