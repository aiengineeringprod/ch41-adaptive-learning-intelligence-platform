"""Authentication (demo dev token), health (checks PostgreSQL) and service metadata."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import text

from app.core.config import DEV_ISSUER, Settings, get_settings
from app.core.errors import DomainError
from app.core.security import issue_dev_token
from app.db.session import new_session
from app.domain.schemas import (
    SCHEMA_VERSION,
    DevTokenRequest,
    DevTokenResponse,
    HealthOut,
)

router = APIRouter(prefix="/v1", tags=["system"])


@router.post("/auth/dev-token", response_model=DevTokenResponse, status_code=status.HTTP_200_OK,
             summary="DEMO ONLY: issue a dev token from the labelled dev issuer (refused in production)",
             responses={403: {"description": "dev issuer disabled (APP_ENV=production)"},
                        422: {"description": "validation error"}})
async def dev_token(body: DevTokenRequest, settings: Settings = Depends(get_settings)) -> DevTokenResponse:
    if settings.is_production or not settings.dev_token_enabled or settings.auth_mode != "dev":
        raise DomainError(403, "dev_issuer_disabled", "dev token issuer is disabled in this environment")
    token = issue_dev_token(body.subject, body.tenant_id, body.role, settings)
    return DevTokenResponse(access_token=token, issuer=DEV_ISSUER)


@router.get("/health", response_model=HealthOut, summary="Liveness and PostgreSQL readiness",
            responses={503: {"description": "database unavailable"}})
async def health() -> HealthOut:
    try:
        async with new_session() as s:
            await s.execute(text("SELECT 1"))
    except Exception as exc:  # DB outage must be reported, not hidden
        raise DomainError(503, "database_unavailable", f"database check failed: {type(exc).__name__}") from exc
    return HealthOut(status="ok", service="adaptive-learning-api", schema_version=SCHEMA_VERSION, database="ok")
