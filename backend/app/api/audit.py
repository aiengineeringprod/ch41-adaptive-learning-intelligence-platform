"""Audit trail: append-only events with actor, action, resource, policy decision, approval and outcome."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorDep, PageDep, SessionDep, authorize
from app.core.security import Actor
from app.db.models import AuditEvent
from app.domain.schemas import AuditEventOut, AuditPage, Page

router = APIRouter(prefix="/v1/audit-events", tags=["audit"])


@router.get("", response_model=AuditPage, summary="List audit events (newest first)",
            responses={401: {"description": "unauthenticated"}, 403: {"description": "policy denied"}})
async def list_audit(actor: Actor = ActorDep, page: Page = PageDep, action: str | None = None,
                     session: AsyncSession = SessionDep) -> AuditPage:
    await authorize(actor, "audit.read")
    base = select(AuditEvent).where(AuditEvent.tenant_id == actor.tenant_id)
    if action:
        base = base.where(AuditEvent.action == action)
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (await session.execute(base.order_by(AuditEvent.created_at.desc(), AuditEvent.id)
                                  .limit(page.limit).offset(page.offset))).scalars().all()
    items = [AuditEventOut(id=r.id, actor_id=r.actor_id, actor_role=r.actor_role, action=r.action,
                           resource_type=r.resource_type, resource_id=r.resource_id, decision=r.decision,
                           approval_id=r.approval_id, outcome=r.outcome, correlation_id=r.correlation_id,
                           details=r.details, created_at=r.created_at) for r in rows]
    return AuditPage(limit=page.limit, offset=page.offset, total=total, items=items)
