from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_app_settings, get_rulebook_dependency
from app.core.config import Settings
from app.db.session import database_is_reachable
from app.engine.rulebook import Rulebook
from app.schemas.gst import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Service, rulebook and database status")
def health(
    settings: Annotated[Settings, Depends(get_app_settings)],
    rulebook: Annotated[Rulebook, Depends(get_rulebook_dependency)],
) -> HealthResponse:
    database_ok = database_is_reachable()
    return HealthResponse(
        status="ok" if database_ok else "degraded",
        version=settings.version,
        environment=settings.environment,
        ruleset_version=rulebook.version,
        rules_loaded=len(rulebook.rules),
        database="ok" if database_ok else "unavailable",
        integrations=settings.integrations(),
    )
