from __future__ import annotations

from fastapi import Request

from app.accounts.service import AccountService
from app.application import ApplicationService
from app.core.config import Settings
from app.documents.service import DocumentService
from app.engine.rulebook import Rulebook
from app.policy import PolicyService
from app.services.conversation_service import ConversationService
from app.speech import SpeechService
from app.speech.synthesis import SynthesisService


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_rulebook_dependency(request: Request) -> Rulebook:
    return request.app.state.rulebook


def get_conversation_service(request: Request) -> ConversationService:
    return request.app.state.conversations


def get_speech_service(request: Request) -> SpeechService:
    return request.app.state.speech


def get_document_service(request: Request) -> DocumentService:
    return request.app.state.documents


def get_synthesis_service(request: Request) -> SynthesisService:
    return request.app.state.synthesis


def get_account_service(request: Request) -> AccountService:
    return request.app.state.accounts


def get_policy_service(request: Request) -> PolicyService:
    return request.app.state.policy


def get_application_service(request: Request) -> ApplicationService:
    return request.app.state.applications
