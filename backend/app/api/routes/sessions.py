from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status

from app.api.deps import get_conversation_service
from app.domain.catalog import FactName
from app.schemas.conversation import (
    AnswerRequest,
    FactCatalog,
    FactEditRequest,
    MessageRequest,
    SessionView,
    TurnResponse,
)
from app.schemas.gst import ErrorResponse, ObservationInput
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/sessions", tags=["assessment sessions"])

Service = Annotated[ConversationService, Depends(get_conversation_service)]
SessionId = Annotated[str, Path(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")]
ERRORS = {404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}}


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
    return service.send_message(session_id, payload.text, payload.input_mode)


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
