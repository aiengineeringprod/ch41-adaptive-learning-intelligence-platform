"""Curriculum: versioned skill graph, learning objects and assessment items (PRD 8, 9)."""

from __future__ import annotations

from fastapi import APIRouter, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorDep, PageDep, SessionDep, authorize
from app.core.audit import record_audit
from app.core.errors import DomainError
from app.core.security import Actor
from app.db.models import AssessmentItem, LearningObject, Skill, SkillPrerequisite
from app.db.queries import skill_graph
from app.domain.graph import CycleError, assert_acyclic
from app.domain.schemas import (
    CurriculumImport,
    CurriculumImportResult,
    ItemOut,
    Page,
    SkillOut,
    SkillPage,
)

router = APIRouter(prefix="/v1/curriculum", tags=["curriculum"])
_ERRORS = {401: {"description": "unauthenticated"}, 403: {"description": "policy denied"},
           409: {"description": "prerequisite cycle"}, 422: {"description": "invalid graph reference"}}


@router.post("/import", response_model=CurriculumImportResult, status_code=status.HTTP_200_OK,
             summary="Import or update the skill graph, learning objects and items (idempotent upsert)",
             responses=_ERRORS)
async def import_curriculum(body: CurriculumImport, actor: Actor = ActorDep,
                            session: AsyncSession = SessionDep) -> CurriculumImportResult:
    await authorize(actor, "curriculum.import")
    codes = [s.code for s in body.skills]
    if len(codes) != len(set(codes)):
        raise DomainError(422, "duplicate_skill_code", "skill codes must be unique in one import")
    existing, existing_prereqs = await skill_graph(session, actor.tenant_id)
    known = set(codes) | set(existing)
    edges: dict[str, list[str]] = {}
    for s in body.skills:
        missing = [p for p in s.prerequisites if p not in known]
        if missing:
            raise DomainError(422, "unknown_prerequisite", f"skill '{s.code}' references unknown {missing}")
        edges[s.code] = list(s.prerequisites)
    merged_edges = {**existing_prereqs, **edges}
    try:
        assert_acyclic(merged_edges)
    except CycleError as exc:
        raise DomainError(409, "prerequisite_cycle", str(exc)) from exc

    version_max = 0
    for s in body.skills:
        row = existing.get(s.code)
        if row is None:
            row = Skill(tenant_id=actor.tenant_id, code=s.code, name=s.name, description=s.description, version=1)
            session.add(row)
            await session.flush()
        elif (row.name, row.description) != (s.name, s.description):
            row.name, row.description, row.version = s.name, s.description, row.version + 1
        existing[s.code] = row
        version_max = max(version_max, row.version)
    await session.flush()
    for s in body.skills:
        skill = existing[s.code]
        await session.execute(delete(SkillPrerequisite).where(SkillPrerequisite.skill_id == skill.id))
        for p in s.prerequisites:
            session.add(SkillPrerequisite(tenant_id=actor.tenant_id, skill_id=skill.id, prerequisite_id=existing[p].id))
    for lo in body.learning_objects:
        if lo.skill_code not in existing:
            raise DomainError(422, "unknown_skill", f"learning object '{lo.code}' references unknown skill")
        row = (await session.execute(select(LearningObject).where(
            LearningObject.tenant_id == actor.tenant_id, LearningObject.code == lo.code))).scalar_one_or_none()
        if row is None:
            session.add(LearningObject(tenant_id=actor.tenant_id, code=lo.code, skill_id=existing[lo.skill_code].id,
                                       title=lo.title, objective=lo.objective))
        else:
            row.skill_id, row.title, row.objective, row.version = (
                existing[lo.skill_code].id, lo.title, lo.objective, row.version + 1)
    for it in body.items:
        if it.skill_code not in existing:
            raise DomainError(422, "unknown_skill", f"item '{it.code}' references unknown skill")
        row = (await session.execute(select(AssessmentItem).where(
            AssessmentItem.tenant_id == actor.tenant_id, AssessmentItem.code == it.code))).scalar_one_or_none()
        if row is None:
            session.add(AssessmentItem(tenant_id=actor.tenant_id, code=it.code,
                                       skill_id=existing[it.skill_code].id, prompt=it.prompt,
                                       choices=list(it.choices), answer_key=it.answer_key,
                                       difficulty=it.difficulty, hint=it.hint))
        else:
            row.skill_id, row.prompt, row.choices = existing[it.skill_code].id, it.prompt, list(it.choices)
            row.answer_key, row.difficulty, row.hint = it.answer_key, it.difficulty, it.hint
            row.version += 1
    await session.flush()
    await record_audit(session, actor, "curriculum.import", "curriculum", "",
                       details={"skills": len(body.skills), "items": len(body.items),
                                "learning_objects": len(body.learning_objects)})
    return CurriculumImportResult(skills_upserted=len(body.skills),
                                  learning_objects_upserted=len(body.learning_objects),
                                  items_upserted=len(body.items), graph_version=version_max)


@router.get("/skills", response_model=SkillPage, summary="List skills with prerequisites", responses=_ERRORS)
async def list_skills(actor: Actor = ActorDep, page: Page = PageDep, session: AsyncSession = SessionDep) -> SkillPage:
    await authorize(actor, "curriculum.read")
    skills, prereqs = await skill_graph(session, actor.tenant_id)
    ordered = sorted(skills.values(), key=lambda s: s.code)
    items = [SkillOut(code=s.code, name=s.name, description=s.description, version=s.version,
                      prerequisites=prereqs.get(s.code, []))
             for s in ordered[page.offset: page.offset + page.limit]]
    return SkillPage(limit=page.limit, offset=page.offset, total=len(ordered), items=items)


@router.get("/items", response_model=list[ItemOut], summary="List assessment items WITHOUT answer keys", responses=_ERRORS)
async def list_items(actor: Actor = ActorDep, session: AsyncSession = SessionDep) -> list[ItemOut]:
    await authorize(actor, "curriculum.read")
    rows = (await session.execute(select(AssessmentItem, Skill.code).join(
        Skill, Skill.id == AssessmentItem.skill_id).where(AssessmentItem.tenant_id == actor.tenant_id)
        .order_by(AssessmentItem.code))).all()
    return [ItemOut(code=i.code, skill_code=code, prompt=i.prompt, choices=list(i.choices),
                    difficulty=i.difficulty, hint=i.hint) for i, code in rows]


__all__ = ["Page", "router"]
