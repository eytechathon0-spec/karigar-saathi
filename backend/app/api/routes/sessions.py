from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, Response, UploadFile, status
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_conversation_service, get_speech_service
from app.core.errors import AppError
from app.domain.catalog import FactName
from app.schemas.conversation import (
    AnswerRequest,
    FactCatalog,
    FactEditRequest,
    InputMode,
    MessageRequest,
    SessionView,
    SpeechMeta,
    TurnResponse,
    VoiceTurnResponse,
)
from app.schemas.gst import ErrorResponse, ObservationInput
from app.services.conversation_service import ConversationService
from app.speech import SpeechError, SpeechService

router = APIRouter(prefix="/sessions", tags=["assessment sessions"])

Service = Annotated[ConversationService, Depends(get_conversation_service)]
Speech = Annotated[SpeechService, Depends(get_speech_service)]
SessionId = Annotated[str, Path(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")]
ERRORS = {404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}}
SPEECH_ERROR_STATUS = {
    "speech_unavailable": 503,
    "speech_auth": 503,
    "speech_timeout": 503,
    "speech_unreachable": 503,
    "speech_rate_limited": 429,
    "speech_too_large": 413,
    "speech_bad_format": 415,
    "speech_no_speech": 422,
    "speech_failed": 502,
}


class SpeechRequestError(AppError):
    def __init__(self, error: SpeechError) -> None:
        super().__init__(error.message, details={"retryable": error.retryable})
        self.code = error.code
        self.status_code = SPEECH_ERROR_STATUS.get(error.code, 502)


@router.post(
    "",
    response_model=SessionView,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new assessment",
    responses={503: {"model": ErrorResponse}},
)
def create_session(service: Service) -> SessionView:
    return service.start()


@router.get("/catalog", response_model=FactCatalog, summary="Facts the assistant can record, and recognised states")
def fact_catalog(service: Service) -> FactCatalog:
    return service.catalog()


@router.get(
    "/{session_id}", response_model=SessionView, summary="Current facts, decision and next question", responses=ERRORS
)
def get_session(session_id: SessionId, service: Service) -> SessionView:
    return service.view(session_id)


@router.delete(
    "/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="End an assessment and discard its facts",
    responses=ERRORS,
)
def delete_session(session_id: SessionId, service: Service) -> Response:
    service.end(session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{session_id}/messages",
    response_model=TurnResponse,
    summary="Send what the user typed or said; facts are extracted and the pathway re-evaluated",
    responses=ERRORS,
)
def send_message(session_id: SessionId, payload: MessageRequest, service: Service) -> TurnResponse:
    return service.send_message(session_id, payload.text, payload.input_mode, language=payload.language)


@router.post(
    "/{session_id}/answers",
    response_model=TurnResponse,
    summary="Answer the current question with a structured value",
    responses=ERRORS,
)
def answer(session_id: SessionId, payload: AnswerRequest, service: Service) -> TurnResponse:
    return service.answer(session_id, payload.fact, payload.value, payload.declared_unknown)


@router.patch(
    "/{session_id}/facts/{fact}",
    response_model=TurnResponse,
    summary="Correct a fact from the fact panel",
    responses=ERRORS,
)
def edit_fact(session_id: SessionId, fact: FactName, payload: FactEditRequest, service: Service) -> TurnResponse:
    return service.edit(session_id, fact, payload.value)


@router.post(
    "/{session_id}/observations",
    response_model=TurnResponse,
    summary="Record a structured observation, for example a value read from a document",
    responses=ERRORS,
)
def observe(session_id: SessionId, payload: ObservationInput, service: Service) -> TurnResponse:
    return service.observe(session_id, payload)


@router.post(
    "/{session_id}/voice",
    response_model=VoiceTurnResponse,
    summary="Send a voice recording; it is transcribed and, when the transcript is reliable, processed",
    responses={**ERRORS, 413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def send_voice(
    session_id: SessionId,
    service: Service,
    speech: Speech,
    audio: Annotated[UploadFile, File(description="Recorded audio, for example audio/webm")],
    language: Annotated[str, Form(max_length=10)] = "hi",
) -> VoiceTurnResponse:
    service.ensure(session_id)
    expected = service.expected_fact(session_id)
    data = await audio.read(speech.max_bytes + 1)
    try:
        assessment = await speech.transcribe(
            data, audio.content_type, language, expected.value if expected is not None else None
        )
    except SpeechError as exc:
        raise SpeechRequestError(exc) from exc
    transcript = assessment.transcript
    meta = SpeechMeta(
        provider=transcript.provider,
        model=transcript.model,
        confidence=transcript.confidence,
        latency_ms=transcript.latency_ms,
        duration_seconds=transcript.duration_seconds,
        estimated_cost_usd=assessment.estimated_cost_usd,
    )
    if assessment.needs_confirmation:
        return VoiceTurnResponse(
            transcript=transcript.text,
            speech=meta,
            needs_confirmation=True,
            reason=assessment.reason,
        )
    result = await run_in_threadpool(
        service.send_message, session_id, transcript.text, InputMode.SPOKEN, meta, language
    )
    return VoiceTurnResponse(transcript=transcript.text, speech=meta, needs_confirmation=False, result=result)
