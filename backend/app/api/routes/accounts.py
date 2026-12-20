from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.accounts.errors import AccountError
from app.accounts.records import AssessmentRecord, NotificationRecord, UserRecord
from app.accounts.security import mask_phone
from app.accounts.service import AccountService
from app.api.deps import get_account_service, get_policy_service, get_rulebook_dependency
from app.domain.catalog import FACT_CATALOG
from app.domain.decision import GSTDecision
from app.domain.facts import FactSheet, FactStatus
from app.engine.rulebook import Rulebook
from app.policy import SCENARIOS, PolicyService
from app.schemas.accounts import (
    AssessmentDetail,
    AssessmentSummary,
    AuthResponse,
    LoginRequest,
    MarkReadRequest,
    MarkReadResponse,
    NotificationList,
    NotificationView,
    ProfileUpdate,
    RegisterRequest,
    SaveAssessmentRequest,
    ScenarioView,
    SimulationRequest,
    SimulationResult,
    UserView,
)
from app.schemas.conversation import SessionView
from app.schemas.gst import ErrorResponse
from app.services.conversation_service import CORE_PRIORITY_LIMIT, fact_view

auth_router = APIRouter(prefix="/auth", tags=["accounts"])
me_router = APIRouter(prefix="/me", tags=["accounts"])
policy_router = APIRouter(prefix="/policy", tags=["policy alerts"])

bearer = HTTPBearer(auto_error=False)
Accounts = Annotated[AccountService, Depends(get_account_service)]
Policy = Annotated[PolicyService, Depends(get_policy_service)]
AssessmentId = Annotated[str, Path(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9\-]+$")]
AUTH_ERRORS = {401: {"model": ErrorResponse}}
HIGHLIGHT_FACTS = ("state", "district", "product_category", "annual_turnover", "manufacturing_method")


def current_user(
    accounts: Accounts,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UserRecord:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AccountError("invalid_token", "Please sign in.")
    return accounts.authenticate(credentials.credentials)


CurrentUser = Annotated[UserRecord, Depends(current_user)]


def user_view(user: UserRecord) -> UserView:
    return UserView(
        id=user.id,
        name=user.name,
        phone=mask_phone(user.phone),
        preferred_language=user.preferred_language,
        created_at=user.created_at,
        consent_at=user.consent_at,
    )


def summary(record: AssessmentRecord) -> AssessmentSummary:
    values = {name: (record.facts.get("records") or {}).get(name, {}).get("value") for name in HIGHLIGHT_FACTS}
    return AssessmentSummary(
        id=record.id,
        title=record.title,
        saved_at=record.updated_at,
        status=record.status,
        pathway=record.pathway,
        ruleset_version=record.ruleset_version,
        highlights={k: v for k, v in values.items() if v is not None},
    )


def notification_view(record: NotificationRecord) -> NotificationView:
    return NotificationView(
        id=record.id,
        kind=record.kind,
        demo=record.demo,
        assessment_id=record.assessment_id,
        created_at=record.created_at,
        read_at=record.read_at,
        payload=record.payload,
    )


@auth_router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, accounts: Accounts) -> AuthResponse:
    result = accounts.register(payload.phone, payload.pin, payload.name, payload.language, payload.consent)
    return AuthResponse(token=result.token, expires_at=result.expires_at, user=user_view(result.user))


@auth_router.post("/login", response_model=AuthResponse, responses=AUTH_ERRORS)
def login(payload: LoginRequest, accounts: Accounts) -> AuthResponse:
    result = accounts.login(payload.phone, payload.pin)
    return AuthResponse(token=result.token, expires_at=result.expires_at, user=user_view(result.user))


@me_router.get("", response_model=UserView, responses=AUTH_ERRORS)
def me(user: CurrentUser) -> UserView:
    return user_view(user)


@me_router.patch("", response_model=UserView, responses=AUTH_ERRORS)
def update_me(payload: ProfileUpdate, user: CurrentUser, accounts: Accounts) -> UserView:
    return user_view(accounts.update_profile(user, payload.name, payload.language))


@me_router.delete(
    "", status_code=status.HTTP_204_NO_CONTENT, responses=AUTH_ERRORS, summary="Delete my account and data"
)
def delete_me(user: CurrentUser, accounts: Accounts) -> Response:
    accounts.delete_account(user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@me_router.get("/export", responses=AUTH_ERRORS, summary="Download everything stored about me")
def export_me(user: CurrentUser, accounts: Accounts) -> dict[str, Any]:
    return accounts.export(user)


@me_router.get("/assessments", response_model=list[AssessmentSummary], responses=AUTH_ERRORS)
def list_assessments(user: CurrentUser, accounts: Accounts) -> list[AssessmentSummary]:
    return [summary(record) for record in accounts.assessments(user)]


@me_router.post(
    "/assessments",
    response_model=AssessmentSummary,
    status_code=status.HTTP_201_CREATED,
    responses=AUTH_ERRORS,
    summary="Save the current conversation's facts and result",
)
def save_assessment(payload: SaveAssessmentRequest, user: CurrentUser, accounts: Accounts) -> AssessmentSummary:
    return summary(accounts.save_assessment(user, payload.session_id, payload.title))


@me_router.get("/assessments/{assessment_id}", response_model=AssessmentDetail, responses=AUTH_ERRORS)
def get_assessment(assessment_id: AssessmentId, user: CurrentUser, accounts: Accounts) -> AssessmentDetail:
    record = accounts.assessment(user, assessment_id)
    sheet = FactSheet.model_validate(record.facts)
    facts = [
        fact_view(sheet.record(spec.name))
        for spec in sorted(FACT_CATALOG.values(), key=lambda s: s.priority)
        if spec.priority < CORE_PRIORITY_LIMIT or sheet.status(spec.name) is not FactStatus.PENDING
    ]
    return AssessmentDetail(
        **summary(record).model_dump(),
        facts=facts,
        decision=GSTDecision.model_validate(record.decision),
    )


@me_router.delete("/assessments/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT, responses=AUTH_ERRORS)
def delete_assessment(assessment_id: AssessmentId, user: CurrentUser, accounts: Accounts) -> Response:
    accounts.delete_assessment(user, assessment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@me_router.post(
    "/assessments/{assessment_id}/resume",
    response_model=SessionView,
    responses=AUTH_ERRORS,
    summary="Continue a saved assessment in a new conversation",
)
def resume_assessment(assessment_id: AssessmentId, user: CurrentUser, accounts: Accounts) -> SessionView:
    return accounts.resume(user, assessment_id)


@me_router.get("/notifications", response_model=NotificationList, responses=AUTH_ERRORS)
def notifications(user: CurrentUser, accounts: Accounts) -> NotificationList:
    items = [notification_view(n) for n in accounts.notifications(user)]
    return NotificationList(unread=sum(1 for n in items if n.read_at is None), items=items)


@me_router.post("/notifications/read", response_model=MarkReadResponse, responses=AUTH_ERRORS)
def mark_read(payload: MarkReadRequest, user: CurrentUser, accounts: Accounts) -> MarkReadResponse:
    return MarkReadResponse(updated=accounts.mark_read(user, payload.ids))


@me_router.post(
    "/policy-simulations",
    response_model=SimulationResult,
    responses=AUTH_ERRORS,
    summary="DEMO DATA: apply a hypothetical rule change to my saved assessments",
)
def simulate(
    payload: SimulationRequest,
    user: CurrentUser,
    policy: Policy,
    rulebook: Annotated[Rulebook, Depends(get_rulebook_dependency)],
) -> SimulationResult:
    scenario = policy.scenario(payload.scenario)
    if scenario is None:
        raise AccountError("unknown_scenario", "This demo scenario does not exist.")
    run = policy.simulate(user, scenario, rulebook)
    return SimulationResult(
        scenario=scenario.id,
        assessments_checked=run.assessments_checked,
        notifications_created=run.notifications_created,
    )


@policy_router.get("/scenarios", response_model=list[ScenarioView], summary="DEMO DATA: hypothetical rule changes")
def scenarios() -> list[ScenarioView]:
    return [
        ScenarioView(id=s.id, title=s.title, description=s.description, effective_from=s.effective_from)
        for s in SCENARIOS.values()
    ]
