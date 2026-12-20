from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_rulebook_dependency
from app.core.errors import UnprocessableError
from app.domain.decision import GSTDecision
from app.engine.evaluator import EvaluationLimitError
from app.engine.rulebook import Rulebook
from app.schemas.gst import ErrorResponse, EvaluateRequest, RulebookSummary
from app.services.gst_service import evaluate_observations, summarize_rulebook

router = APIRouter(prefix="/gst", tags=["gst"])


@router.post(
    "/evaluate",
    response_model=GSTDecision,
    summary="Evaluate the GST registration pathway from business facts",
    responses={422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
)
def evaluate(
    payload: EvaluateRequest,
    rulebook: Annotated[Rulebook, Depends(get_rulebook_dependency)],
) -> GSTDecision:
    try:
        return evaluate_observations(payload.observations, rulebook, payload.as_of)
    except EvaluationLimitError as exc:
        raise UnprocessableError(str(exc)) from exc


@router.get("/rules", response_model=RulebookSummary, summary="List every encoded rule with its citation")
def rules(rulebook: Annotated[Rulebook, Depends(get_rulebook_dependency)]) -> RulebookSummary:
    return summarize_rulebook(rulebook)
