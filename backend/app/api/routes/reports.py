from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_conversation_service
from app.reports import ReadinessPack, build_pack
from app.reports.pdf import render_pdf
from app.schemas.gst import ErrorResponse
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/sessions", tags=["readiness pack"])
Service = Annotated[ConversationService, Depends(get_conversation_service)]
SessionId = Annotated[str, Path(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")]


@router.get(
    "/{session_id}/report",
    response_model=ReadinessPack,
    summary="Draft readiness pack: result, REG-01 field sheet, documents and questions for a CA",
    responses={404: {"model": ErrorResponse}},
)
def readiness_pack(session_id: SessionId, service: Service) -> ReadinessPack:
    return build_pack(service.view(session_id), datetime.now(UTC))


@router.get(
    "/{session_id}/report.pdf",
    summary="The draft readiness pack as a PDF, marked DRAFT ONLY on every page",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}, 404: {"model": ErrorResponse}},
)
async def readiness_pdf(session_id: SessionId, service: Service) -> Response:
    pack = build_pack(service.view(session_id), datetime.now(UTC))
    pdf = await run_in_threadpool(render_pdf, pack)
    file_name = f"karigar-saathi-draft-{pack.as_of}-{pack.reference}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"', "Cache-Control": "no-store"},
    )
