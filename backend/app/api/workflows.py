"""Primary workflow API: run the LangGraph orchestrator, control runs, feedback and instructor override."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.learner_context_agent import load_active_consent
from app.api.approvals import approval_out
from app.api.deps import (
    ActorDep,
    EmbedderDep,
    IdemKey,
    LLMDep,
    PageDep,
    SessionDep,
    SettingsDep,
    authorize,
    body_hash,
    idempotency_lookup,
    idempotency_store,
)
from app.core.audit import record_audit
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.security import Actor
from app.db.models import (
    Approval,
    Recommendation,
    RecommendationFeedback,
    Skill,
    WorkflowRun,
)
from app.db.queries import get_learner, load_run_out, recommendation_out
from app.domain.schemas import (
    ApprovalOut,
    FeedbackCreate,
    FeedbackOut,
    OverrideRequest,
    Page,
    RecommendationOut,
    RecommendRequest,
    WorkflowRunOut,
    WorkflowRunPage,
)
from app.embeddings.embedder import Embedder
from app.llm.client import LLMClient
from app.workflows import orchestrator
from app.workflows.approvals import propose_override

router = APIRouter(prefix="/v1", tags=["workflows"])
_ERRORS = {401: {"description": "unauthenticated"}, 403: {"description": "policy denied or consent required"},
           404: {"description": "not found in this tenant"}, 409: {"description": "invalid state or conflict"},
           422: {"description": "validation error"}}


@router.post("/interventions/recommend", status_code=status.HTTP_201_CREATED, response_model=WorkflowRunOut,
             summary="Run the primary workflow: context, mastery, mapping, planning, coaching, fairness",
             description="Runs the LangGraph orchestrator synchronously under the workflow timeout. Returns the run "
                         "with status succeeded | paused | failed | timed_out and proposed recommendations. "
                         "Recommendations are advisory and never auto-applied.",
             responses=_ERRORS)
async def recommend(body: RecommendRequest, actor: Actor = ActorDep, session: AsyncSession = SessionDep,
                    settings: Settings = SettingsDep, embedder: Embedder = EmbedderDep, llm: LLMClient = LLMDep,
                    idem_key: str | None = IdemKey, request: Request = None) -> JSONResponse:
    await authorize(actor, "workflow.run", body.learner_id)
    digest = body_hash(body.model_dump(mode="json"))
    replay = await idempotency_lookup(session, actor, "recommend", idem_key, digest)
    if replay is not None:
        code, payload = replay
        return JSONResponse(payload, status_code=code, headers={"Idempotent-Replayed": "true"})
    await get_learner(session, actor.tenant_id, body.learner_id)
    if await load_active_consent(session, actor.tenant_id, body.learner_id) is None:
        raise DomainError(403, "consent_required", "active consent for 'adaptive_practice' is required")
    cid = getattr(request.state, "correlation_id", "") or "none" if request else "none"
    run_id, _status = await orchestrator.start_run(
        session=session, actor=actor, learner_id=body.learner_id, goal=body.goal_skill_code,
        pause_after=body.pause_after_node, correlation_id=cid, settings=settings, embedder=embedder, llm=llm)
    out = await load_run_out(session, actor.tenant_id, run_id)
    payload = out.model_dump(mode="json")
    await idempotency_store(session, actor, "recommend", idem_key, digest, 201, payload)
    return JSONResponse(payload, status_code=201)


@router.get("/workflow-runs", response_model=WorkflowRunPage, summary="List workflow runs", responses=_ERRORS)
async def list_runs(learner_id: UUID | None = None, actor: Actor = ActorDep, page: Page = PageDep,
                    session: AsyncSession = SessionDep) -> WorkflowRunPage:
    await authorize(actor, "workflow.read", learner_id)
    stmt = select(WorkflowRun.id).where(WorkflowRun.tenant_id == actor.tenant_id)
    if actor.role == "learner":
        stmt = stmt.where(WorkflowRun.learner_id == UUID(actor.subject))
    elif learner_id:
        stmt = stmt.where(WorkflowRun.learner_id == learner_id)
    ids = (await session.execute(stmt.order_by(WorkflowRun.created_at.desc()))).scalars().all()
    total = len(ids)
    items = [await load_run_out(session, actor.tenant_id, i) for i in ids[page.offset: page.offset + page.limit]]
    return WorkflowRunPage(limit=page.limit, offset=page.offset, total=total, items=items)


@router.get("/workflow-runs/{run_id}", response_model=WorkflowRunOut, summary="Get a workflow run with steps and checkpoint",
            responses=_ERRORS)
async def get_run(run_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> WorkflowRunOut:
    await authorize(actor, "workflow.read")
    out = await load_run_out(session, actor.tenant_id, run_id)
    if actor.role == "learner" and str(out.learner_id) != actor.subject:
        raise DomainError(404, "workflow_run_not_found", "workflow run not found")
    return out


async def _control(session: AsyncSession, actor: Actor, run_id: UUID, action: str) -> WorkflowRunOut:
    await authorize(actor, "workflow.control")
    run = (await session.execute(select(WorkflowRun).where(
        WorkflowRun.tenant_id == actor.tenant_id, WorkflowRun.id == run_id))).scalar_one_or_none()
    if run is None:
        raise DomainError(404, "workflow_run_not_found", "workflow run not found")
    if run.status not in ("running", "paused"):
        raise DomainError(409, "invalid_state_transition", f"cannot {action} a run that is '{run.status}'")
    run.control = action
    await record_audit(session, actor, f"workflow.{action}", "workflow_run", str(run_id))
    await session.flush()
    return await load_run_out(session, actor.tenant_id, run_id)


@router.post("/workflow-runs/{run_id}/pause", response_model=WorkflowRunOut, summary="Request a pause at the next checkpoint",
             responses=_ERRORS)
async def pause_run(run_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> WorkflowRunOut:
    return await _control(session, actor, run_id, "pause")


@router.post("/workflow-runs/{run_id}/cancel", response_model=WorkflowRunOut,
             summary="Request cancellation at the next checkpoint", responses=_ERRORS)
async def cancel_run(run_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> WorkflowRunOut:
    return await _control(session, actor, run_id, "cancel")


@router.post("/workflow-runs/{run_id}/resume", response_model=WorkflowRunOut,
             summary="Resume from the last checkpoint (paused, failed or timed_out runs only)", responses=_ERRORS)
async def resume_run(run_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep,
                     settings: Settings = SettingsDep, embedder: Embedder = EmbedderDep,
                     llm: LLMClient = LLMDep) -> WorkflowRunOut:
    await authorize(actor, "workflow.control")
    await orchestrator.resume_run(session=session, actor=actor, run_id=run_id, correlation_id="resume",
                                  settings=settings, embedder=embedder, llm=llm)
    return await load_run_out(session, actor.tenant_id, run_id)


@router.get("/learners/{learner_id}/recommendations", response_model=list[RecommendationOut],
            summary="List a learner's recommendations (newest first)", responses=_ERRORS)
async def list_recommendations(learner_id: UUID, actor: Actor = ActorDep,
                               session: AsyncSession = SessionDep) -> list[RecommendationOut]:
    await authorize(actor, "workflow.read", learner_id)
    rows = (await session.execute(
        select(Recommendation, Skill.code).join(Skill, Skill.id == Recommendation.skill_id).where(
            Recommendation.tenant_id == actor.tenant_id, Recommendation.learner_id == learner_id)
        .order_by(Recommendation.created_at.desc()))).all()
    return [recommendation_out(r, code) for r, code in rows]


async def _load_rec(session: AsyncSession, tenant_id: str, rec_id: UUID) -> Recommendation:
    rec = (await session.execute(select(Recommendation).where(
        Recommendation.tenant_id == tenant_id, Recommendation.id == rec_id))).scalar_one_or_none()
    if rec is None:
        raise DomainError(404, "recommendation_not_found", "recommendation not found")
    return rec


@router.post("/recommendations/{rec_id}/feedback", status_code=status.HTTP_201_CREATED, response_model=FeedbackOut,
             summary="Learner or instructor feedback (accept, reject, helpful, contest)", responses=_ERRORS)
async def give_feedback(rec_id: UUID, body: FeedbackCreate, actor: Actor = ActorDep,
                        session: AsyncSession = SessionDep) -> FeedbackOut:
    rec = await _load_rec(session, actor.tenant_id, rec_id)
    await authorize(actor, "recommendation.feedback", rec.learner_id)
    row = RecommendationFeedback(tenant_id=actor.tenant_id, recommendation_id=rec.id, actor_id=actor.subject,
                                 actor_role=actor.role, kind=body.kind, comment=body.comment)
    session.add(row)
    if body.kind == "contest":
        rec.human_review_required = True  # contested items always go to a human
    await session.flush()
    await record_audit(session, actor, "recommendation.feedback", "recommendation", str(rec.id),
                       details={"kind": body.kind})
    return FeedbackOut(id=row.id, recommendation_id=rec.id, actor_role=actor.role, kind=body.kind,
                       comment=body.comment, created_at=row.created_at)


@router.post("/recommendations/{rec_id}/override", status_code=status.HTTP_202_ACCEPTED, response_model=ApprovalOut,
             summary="Instructor override: creates an approval request (nothing is applied yet)",
             description="Returns 202 with a proposed approval. A different instructor or admin must approve, "
                         "then execute it once through POST /v1/approvals/{id}/execute.",
             responses=_ERRORS)
async def override_recommendation(rec_id: UUID, body: OverrideRequest, actor: Actor = ActorDep,
                                  session: AsyncSession = SessionDep, settings: Settings = SettingsDep) -> ApprovalOut:
    await authorize(actor, "recommendation.override")
    rec = await _load_rec(session, actor.tenant_id, rec_id)
    if rec.status != "proposed":
        raise DomainError(409, "recommendation_not_overridable", f"recommendation is '{rec.status}'")
    open_approval = (await session.execute(select(Approval.id).where(
        Approval.tenant_id == actor.tenant_id, Approval.target_id == rec.id,
        Approval.status.in_(["proposed", "approved", "executing", "unknown_outcome"])))).first()
    if open_approval:
        raise DomainError(409, "approval_already_open", "an approval for this recommendation is already open")
    row = await propose_override(session, actor, rec, body.intervention_kind, body.reason, settings)
    return approval_out(row)


__all__ = ["FeedbackOut", "Page", "Skill", "WorkflowRunOut", "router"]
