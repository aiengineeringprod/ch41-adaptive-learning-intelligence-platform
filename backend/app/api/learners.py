"""Learners, consent (grant and withdraw), data export and deletion (PRD 9, 12, 17)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.learner_context_agent import load_active_consent
from app.api.deps import ActorDep, SessionDep, authorize
from app.core.audit import record_audit
from app.core.errors import DomainError
from app.core.security import Actor
from app.db.models import (
    Attempt,
    ConsentRecord,
    EvidenceEvent,
    ExperimentAssignment,
    Learner,
    MasteryEstimate,
    Recommendation,
    RecommendationFeedback,
    WorkflowRun,
)
from app.db.queries import get_learner, mastery_views
from app.domain.schemas import (
    ConsentCreate,
    ConsentOut,
    DeletionOut,
    ExportOut,
    LearnerCreate,
    LearnerOut,
)

router = APIRouter(prefix="/v1", tags=["learners"])
_ERRORS = {
    401: {"description": "missing or invalid bearer token"},
    403: {"description": "policy denied or consent required"},
    404: {"description": "not found in this tenant"},
    409: {"description": "conflict (duplicate pseudonym)"},
    422: {"description": "validation error (e.g. guardian consent required for under-13)"},
}


def _learner_out(row: Learner) -> LearnerOut:
    return LearnerOut(id=row.id, pseudonym=row.pseudonym, class_id=row.class_id, age_band=row.age_band,
                      goal_skill_code=row.goal_skill_code, status=row.status, created_at=row.created_at)


def _consent_out(row: ConsentRecord) -> ConsentOut:
    return ConsentOut(id=row.id, learner_id=row.learner_id, purpose=row.purpose, basis=row.basis,
                      granted_by=row.granted_by, policy_version=row.policy_version,
                      granted_at=row.granted_at, withdrawn_at=row.withdrawn_at)


@router.post("/learners", status_code=status.HTTP_201_CREATED, response_model=LearnerOut,
             summary="Create a pseudonymous learner profile", responses=_ERRORS)
async def create_learner(body: LearnerCreate, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> LearnerOut:
    await authorize(actor, "learner.create")
    exists = (await session.execute(select(Learner.id).where(
        Learner.tenant_id == actor.tenant_id, Learner.pseudonym == body.pseudonym))).scalar_one_or_none()
    if exists:
        raise DomainError(409, "pseudonym_taken", "pseudonym already exists in this institution")
    row = Learner(tenant_id=actor.tenant_id, pseudonym=body.pseudonym, class_id=body.class_id,
                  age_band=body.age_band, goal_skill_code=body.goal_skill_code)
    session.add(row)
    await session.flush()
    await record_audit(session, actor, "learner.create", "learner", str(row.id),
                       details={"class_id": body.class_id, "age_band": body.age_band})
    return _learner_out(row)


@router.get("/learners/{learner_id}", response_model=LearnerOut, summary="Get a learner profile", responses=_ERRORS)
async def get_learner_profile(learner_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> LearnerOut:
    await authorize(actor, "learner.read", learner_id)
    return _learner_out(await get_learner(session, actor.tenant_id, learner_id))


@router.post("/learners/{learner_id}/consents", status_code=status.HTTP_201_CREATED, response_model=ConsentOut,
             summary="Grant consent for a processing purpose", responses=_ERRORS)
async def grant_consent(learner_id: UUID, body: ConsentCreate, actor: Actor = ActorDep,
                        session: AsyncSession = SessionDep) -> ConsentOut:
    await authorize(actor, "consent.grant", learner_id)
    learner = await get_learner(session, actor.tenant_id, learner_id)
    if learner.age_band == "under_13" and body.basis != "guardian":
        raise DomainError(422, "guardian_consent_required", "learners under 13 require guardian consent")
    row = ConsentRecord(tenant_id=actor.tenant_id, learner_id=learner_id, purpose=body.purpose, basis=body.basis,
                        granted_by=body.granted_by, policy_version=body.policy_version)
    session.add(row)
    await session.flush()
    await record_audit(session, actor, "consent.grant", "consent", str(row.id),
                       details={"purpose": body.purpose, "basis": body.basis})
    return _consent_out(row)


@router.post("/learners/{learner_id}/consents/{consent_id}/withdraw", response_model=ConsentOut,
             summary="Withdraw consent; future processing stops and derived recommendations are suspended",
             responses=_ERRORS)
async def withdraw_consent(learner_id: UUID, consent_id: UUID, actor: Actor = ActorDep,
                           session: AsyncSession = SessionDep) -> ConsentOut:
    await authorize(actor, "consent.withdraw", learner_id)
    row = (await session.execute(select(ConsentRecord).where(
        ConsentRecord.tenant_id == actor.tenant_id, ConsentRecord.id == consent_id,
        ConsentRecord.learner_id == learner_id))).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "consent_not_found", "consent not found")
    if row.withdrawn_at is None:
        row.withdrawn_at = datetime.now(UTC)
        # documented data handling: open recommendations for the purpose are suspended, never deleted silently
        suspended = await session.execute(
            update(Recommendation)
            .where(Recommendation.tenant_id == actor.tenant_id, Recommendation.learner_id == learner_id,
                   Recommendation.status == "proposed")
            .values(status="suspended")
        )
        await record_audit(session, actor, "consent.withdraw", "consent", str(row.id),
                           details={"purpose": row.purpose, "recommendations_suspended": suspended.rowcount})
    return _consent_out(row)


@router.get("/learners/{learner_id}/export", response_model=ExportOut, summary="Export a learner's data (portability)",
            responses=_ERRORS)
async def export_learner(learner_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> ExportOut:
    await authorize(actor, "learner.export", learner_id)
    learner = await get_learner(session, actor.tenant_id, learner_id)
    consents = (await session.execute(select(ConsentRecord).where(
        ConsentRecord.tenant_id == actor.tenant_id, ConsentRecord.learner_id == learner_id))).scalars().all()
    attempts = (await session.execute(select(Attempt).where(
        Attempt.tenant_id == actor.tenant_id, Attempt.learner_id == learner_id))).scalars().all()
    mastery = await mastery_views(session, actor.tenant_id, learner_id)
    await record_audit(session, actor, "learner.export", "learner", str(learner_id))
    return ExportOut(
        learner=_learner_out(learner),
        consents=[_consent_out(c) for c in consents],
        attempts=[{"attempt_id": str(a.id), "event_time": a.event_time.isoformat(), "correct": a.correct}
                  for a in attempts],
        mastery=[m.model_dump(mode="json") for m in mastery],
        note="Answer keys, raw prompts and internal model parameters are never included.",
    )


@router.delete("/learners/{learner_id}", response_model=DeletionOut, summary="Delete a learner's data (retention and deletion workflow)",
               responses=_ERRORS)
async def delete_learner(learner_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> DeletionOut:
    await authorize(actor, "learner.delete", learner_id)
    learner = await get_learner(session, actor.tenant_id, learner_id)
    t = actor.tenant_id
    removed: dict[str, int] = {}
    rec_ids = select(Recommendation.id).where(Recommendation.tenant_id == t, Recommendation.learner_id == learner_id)
    removed["recommendation_feedback"] = (await session.execute(delete(RecommendationFeedback).where(
        RecommendationFeedback.recommendation_id.in_(rec_ids)))).rowcount
    for label, model in (
        ("recommendations", Recommendation),
        ("workflow_runs", WorkflowRun),
        ("evidence_events", EvidenceEvent),
        ("mastery_estimates", MasteryEstimate),
        ("experiment_assignments", ExperimentAssignment),
        ("consent_records", ConsentRecord),
        ("attempts", Attempt),
    ):
        removed[label] = (await session.execute(delete(model).where(
            model.tenant_id == t, model.learner_id == learner_id))).rowcount
    learner.status = "deleted"
    learner.deleted_at = datetime.now(UTC)
    learner.pseudonym = f"deleted-{learner_id.hex[:12]}"
    learner.goal_skill_code = None
    await record_audit(session, actor, "learner.delete", "learner", str(learner_id), details={"removed": removed})
    return DeletionOut(learner_id=learner_id, status="deleted", removed=removed)


__all__ = ["Actor", "load_active_consent", "router"]
