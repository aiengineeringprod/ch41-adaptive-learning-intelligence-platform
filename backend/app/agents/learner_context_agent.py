"""Learner Context Agent: builds a MINIMAL context from consented data and stated goals.

Only pseudonym-level fields are loaded (no names, no free-text profile). Processing for the
`adaptive_practice` purpose stops when consent is missing or withdrawn (PRD 17).
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentOutput
from app.core.errors import DomainError
from app.core.telemetry import AGENT_TRANSITIONS
from app.db.models import ConsentRecord, Learner

AGENT = "learner_context"
PURPOSE = "adaptive_practice"


async def load_active_consent(session: AsyncSession, tenant_id: str, learner_id: UUID) -> ConsentRecord | None:
    stmt = (
        select(ConsentRecord)
        .where(
            ConsentRecord.tenant_id == tenant_id,
            ConsentRecord.learner_id == learner_id,
            ConsentRecord.purpose == PURPOSE,
            ConsentRecord.withdrawn_at.is_(None),
        )
        .order_by(ConsentRecord.granted_at.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def run(session: AsyncSession, tenant_id: str, learner_id: UUID) -> AgentOutput:
    """Returns AgentOutput whose data is the learner context. Raises 404 or 403 (consent)."""
    learner = (
        await session.execute(
            select(Learner).where(
                Learner.tenant_id == tenant_id, Learner.id == learner_id, Learner.status == "active"
            )
        )
    ).scalar_one_or_none()
    if learner is None:
        AGENT_TRANSITIONS.labels(AGENT, "not_found").inc()
        raise DomainError(404, "learner_not_found", "learner not found")
    consent = await load_active_consent(session, tenant_id, learner_id)
    if consent is None:
        AGENT_TRANSITIONS.labels(AGENT, "consent_required").inc()
        raise DomainError(403, "consent_required", f"active consent for '{PURPOSE}' is required")
    AGENT_TRANSITIONS.labels(AGENT, "succeeded").inc()
    context = {
        "learner_id": str(learner.id),
        "class_id": learner.class_id,
        "age_band": learner.age_band,
        "goal_skill_code": learner.goal_skill_code,
        "consent_basis": consent.basis,
        "consent_policy_version": consent.policy_version,
    }
    return AgentOutput(agent=AGENT, summary="minimal learner context built under active consent", data=context)
