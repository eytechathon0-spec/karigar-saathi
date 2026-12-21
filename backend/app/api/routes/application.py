from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_application_service, get_speech_service
from app.api.routes.sessions import SpeechRequestError
from app.application import ApplicationService
from app.application.models import (
    ApplicationUpdate,
    ApplicationUpdateResponse,
    ApplicationView,
    HeardFieldRequest,
    SpokenFieldValue,
)
from app.reports.application_pdf import render_application_pdf
from app.schemas.gst import ErrorResponse
from app.speech import SpeechError, SpeechService
from app.speech.vocabulary import field_prompt

router = APIRouter(prefix="/sessions", tags=["draft application"])

Applications = Annotated[ApplicationService, Depends(get_application_service)]
Speech = Annotated[SpeechService, Depends(get_speech_service)]
SessionId = Annotated[str, Path(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")]
FieldId = Annotated[str, Path(min_length=2, max_length=40, pattern=r"^[a-z0-9_]+$")]
ERRORS = {404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}}


@router.get(
    "/{session_id}/application",
    response_model=ApplicationView,
    summary="Every detail of the mock FORM GST REG-01, when the result says registration is required",
    responses=ERRORS,
)
def get_application(session_id: SessionId, applications: Applications) -> ApplicationView:
    return applications.view(session_id)


@router.put(
    "/{session_id}/application",
    response_model=ApplicationUpdateResponse,
    summary="Save details of the mock application; invalid values are returned as errors and not saved",
    responses=ERRORS,
)
def update_application(
    session_id: SessionId, payload: ApplicationUpdate, applications: Applications
) -> ApplicationUpdateResponse:
    return applications.update(session_id, payload.values, payload.spoken)


@router.post(
    "/{session_id}/application/{field_id}/voice",
    response_model=SpokenFieldValue,
    summary="Speak one detail; returns the value heard for the user to check. Nothing is saved.",
    responses={**ERRORS, 413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def speak_field(
    session_id: SessionId,
    field_id: FieldId,
    applications: Applications,
    speech: Speech,
    audio: Annotated[UploadFile, File(description="Recorded audio, for example audio/webm")],
    language: Annotated[str, Form(max_length=10)] = "hi",
) -> SpokenFieldValue:
    applications.view(session_id)
    field = applications.speech_field(field_id)
    data = await audio.read(speech.max_bytes + 1)
    try:
        assessment = await speech.transcribe(data, audio.content_type, language, None, field_prompt(field.kind))
    except SpeechError as exc:
        raise SpeechRequestError(exc) from exc
    return await run_in_threadpool(applications.from_speech, session_id, field_id, assessment.transcript.text)


@router.post(
    "/{session_id}/application/{field_id}/heard",
    response_model=SpokenFieldValue,
    summary="Check one detail heard by the browser's speech recognition. Nothing is saved.",
    responses=ERRORS,
)
def heard_field(
    session_id: SessionId, field_id: FieldId, payload: HeardFieldRequest, applications: Applications
) -> SpokenFieldValue:
    applications.speech_field(field_id)
    return applications.from_speech(session_id, field_id, payload.transcript)


@router.get(
    "/{session_id}/application.pdf",
    summary="The mock FORM GST REG-01 as a PDF, marked DRAFT ONLY and never submitted",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}, **ERRORS},
)
async def application_pdf(session_id: SessionId, applications: Applications) -> Response:
    draft = applications.draft(session_id)
    generated = datetime.now(UTC)
    pdf = await run_in_threadpool(render_application_pdf, draft, generated, session_id)
    file_name = f"karigar-saathi-reg01-draft-{generated:%Y-%m-%d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"', "Cache-Control": "no-store"},
    )
