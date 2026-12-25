"""Read tool group: mastery lookup for a learner (derived features only, never raw answers)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.agents.knowledge_tracing_agent import load_mastery
from app.core.errors import DomainError
from app.tools.registry import ToolContext, ToolSpec


class GetMasteryInput(BaseModel):
    learner_id: UUID


async def get_mastery_handler(ctx: ToolContext, args: GetMasteryInput) -> dict[str, Any]:
    if ctx.actor.role == "learner" and str(args.learner_id) != ctx.actor.subject:
        raise DomainError(404, "learner_not_found", "learner not found")
    mastery = await load_mastery(ctx.session, ctx.actor.tenant_id, args.learner_id)
    return {
        "learner_id": str(args.learner_id),
        "skills": {
            code: {"p_mastery": m["p_mastery"], "uncertainty": m["uncertainty"],
                   "evidence_count": m["evidence_count"], "model_version": m["model_version"]}
            for code, m in sorted(mastery.items())
        },
    }


GET_MASTERY = ToolSpec(
    name="get_mastery",
    description="Read derived mastery estimates and uncertainty for one learner (read-only).",
    input_model=GetMasteryInput,
    handler=get_mastery_handler,
    roles=frozenset({"learner", "instructor", "admin", "analyst"}),
    side_effect="read",
    idempotent=True,
    timeout_s=5.0,
)
