"""Approval gate API: propose (via override), approve (four-eyes), execute once, reconcile unknown outcomes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorDep, PageDep, SessionDep, SettingsDep, authorize
from app.core.config import Settings
from app.core.security import Actor
from app.db.models import Approval
from app.domain.schemas import ApprovalOut, ApprovalPage, Page
from app.workflows import approvals as gate

router = APIRouter(prefix="/v1/approvals", tags=["approvals"])
_ERRORS = {401: {"description": "unauthenticated"}, 403: {"description": "policy denied or four-eyes violation"},
           404: {"description": "approval not found in this tenant"},
           409: {"description": "invalid state, expired, or binding mismatch"}}


def approval_out(row: Approval) -> ApprovalOut:
    return ApprovalOut(
        id=row.id, action=row.action, target_type=row.target_type, target_id=row.target_id, status=row.status,
        requester_id=row.requester_id, approver_id=row.approver_id, payload=row.payload,
        payload_hash=row.payload_hash, outcome_detail=row.outcome_detail, expires_at=row.expires_at,
        created_at=row.created_at, updated_at=row.updated_at,
    )


@router.get("", response_model=ApprovalPage, summary="List approvals", responses=_ERRORS)
async def list_approvals(actor: Actor = ActorDep, page: Page = PageDep, status_filter: str | None = None,
                         session: AsyncSession = SessionDep) -> ApprovalPage:
    await authorize(actor, "approval.read")
    base = select(Approval).where(Approval.tenant_id == actor.tenant_id)
    if status_filter:
        base = base.where(Approval.status == status_filter)
    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    rows = (await session.execute(base.order_by(Approval.created_at.desc()).limit(page.limit).offset(page.offset))).scalars()
    return ApprovalPage(limit=page.limit, offset=page.offset, total=total, items=[approval_out(r) for r in rows])


@router.get("/{approval_id}", response_model=ApprovalOut, summary="Get an approval (state, binding, outcome)", responses=_ERRORS)
async def get_approval(approval_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> ApprovalOut:
    await authorize(actor, "approval.read")
    return approval_out(await gate.get_approval(session, actor.tenant_id, approval_id))


@router.post("/{approval_id}/approve", response_model=ApprovalOut, summary="Approve (approver must differ from requester)",
             responses=_ERRORS)
async def approve(approval_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> ApprovalOut:
    await authorize(actor, "approval.approve")
    return approval_out(await gate.approve(session, actor, approval_id))


@router.post("/{approval_id}/execute", response_model=ApprovalOut,
             summary="Execute an approved action exactly once; a timeout becomes unknown_outcome",
             responses=_ERRORS)
async def execute(approval_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep,
                  settings: Settings = SettingsDep) -> ApprovalOut:
    await authorize(actor, "approval.execute")
    return approval_out(await gate.execute(session, actor, approval_id, settings))


@router.post("/{approval_id}/reconcile", response_model=ApprovalOut,
             summary="Resolve unknown_outcome by reading the real target state (never retries blindly)",
             responses=_ERRORS)
async def reconcile(approval_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> ApprovalOut:
    await authorize(actor, "approval.execute")
    return approval_out(await gate.reconcile(session, actor, approval_id))
