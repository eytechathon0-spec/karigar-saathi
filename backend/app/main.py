from __future__ import annotations

import logging
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.accounts.security import TokenSigner
from app.accounts.service import AccountService
from app.accounts.store import AccountStore, InMemoryAccountStore
from app.api.errors import register_exception_handlers
from app.api.middleware import BodySizeLimitMiddleware, RateLimitMiddleware, RequestContextMiddleware
from app.api.router import api_router
from app.application import ApplicationService
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import TokenBucketLimiter
from app.documents.service import DocumentService, build_document_service
from app.engine.rulebook import load_rulebook
from app.extraction import RuleBasedExtractor
from app.policy import PolicyService
from app.services.conversation_service import ConversationService, india_today
from app.services.session_store import SessionStore, utc_now
from app.speech import SpeechService, build_speech_service
from app.speech.service import build_bhashini_client
from app.speech.synthesis import SynthesisService, build_synthesis_service
from app.understanding import HybridExtractor, LlmFactExtractor

logger = logging.getLogger("karigar_saathi")


def build_account_store(settings: Settings) -> AccountStore:
    if settings.account_store == "memory":
        return InMemoryAccountStore()
    from app.accounts.sql_store import SqlAccountStore, build_engine

    return SqlAccountStore(build_engine(settings.database_url), create_tables=settings.auto_create_tables)


def build_understanding(settings: Settings, rulebook) -> HybridExtractor:
    rules = RuleBasedExtractor(rulebook)
    if settings.gemini_api_key is None or settings.llm_mode == "off":
        return HybridExtractor(rules, None, "off")
    from app.understanding.gemini import GeminiClient

    client = GeminiClient(
        settings.gemini_api_key.get_secret_value(),
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )
    return HybridExtractor(rules, LlmFactExtractor(client, rulebook), settings.llm_mode)


def build_signer(settings: Settings) -> TokenSigner:
    ttl = timedelta(hours=settings.token_ttl_hours)
    if settings.jwt_secret is not None:
        secret = settings.jwt_secret.get_secret_value().encode()
        if len(secret) < 32:
            raise RuntimeError("KS_JWT_SECRET must be at least 32 characters")
        return TokenSigner(secret, ttl)
    if settings.is_production:
        raise RuntimeError("KS_JWT_SECRET must be set in production")
    logger.warning("KS_JWT_SECRET is not set; sign-ins will not survive a restart")
    return TokenSigner(secrets.token_bytes(32), ttl)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    configure_logging(settings.log_level)
    app.state.rulebook = load_rulebook(settings.rules_dir)
    app.state.conversations = ConversationService(
        app.state.rulebook,
        SessionStore(ttl=timedelta(minutes=settings.session_ttl_minutes), max_sessions=settings.max_sessions),
        max_turns=settings.max_turns_per_session,
        understanding=build_understanding(settings, app.state.rulebook),
        max_documents=settings.documents_per_session,
    )
    app.state.applications = ApplicationService(
        app.state.conversations.store, list(app.state.rulebook.states.canonical), india_today
    )
    factory = getattr(app.state, "documents_factory", None)
    app.state.documents = (
        factory(app.state.conversations)
        if factory
        else build_document_service(settings, app.state.conversations, app.state.rulebook)
    )
    store = build_account_store(settings)
    app.state.accounts = AccountService(store, build_signer(settings), app.state.conversations, utc_now)
    app.state.policy = PolicyService(store, utc_now, india_today)
    try:
        app.state.policy.check_rulebook(app.state.rulebook)
    except Exception:
        logger.exception("policy check failed; saved assessments were not re-evaluated")
    override: SpeechService | None = getattr(app.state, "speech_override", None)
    bhashini = build_bhashini_client(settings)
    app.state.speech = override or build_speech_service(settings, bhashini)
    synthesis_override: SynthesisService | None = getattr(app.state, "synthesis_override", None)
    app.state.synthesis = synthesis_override or build_synthesis_service(settings, bhashini)
    logger.info(
        "speech recognition",
        extra={
            "available": app.state.speech.available,
            "provider": getattr(app.state.speech.transcriber, "provider", None),
            "read_aloud": app.state.synthesis.model,
        },
    )
    logger.info(
        "rulebook loaded",
        extra={"ruleset_version": app.state.rulebook.version, "rules": len(app.state.rulebook.rules)},
    )
    yield


def create_app(
    settings: Settings | None = None,
    *,
    speech: SpeechService | None = None,
    synthesis: SynthesisService | None = None,
    documents: Callable[[ConversationService], DocumentService] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    prefix = settings.api_prefix
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=(
            "Voice-first GST registration navigator. Eligibility is decided by a deterministic, "
            "versioned rulebook; nothing is ever submitted to a government portal."
        ),
        docs_url=f"{prefix}/docs",
        redoc_url=None,
        openapi_url=f"{prefix}/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.speech_override = speech
    app.state.synthesis_override = synthesis
    app.state.documents_factory = documents
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=settings.max_request_bytes,
        upload_max_bytes=max(settings.max_audio_bytes, settings.document_max_bytes) + 65_536,
        upload_suffixes=("/voice", "/documents"),
    )
    app.add_middleware(
        RateLimitMiddleware,
        limiter=TokenBucketLimiter(settings.rate_limit_per_minute),
        exempt_paths=(f"{prefix}/health",),
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    register_exception_handlers(app)
    app.include_router(api_router, prefix=prefix)
    return app


app = create_app()
