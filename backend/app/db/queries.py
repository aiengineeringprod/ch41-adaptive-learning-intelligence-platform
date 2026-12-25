"""Tenant-scoped read helpers shared by routers and tools. Every query filters by tenant_id."""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.db.models import (
    Learner,
    MasteryEstimate,
    Recommendation,
    Skill,
    SkillPrerequisite,
    WorkflowRun,
)
from app.domain import bkt
from app.domain.graph import unmet_prerequisites
from app.domain.schemas import MasteryOut, RecommendationOut, StepOut, WorkflowRunOut


async def skill_graph(session: AsyncSession, tenant_id: str) -> tuple[dict[str, Skill], dict[str, list[str]]]:
    skills = (await session.execute(select(Skill).where(Skill.tenant_id == tenant_id))).scalars().all()
    by_id = {s.id: s for s in skills}
    prereqs: dict[str, list[str]] = {s.code: [] for s in skills}
    edges = (await session.execute(
        select(SkillPrerequisite).where(SkillPrerequisite.tenant_id == tenant_id))).scalars().all()
    for e in edges:
        prereqs[by_id[e.skill_id].code].append(by_id[e.prerequisite_id].code)
    return {s.code: s for s in skills}, {k: sorted(v) for k, v in prereqs.items()}


async def get_learner(session: AsyncSession, tenant_id: str, learner_id: UUID, *, include_deleted: bool = False) -> Learner:
    stmt = select(Learner).where(Learner.tenant_id == tenant_id, Learner.id == learner_id)
    if not include_deleted:
        stmt = stmt.where(Learner.status == "active")
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "learner_not_found", "learner not found")
    return row


async def mastery_views(session: AsyncSession, tenant_id: str, learner_id: UUID) -> list[MasteryOut]:
    skills, prereqs = await skill_graph(session, tenant_id)
    est_rows = (await session.execute(
        select(MasteryEstimate, Skill.code)
        .join(Skill, Skill.id == MasteryEstimate.skill_id)
        .where(MasteryEstimate.tenant_id == tenant_id, MasteryEstimate.learner_id == learner_id)
    )).all()
    est = {code: e for e, code in est_rows}
    p_by_skill = {code: (est[code].p_mastery if code in est else bkt.DEFAULT_PARAMS.p_init) for code in skills}
    out = []
    for code in sorted(skills):
        e = est.get(code)
        p = p_by_skill[code]
        n = e.evidence_count if e else 0
        low, high = bkt.interval95(p, n)
        out.append(MasteryOut(
            skill_code=code,
            p_mastery=round(p, 4),
            interval_low=low,
            interval_high=high,
            uncertainty=e.uncertainty if e else 1.0,
            evidence_count=n,
            model_version=e.model_version if e else bkt.MODEL_VERSION,
            unmet_prerequisites=unmet_prerequisites(prereqs.get(code, []), p_by_skill),
        ))
    return out


async def load_run_out(session: AsyncSession, tenant_id: str, run_id: UUID) -> WorkflowRunOut:
    run = (await session.execute(
        select(WorkflowRun).where(WorkflowRun.tenant_id == tenant_id, WorkflowRun.id == run_id))).scalar_one_or_none()
    if run is None:
        raise DomainError(404, "workflow_run_not_found", "workflow run not found")
    recs = (await session.execute(
        select(Recommendation, Skill.code)
        .join(Skill, Skill.id == Recommendation.skill_id)
        .where(Recommendation.tenant_id == tenant_id, Recommendation.workflow_run_id == run_id)
        .order_by(Recommendation.created_at, Recommendation.id)
    )).all()
    return WorkflowRunOut(
        id=run.id,
        learner_id=run.learner_id,
        kind=run.kind,
        status=run.status,
        next_node=run.next_node,
        steps=[StepOut(**s) for s in (run.steps or [])],
        error=run.error,
        correlation_id=run.correlation_id,
        created_at=run.created_at,
        updated_at=run.updated_at,
        recommendations=[recommendation_out(r, code) for r, code in recs],
    )


def recommendation_out(rec: Recommendation, skill_code: str) -> RecommendationOut:
    return RecommendationOut(
        id=rec.id,
        learner_id=rec.learner_id,
        skill_code=skill_code,
        intervention_kind=rec.intervention_kind,
        target_item_code=rec.target_item_code,
        rationale=rec.rationale,
        confidence=rec.confidence,
        uncertainty=rec.uncertainty,
        evidence_refs=rec.evidence_refs,
        provenance=rec.provenance,
        human_review_required=rec.human_review_required,
        status=rec.status,
        created_at=rec.created_at,
    )


def group_counts(pairs: list[tuple[str, int]]) -> dict[str, int]:
    acc: dict[str, int] = defaultdict(int)
    for k, v in pairs:
        acc[k] += v
    return dict(acc)
