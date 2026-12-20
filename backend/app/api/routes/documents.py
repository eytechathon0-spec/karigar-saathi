from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, UploadFile
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_conversation_service, get_document_service
from app.documents.models import DocumentType
from app.documents.service import DocumentService
from app.schemas.conversation import DocumentUploadResponse, SessionView, TurnResponse
from app.schemas.documents import ApplyDocumentRequest, DocumentReadStatus
from app.schemas.gst import ErrorResponse
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/sessions", tags=["documents"])
status_router = APIRouter(prefix="/documents", tags=["documents"])

Documents = Annotated[DocumentService, Depends(get_document_service)]
Service = Annotated[ConversationService, Depends(get_conversation_service)]
SessionId = Annotated[str, Path(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")]
DocumentId = Annotated[str, Path(min_length=6, max_length=32, pattern=r"^[A-Za-z0-9_\-]+$")]
ERRORS = {
    404: {"model": ErrorResponse},
    413: {"model": ErrorResponse},
    415: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


@status_router.get("/status", response_model=DocumentReadStatus, summary="Whether documents can be read on this server")
def document_status(documents: Documents) -> DocumentReadStatus:
    return documents.status()


@router.post(
    "/{session_id}/documents",
    response_model=DocumentUploadResponse,
    summary="Upload a photo or PDF; it is read in memory, checked and discarded",
    responses=ERRORS,
)
async def upload_document(
    session_id: SessionId,
    documents: Documents,
    file: Annotated[UploadFile, File(description="JPEG, PNG or WebP photo, or a PDF")],
    document_type: Annotated[DocumentType | None, Form()] = None,
) -> DocumentUploadResponse:
    data = await file.read(documents.max_bytes + 1)
    return await run_in_threadpool(documents.analyze, session_id, data, declared=document_type, file_name=file.filename)


@router.post(
    "/{session_id}/documents/{document_id}/apply",
    response_model=TurnResponse,
    summary="Add the facts read from a document to the assessment",
    responses=ERRORS,
)
def apply_document(
    session_id: SessionId, document_id: DocumentId, service: Service, payload: ApplyDocumentRequest | None = None
) -> TurnResponse:
    return service.apply_document(session_id, document_id, payload.facts if payload else None)


@router.delete(
    "/{session_id}/documents/{document_id}",
    response_model=SessionView,
    summary="Remove a document from the assessment",
    responses=ERRORS,
)
def discard_document(session_id: SessionId, document_id: DocumentId, service: Service) -> SessionView:
    return service.discard_document(session_id, document_id)
