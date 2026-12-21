from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import accounts, application, documents, gst, health, reports, sessions, speech

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(gst.router)
api_router.include_router(sessions.router)
api_router.include_router(documents.router)
api_router.include_router(documents.status_router)
api_router.include_router(reports.router)
api_router.include_router(application.router)
api_router.include_router(speech.router)
api_router.include_router(speech.understanding_router)
api_router.include_router(accounts.auth_router)
api_router.include_router(accounts.me_router)
api_router.include_router(accounts.policy_router)
