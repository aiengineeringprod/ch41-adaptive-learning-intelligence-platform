"""Demo personas for the UI sign-in screen. Synthetic identities only; disabled when APP_ENV=production."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.errors import DomainError
from app.db.models import Learner
from app.db.session import new_session
from app.domain.schemas import Base

router = APIRouter(prefix="/v1/demo", tags=["demo"])
TENANT = "institution-demo"


class Persona(Base):
    label: str
    subject: str
    tenant_id: str
    role: str


@router.get("/personas", response_model=list[Persona], summary="Demo personas for sign-in (dev only)",
            responses={404: {"description": "not available in production"}})
async def personas(settings: Settings = Depends(get_settings)) -> list[Persona]:
    if settings.is_production or not settings.dev_token_enabled or settings.auth_mode != "dev":
        raise DomainError(404, "not_found", "demo personas are not available")
    out = [
        Persona(label="Instructor (Ana)", subject="instructor-ana", tenant_id=TENANT, role="instructor"),
        Persona(label="Admin (Root)", subject="admin-root", tenant_id=TENANT, role="admin"),
        Persona(label="Analyst (Lee)", subject="analyst-lee", tenant_id=TENANT, role="analyst"),
    ]
    async with new_session(TENANT) as session:  # bound to the demo tenant (RLS-safe)
        learners = (await session.execute(select(Learner).where(Learner.tenant_id == TENANT, Learner.status == "active")
                                          .order_by(Learner.pseudonym))).scalars().all()
    for lr in learners:
        out.append(Persona(label=f"Learner ({lr.pseudonym})", subject=str(lr.id), tenant_id=TENANT, role="learner"))
    return out
