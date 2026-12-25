"""Assessment attempts (evidence capture) and learner mastery (PRD 7, 10). Idempotent on Idempotency-Key."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import knowledge_tracing_agent
from app.agents.assessment_coach_agent import coach
from app.agents.learner_context_agent import load_active_consent
from app.api.deps import (
    ActorDep,
    IdemKey,
    LLMDep,
    SessionDep,
    authorize,
    body_hash,
    idempotency_lookup,
    idempotency_store,
)
from app.core.audit import record_audit
from app.core.errors import DomainError
from app.core.security import Actor
from app.core.telemetry import ATTEMPTS
from app.db.models import AssessmentItem, Attempt, Skill
from app.db.queries import get_learner, mastery_views
from app.domain.schemas import AttemptCreate, AttemptOut, MasteryList
from app.llm.client import LLMClient

router = APIRouter(prefix="/v1", tags=["attempts"])
_ERRORS = {
    401: {"description": "unauthenticated"},
    403: {"description": "policy denied or consent required/withdrawn"},
    404: {"description": "learner or item not found in this tenant"},
    409: {"description": "Idempotency-Key reused with a different body"},
    422: {"description": "validation error"},
}


@router.post("/attempts", status_code=status.HTTP_201_CREATED, response_model=AttemptOut,
             summary="Submit an assessment attempt (evidence capture and BKT mastery update)",
             description="Send an `Idempotency-Key` header to make retries safe: the same key with the same body "
                         "returns the original response; the same key with a different body returns 409.",
             responses=_ERRORS)
async def submit_attempt(body: AttemptCreate, actor: Actor = ActorDep, session: AsyncSession = SessionDep,
                         idem_key: str | None = IdemKey, llm: LLMClient = LLMDep):
    await authorize(actor, "attempt.submit", body.learner_id)
    digest = body_hash(body.model_dump(mode="json"))
    replay = await idempotency_lookup(session, actor, "attempts", idem_key, digest)
    if replay is not None:
        code, payload = replay
        return JSONResponse(payload, status_code=code, headers={"Idempotent-Replayed": "true"})

    await get_learner(session, actor.tenant_id, body.learner_id)
    if await load_active_consent(session, actor.tenant_id, body.learner_id) is None:
        raise DomainError(403, "consent_required", "active consent for 'adaptive_practice' is required")
    item_row = (await session.execute(
        select(AssessmentItem, Skill).join(Skill, Skill.id == AssessmentItem.skill_id).where(
            AssessmentItem.tenant_id == actor.tenant_id, AssessmentItem.code == body.item_code)
    )).one_or_none()
    if item_row is None:
        raise DomainError(404, "item_not_found", "assessment item not found")
    item, skill = item_row
    correct = body.selected_answer == item.answer_key  # answer key is compared server-side only
    event_time = body.event_time or datetime.now(UTC)
    attempt = Attempt(tenant_id=actor.tenant_id, learner_id=body.learner_id, item_id=item.id,
                      selected_answer=body.selected_answer, correct=correct, event_time=event_time,
                      idempotency_key=idem_key, actor_id=actor.subject)
    session.add(attempt)
    await session.flush()
    await knowledge_tracing_agent.apply_attempt(
        session, tenant_id=actor.tenant_id, learner_id=body.learner_id, skill_id=skill.id,
        skill_code=skill.code, attempt_id=attempt.id, correct=correct, event_time=event_time)
    feedback = (await coach(llm, skill_name=skill.name, hint=item.hint or "Review the definition.",
                            correct=correct, answer_key=item.answer_key, choices=list(item.choices))).data["feedback"]
    view = {m.skill_code: m for m in await mastery_views(session, actor.tenant_id, body.learner_id)}
    out = AttemptOut(attempt_id=attempt.id, learner_id=body.learner_id, item_code=item.code,
                     skill_code=skill.code, correct=correct, feedback=feedback, mastery=view[skill.code])
    await record_audit(session, actor, "attempt.submit", "attempt", str(attempt.id),
                       details={"item_code": item.code, "skill_code": skill.code, "correct": correct})
    ATTEMPTS.labels(str(correct).lower()).inc()
    payload = out.model_dump(mode="json")
    await idempotency_store(session, actor, "attempts", idem_key, digest, 201, payload)
    return JSONResponse(payload, status_code=201)


@router.get("/learners/{learner_id}/mastery", response_model=MasteryList,
            summary="Mastery estimates with uncertainty, interval and unmet prerequisites",
            responses={401: {"description": "unauthenticated"}, 403: {"description": "policy denied"},
                       404: {"description": "learner not found"}})
async def get_mastery(learner_id: UUID, actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> MasteryList:
    await authorize(actor, "mastery.read", learner_id)
    await get_learner(session, actor.tenant_id, learner_id)
    return MasteryList(learner_id=learner_id, items=await mastery_views(session, actor.tenant_id, learner_id))
