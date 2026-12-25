"""Knowledge Tracing Agent: updates per-skill mastery from answer evidence with a transparent BKT baseline.

Raw evidence (EvidenceEvent) is stored separately from the derived MasteryEstimate. `replay`
recomputes mastery from evidence so the incremental value can be audited against it.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentOutput
from app.db.models import EvidenceEvent, MasteryEstimate, Skill
from app.domain import bkt

AGENT = "knowledge_tracing"


async def load_mastery(session: AsyncSession, tenant_id: str, learner_id: UUID) -> dict[str, dict]:
    """skill_code -> {p_mastery, uncertainty, evidence_count, model_version, skill_id}."""
    stmt = (
        select(MasteryEstimate, Skill.code)
        .join(Skill, Skill.id == MasteryEstimate.skill_id)
        .where(MasteryEstimate.tenant_id == tenant_id, MasteryEstimate.learner_id == learner_id)
    )
    out: dict[str, dict] = {}
    for est, code in (await session.execute(stmt)).all():
        out[code] = {
            "skill_id": str(est.skill_id),
            "p_mastery": est.p_mastery,
            "uncertainty": est.uncertainty,
            "evidence_count": est.evidence_count,
            "model_version": est.model_version,
        }
    return out


async def recent_evidence(
    session: AsyncSession, tenant_id: str, learner_id: UUID, skill_id: UUID, limit: int = 5
) -> list[tuple[str, bool]]:
    """Most recent (attempt_id, correct) pairs for one skill, newest first."""
    stmt = (
        select(EvidenceEvent.attempt_id, EvidenceEvent.observed_correct)
        .where(
            EvidenceEvent.tenant_id == tenant_id,
            EvidenceEvent.learner_id == learner_id,
            EvidenceEvent.skill_id == skill_id,
        )
        .order_by(EvidenceEvent.event_time.desc())
        .limit(limit)
    )
    return [(str(a), bool(c)) for a, c in (await session.execute(stmt)).all()]


def wrong_streak(recent: list[tuple[str, bool]]) -> int:
    streak = 0
    for _, correct in recent:
        if correct:
            break
        streak += 1
    return streak


async def apply_attempt(
    session: AsyncSession,
    *,
    tenant_id: str,
    learner_id: UUID,
    skill_id: UUID,
    skill_code: str,
    attempt_id: UUID,
    correct: bool,
    event_time: datetime,
) -> dict:
    """Append evidence, then update the derived BKT estimate. Returns the new mastery state."""
    session.add(
        EvidenceEvent(
            tenant_id=tenant_id,
            learner_id=learner_id,
            skill_id=skill_id,
            attempt_id=attempt_id,
            observed_correct=correct,
            event_time=event_time,
        )
    )
    est = (
        await session.execute(
            select(MasteryEstimate).where(
                MasteryEstimate.tenant_id == tenant_id,
                MasteryEstimate.learner_id == learner_id,
                MasteryEstimate.skill_id == skill_id,
            )
        )
    ).scalar_one_or_none()
    if est is None:
        est = MasteryEstimate(
            tenant_id=tenant_id,
            learner_id=learner_id,
            skill_id=skill_id,
            p_mastery=bkt.DEFAULT_PARAMS.p_init,
            uncertainty=1.0,
            evidence_count=0,
            model_version=bkt.MODEL_VERSION,
        )
        session.add(est)
    est.p_mastery = bkt.update_mastery(est.p_mastery, correct)
    est.evidence_count += 1
    est.uncertainty = bkt.uncertainty(est.evidence_count)
    est.model_version = bkt.MODEL_VERSION
    await session.flush()
    low, high = bkt.interval95(est.p_mastery, est.evidence_count)
    return {
        "skill_code": skill_code,
        "p_mastery": round(est.p_mastery, 4),
        "interval_low": low,
        "interval_high": high,
        "uncertainty": est.uncertainty,
        "evidence_count": est.evidence_count,
        "model_version": est.model_version,
    }


def replay(observations: list[bool]) -> dict:
    """Pure replay from evidence; must equal the incremental estimate (tested)."""
    p = bkt.replay(observations)
    n = len(observations)
    return {"p_mastery": round(p, 4), "evidence_count": n, "uncertainty": bkt.uncertainty(n)}


def summarize(mastery: dict[str, dict]) -> AgentOutput:
    return AgentOutput(
        agent=AGENT,
        summary=f"mastery updated for {len(mastery)} skill(s) with {bkt.MODEL_VERSION}",
        data={"skills": len(mastery), "model_version": bkt.MODEL_VERSION},
    )
