"""Mutation tool group. A mutation tool can only PROPOSE: it creates an approval request.

It never applies the change. Applying requires a human approver (different from the requester)
and a single-use execute call through the approval gate (workflows/approvals.py).
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import DomainError
from app.db.models import Recommendation
from app.tools.registry import ToolContext, ToolSpec
from app.workflows.approvals import propose_override


class ProposeOverrideInput(BaseModel):
    recommendation_id: UUID
    intervention_kind: Literal["practice", "explanation", "review", "diagnostic"]
    reason: str = Field(min_length=10, max_length=500)


async def propose_override_handler(ctx: ToolContext, args: ProposeOverrideInput) -> dict[str, Any]:
    rec = (
        await ctx.session.execute(
            select(Recommendation).where(
                Recommendation.tenant_id == ctx.actor.tenant_id, Recommendation.id == args.recommendation_id
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        raise DomainError(404, "recommendation_not_found", "recommendation not found")
    approval = await propose_override(ctx.session, ctx.actor, rec, args.intervention_kind, args.reason, get_settings())
    return {"approval_id": str(approval.id), "status": approval.status, "requires_approval": True,
            "payload_hash": approval.payload_hash, "expires_at": approval.expires_at.isoformat()}


PROPOSE_OVERRIDE = ToolSpec(
    name="propose_recommendation_override",
    description="Propose (never apply) an override of a recommendation's intervention kind. Creates an approval request.",
    input_model=ProposeOverrideInput,
    handler=propose_override_handler,
    roles=frozenset({"instructor"}),
    side_effect="mutation",
    idempotent=False,
    timeout_s=5.0,
    requires_approval=True,
)
