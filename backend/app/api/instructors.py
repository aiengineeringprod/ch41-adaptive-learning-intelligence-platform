"""Instructor class insights (aggregated, pseudonymous, small cohorts suppressed) and controlled experiments."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorDep, SessionDep, SettingsDep, authorize
from app.core.audit import record_audit
from app.core.config import Settings
from app.core.security import Actor
from app.db.models import (
    Experiment,
    ExperimentAssignment,
    Learner,
    MasteryEstimate,
    Skill,
)
from app.db.queries import skill_graph
from app.domain.schemas import (
    Assignment,
    ExperimentCreate,
    ExperimentOut,
    InsightsOut,
    SkillInsight,
)

router = APIRouter(prefix="/v1", tags=["instructors", "experiments"])
_ERRORS = {401: {"description": "unauthenticated"}, 403: {"description": "policy denied"},
           409: {"description": "conflict"}, 422: {"description": "validation error"}}


@router.get("/instructors/classes/{class_id}/insights", response_model=InsightsOut,
            summary="Class insights: aggregate mastery per skill; cohorts below MIN_COHORT_SIZE are suppressed",
            responses=_ERRORS)
async def class_insights(class_id: str, actor: Actor = ActorDep, session: AsyncSession = SessionDep,
                         settings: Settings = SettingsDep) -> InsightsOut:
    await authorize(actor, "insights.read")
    minimum = settings.min_cohort_size
    learner_ids = select(Learner.id).where(Learner.tenant_id == actor.tenant_id, Learner.class_id == class_id,
                                           Learner.status == "active")
    learner_count = (await session.execute(select(func.count()).select_from(learner_ids.subquery()))).scalar_one()
    suppressed_cohort = learner_count < minimum
    skills, _ = await skill_graph(session, actor.tenant_id)
    rows = (await session.execute(
        select(Skill.code, func.count(MasteryEstimate.id), func.avg(MasteryEstimate.p_mastery))
        .join(MasteryEstimate, MasteryEstimate.skill_id == Skill.id)
        .where(MasteryEstimate.tenant_id == actor.tenant_id, MasteryEstimate.learner_id.in_(learner_ids),
               MasteryEstimate.evidence_count > 0)
        .group_by(Skill.code))).all()
    agg = {code: (n, mean) for code, n, mean in rows}
    skill_rows = []
    for code in sorted(skills):
        n, mean = agg.get(code, (0, None))
        suppressed = suppressed_cohort or n < minimum
        skill_rows.append(SkillInsight(
            skill_code=code,
            learners_with_evidence=None if suppressed else n,
            mean_mastery=None if suppressed or mean is None else round(float(mean), 4),
            suppressed=suppressed,
        ))
    await record_audit(session, actor, "insights.read", "class", class_id,
                       details={"learner_count": learner_count, "suppressed": suppressed_cohort})
    return InsightsOut(
        class_id=class_id,
        learner_count=None if suppressed_cohort else learner_count,
        suppressed=suppressed_cohort,
        min_cohort_size=minimum,
        skills=skill_rows,
        note="Pseudonymous aggregates only. Cells under the minimum cohort size are suppressed to prevent re-identification.",
    )


def assign_arm(experiment_id: str, learner_id: str, arms: list[str]) -> str:
    """Deterministic assignment: the same learner always receives the same arm for an experiment."""
    digest = hashlib.sha256(f"{experiment_id}:{learner_id}".encode()).hexdigest()
    return arms[int(digest[:12], 16) % len(arms)]


@router.post("/experiments", status_code=status.HTTP_201_CREATED, response_model=ExperimentOut,
             summary="Create a controlled experiment and assign learners deterministically", responses=_ERRORS)
async def create_experiment(body: ExperimentCreate, actor: Actor = ActorDep,
                            session: AsyncSession = SessionDep) -> ExperimentOut:
    await authorize(actor, "experiment.manage")
    if len(set(body.arms)) != len(body.arms):
        from app.core.errors import DomainError
        raise DomainError(422, "duplicate_arm", "experiment arms must be unique")
    exp = Experiment(tenant_id=actor.tenant_id, name=body.name, arms=list(body.arms), created_by=actor.subject)
    session.add(exp)
    await session.flush()
    valid = set((await session.execute(select(Learner.id).where(
        Learner.tenant_id == actor.tenant_id, Learner.id.in_(body.learner_ids)))).scalars().all())
    assignments = []
    for lid in dict.fromkeys(body.learner_ids):  # preserve order, drop duplicates
        if lid not in valid:
            continue
        arm = assign_arm(str(exp.id), str(lid), body.arms)
        session.add(ExperimentAssignment(tenant_id=actor.tenant_id, experiment_id=exp.id, learner_id=lid, arm=arm))
        assignments.append(Assignment(learner_id=lid, arm=arm))
    await session.flush()
    await record_audit(session, actor, "experiment.create", "experiment", str(exp.id),
                       details={"arms": body.arms, "assigned": len(assignments)})
    return ExperimentOut(id=exp.id, name=exp.name, arms=exp.arms, assignments=assignments,
                         created_at=exp.created_at or datetime.now(UTC))


@router.get("/experiments", response_model=list[ExperimentOut], summary="List experiments with assignments",
            responses=_ERRORS)
async def list_experiments(actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> list[ExperimentOut]:
    await authorize(actor, "experiment.manage")
    exps = (await session.execute(select(Experiment).where(Experiment.tenant_id == actor.tenant_id)
                                  .order_by(Experiment.created_at))).scalars().all()
    out = []
    for e in exps:
        rows = (await session.execute(select(ExperimentAssignment).where(
            ExperimentAssignment.experiment_id == e.id))).scalars().all()
        out.append(ExperimentOut(id=e.id, name=e.name, arms=e.arms,
                                 assignments=[Assignment(learner_id=r.learner_id, arm=r.arm) for r in rows],
                                 created_at=e.created_at))
    return out


__all__ = ["UUID", "router"]
