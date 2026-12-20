from __future__ import annotations

from fastapi import Request

from app.core.config import Settings
from app.engine.rulebook import Rulebook
from app.services.conversation_service import ConversationService


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_rulebook_dependency(request: Request) -> Rulebook:
    return request.app.state.rulebook


def get_conversation_service(request: Request) -> ConversationService:
    return request.app.state.conversations
