from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_conversation_service, get_speech_service
from app.schemas.conversation import SpeechStatus, UnderstandingStatus
from app.services.conversation_service import ConversationService
from app.speech import SpeechService

router = APIRouter(prefix="/speech", tags=["speech"])


@router.get("/status", response_model=SpeechStatus, summary="Whether server speech recognition is available")
def speech_status(speech: Annotated[SpeechService, Depends(get_speech_service)]) -> SpeechStatus:
    transcriber = speech.transcriber
    return SpeechStatus(
        available=speech.available,
        provider=getattr(transcriber, "provider", None),
        model=getattr(transcriber, "model", None),
        max_seconds=speech.max_seconds,
        max_bytes=speech.max_bytes,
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
