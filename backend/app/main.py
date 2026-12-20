from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_exception_handlers
from app.api.middleware import BodySizeLimitMiddleware, RateLimitMiddleware, RequestContextMiddleware
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import TokenBucketLimiter
from app.engine.rulebook import load_rulebook
from app.services.conversation_service import ConversationService
from app.services.session_store import SessionStore
from app.speech import SpeechService, build_speech_service

logger = logging.getLogger("karigar_saathi")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    configure_logging(settings.log_level)
    app.state.rulebook = load_rulebook(settings.rules_dir)
    app.state.conversations = ConversationService(
        app.state.rulebook,
        SessionStore(ttl=timedelta(minutes=settings.session_ttl_minutes), max_sessions=settings.max_sessions),
        max_turns=settings.max_turns_per_session,
    )
    override: SpeechService | None = getattr(app.state, "speech_override", None)
    app.state.speech = override or build_speech_service(settings)
    logger.info(
        "speech recognition",
        extra={
            "available": app.state.speech.available,
            "provider": getattr(app.state.speech.transcriber, "provider", None),
        },
    )
    logger.info(
        "rulebook loaded",
        extra={"ruleset_version": app.state.rulebook.version, "rules": len(app.state.rulebook.rules)},
    )
    yield


def create_app(settings: Settings | None = None, *, speech: SpeechService | None = None) -> FastAPI:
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
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=settings.max_request_bytes,
        upload_max_bytes=settings.max_audio_bytes + 65_536,
        upload_suffixes=("/voice",),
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
