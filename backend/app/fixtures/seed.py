"""Deterministic demo seed (synthetic data only). Idempotent: safe to run on every container start.

Run: python -m app.fixtures.seed
Creates: curriculum (skills, prerequisites, learning objects, items), six pseudonymous learners with
consent records (one under-13 with guardian basis), scripted attempts, and one ingested study guide.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from importlib import resources

from sqlalchemy import func, select

from app.agents import knowledge_tracing_agent
from app.core.config import DEV_ISSUER
from app.core.security import Actor
from app.db.models import (
    AssessmentItem,
    Attempt,
    ConsentRecord,
    ContentDocument,
    Learner,
    Skill,
)
from app.db.session import new_session
from app.domain.schemas import CurriculumImport
from app.embeddings.embedder import HashingEmbedder
from app.ingestion.pipeline import LoadedDocument, ingest

TENANT = "institution-demo"
SEED_ACTOR = Actor(subject="seed-job", tenant_id=TENANT, role="admin", issuer=DEV_ISSUER)


def _fixture(name: str) -> str:
    return resources.files("app.fixtures").joinpath(name).read_text(encoding="utf-8")


async def seed_curriculum(session) -> int:
    from app.api.curriculum import import_curriculum  # reuse the exact API logic

    raw = json.loads(_fixture("curriculum.json"))
    data = CurriculumImport.model_validate(
        {"skills": raw["skills"], "learning_objects": raw["learning_objects"], "items": raw["items"]})
    result = await import_curriculum(data, SEED_ACTOR, session)
    return result.items_upserted


async def seed_learners(session) -> int:
    spec = json.loads(_fixture("curriculum.json"))["learners"]
    if (await session.execute(select(func.count()).select_from(Learner).where(Learner.tenant_id == TENANT))).scalar_one():
        return 0
    skills = {s.code: s for s in (await session.execute(select(Skill).where(Skill.tenant_id == TENANT))).scalars()}
    items = (await session.execute(select(AssessmentItem).where(AssessmentItem.tenant_id == TENANT)
                                   .order_by(AssessmentItem.code))).scalars().all()
    base = datetime(2026, 9, 1, 9, 0, tzinfo=UTC)
    order = ["arith.fractions", "algebra.linear", "stats.descriptive", "stats.probability"]
    for n, entry in enumerate(spec):
        learner = Learner(tenant_id=TENANT, pseudonym=entry["pseudonym"], class_id=entry["class_id"],
                          age_band=entry["age_band"], goal_skill_code=entry["goal_skill_code"])
        session.add(learner)
        await session.flush()
        session.add(ConsentRecord(tenant_id=TENANT, learner_id=learner.id, purpose="adaptive_practice",
                                  basis=entry["consent_basis"],
                                  granted_by="guardian-demo" if entry["consent_basis"] == "guardian" else learner.pseudonym,
                                  policy_version="privacy-policy-2026.1"))
        session.add(ConsentRecord(tenant_id=TENANT, learner_id=learner.id, purpose="progress_dashboard",
                                  basis=entry["consent_basis"], granted_by=learner.pseudonym,
                                  policy_version="privacy-policy-2026.1"))
        await session.flush()
        script = entry["script"]
        tick = 0
        for code in order:
            for item in [i for i in items if i.skill_id == skills[code].id]:
                correct = script[tick % len(script)]
                tick += 1
                selected = item.answer_key if correct else next(c for c in "ABCD" if c != item.answer_key)
                when = base + timedelta(days=n, minutes=tick)
                attempt = Attempt(tenant_id=TENANT, learner_id=learner.id, item_id=item.id,
                                  selected_answer=selected, correct=correct, event_time=when,
                                  actor_id=learner.pseudonym)
                session.add(attempt)
                await session.flush()
                await knowledge_tracing_agent.apply_attempt(
                    session, tenant_id=TENANT, learner_id=learner.id, skill_id=skills[code].id,
                    skill_code=code, attempt_id=attempt.id, correct=correct, event_time=when)
    return len(spec)


async def seed_documents(session) -> int:
    existing = (await session.execute(select(func.count()).select_from(ContentDocument).where(
        ContentDocument.tenant_id == TENANT))).scalar_one()
    if existing:
        return 0
    doc = LoadedDocument(title="Statistics study guide (synthetic)", source_uri="fixture://question-bank/stats-guide.md",
                         document_type="guide", text=_fixture("question_bank.md"), source_time=None)
    await ingest(session, tenant_id=TENANT, doc=doc, embedder=HashingEmbedder())
    return 1


async def main() -> dict:
    async with new_session(privileged=True) as session:
        curriculum_items = 0
        has_skills = (await session.execute(select(func.count()).select_from(Skill).where(
            Skill.tenant_id == TENANT))).scalar_one()
        if not has_skills:
            curriculum_items = await seed_curriculum(session)
        learners = await seed_learners(session)
        docs = await seed_documents(session)
        await session.commit()
    summary = {"curriculum_items_seeded": curriculum_items, "learners_seeded": learners, "documents_seeded": docs}
    print(json.dumps({"seed": "ok", **summary}))
    return summary


if __name__ == "__main__":
    asyncio.run(main())
