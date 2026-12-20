from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import get_conversation_service, get_speech_service, get_synthesis_service
from app.core.errors import AppError
from app.schemas.conversation import SpeakRequest, SpeechStatus, UnderstandingStatus
from app.schemas.gst import ErrorResponse
from app.services.conversation_service import ConversationService
from app.speech import SpeechService
from app.speech.synthesis import SYNTHESIS_LANGUAGES, UNLISTED_LANGUAGES, SynthesisError, SynthesisService

router = APIRouter(prefix="/speech", tags=["speech"])
Synthesis = Annotated[SynthesisService, Depends(get_synthesis_service)]
SYNTHESIS_ERROR_STATUS = {
    "tts_unavailable": 503,
    "tts_auth": 503,
    "tts_timeout": 503,
    "tts_unreachable": 503,
    "tts_rate_limited": 429,
    "tts_language": 422,
    "tts_empty": 422,
    "tts_bad_response": 502,
    "tts_failed": 502,
}


class SynthesisRequestError(AppError):
    def __init__(self, error: SynthesisError) -> None:
        super().__init__(error.message, details={"retryable": error.retryable})
        self.code = error.code
        self.status_code = SYNTHESIS_ERROR_STATUS.get(error.code, 502)


@router.get("/status", response_model=SpeechStatus, summary="Whether server speech recognition and read-aloud work")
def speech_status(speech: Annotated[SpeechService, Depends(get_speech_service)], synthesis: Synthesis) -> SpeechStatus:
    transcriber = speech.transcriber
    return SpeechStatus(
        available=speech.available,
        provider=getattr(transcriber, "provider", None),
        model=getattr(transcriber, "model", None),
        max_seconds=speech.max_seconds,
        max_bytes=speech.max_bytes,
        read_aloud_available=synthesis.available,
        read_aloud_model=synthesis.model,
        read_aloud_languages=list(SYNTHESIS_LANGUAGES) if synthesis.available else [],
        read_aloud_unlisted=sorted(UNLISTED_LANGUAGES) if synthesis.available else [],
    )


@router.post(
    "/speak",
    summary="Read a reply aloud in the chosen language; returns WAV audio",
    response_class=Response,
    responses={
        200: {"content": {"audio/wav": {}}},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def speak(payload: SpeakRequest, request: Request, synthesis: Synthesis) -> Response:
    client = request.client.host if request.client else "unknown"
    try:
        audio = await synthesis.speak(payload.text, payload.language, client)
    except SynthesisError as exc:
        raise SynthesisRequestError(exc) from exc
    return Response(
        content=audio.audio,
        media_type=audio.content_type,
        headers={"Cache-Control": "private, max-age=86400", "X-Voice-Model": audio.model},
    )


understanding_router = APIRouter(prefix="/understanding", tags=["speech"])


@understanding_router.get(
    "/status", response_model=UnderstandingStatus, summary="Whether the language model reads messages"
)
def understanding_status(
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> UnderstandingStatus:
    hybrid = service.understanding
    return UnderstandingStatus(
        llm_available=hybrid.llm_available,
        model=hybrid.model,
        mode=hybrid.mode,
        rule_languages=["en", "hi", "hi-Latn"],
    )
