"""LangGraph orchestrator for the primary workflow (PRD 7).

Graph: route -> learner_context -> knowledge_tracing -> content_mapping -> intervention_planner
       -> assessment_coach -> fairness_evaluator -> persist -> END

Why LangGraph: explicit typed state, conditional edges (pause/cancel/checkpoint resume) and
node-level tracing. The orchestrator owns workflow state; agents return typed outputs and never
write run state themselves. After every node a checkpoint (state, steps, next_node) is committed
in its own transaction, so a crash, timeout or failure resumes from the last completed node.

Failure classes: permanent (consent, validation -> failed), retryable (timeout -> timed_out, resume
allowed), and unknown-outcome is reserved for external side effects (see workflows/approvals.py).
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime
from typing import Any, TypedDict
from uuid import UUID

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import (
    assessment_coach_agent,
    content_mapping_agent,
    fairness_evaluator_agent,
    intervention_planner_agent,
    knowledge_tracing_agent,
    learner_context_agent,
)
from app.agents.content_mapping_agent import ItemRef, SkillNode
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.security import Actor
from app.core.telemetry import (
    AGENT_TRANSITIONS,
    WORKFLOW_DURATION,
    WORKFLOW_RUNS,
    current_trace_id,
    tracer,
)
from app.db.models import (
    AssessmentItem,
    Recommendation,
    Skill,
    SkillPrerequisite,
    WorkflowRun,
)
from app.db.session import new_session
from app.domain import bkt
from app.domain.schemas import SCHEMA_VERSION
from app.domain.state_machine import InvalidTransition, transition_workflow
from app.embeddings.embedder import Embedder
from app.llm.client import LLMClient
from app.tools.catalog import REGISTRY
from app.tools.registry import ToolContext

logger = logging.getLogger(__name__)

NODES: list[str] = [
    "learner_context",
    "knowledge_tracing",
    "content_mapping",
    "intervention_planner",
    "assessment_coach",
    "fairness_evaluator",
    "persist",
]


class WfState(TypedDict, total=False):
    next_node: str
    learner_id: str
    goal_skill_code: str | None
    pause_after_node: str | None
    context: dict[str, Any]
    mastery: dict[str, Any]
    mapping: dict[str, Any]
    scope: list[str]
    recommendations: list[dict[str, Any]]
    fairness: dict[str, Any]
    halt: str | None
    error: str | None


def _now() -> datetime:
    return datetime.now(UTC)


def _next_of(node: str) -> str:
    i = NODES.index(node)
    return NODES[i + 1] if i + 1 < len(NODES) else "persist"


class Runner:
    """Holds per-run dependencies. One instance per workflow execution."""

    def __init__(self, *, session: AsyncSession, actor: Actor, run_id: UUID, correlation_id: str,
                 settings: Settings, embedder: Embedder, llm: LLMClient):
        self.session = session
        self.actor = actor
        self.run_id = run_id
        self.correlation_id = correlation_id
        self.settings = settings
        self.embedder = embedder
        self.llm = llm

    # ---- checkpointing ------------------------------------------------------
    async def checkpoint(self, state: WfState, steps: list[dict], next_node: str | None) -> str | None:
        """Commit a checkpoint in its own transaction; returns a control request (pause|cancel) if any."""
        async with new_session(self.actor.tenant_id) as s:
            row = await s.get(WorkflowRun, self.run_id)
            row.state = _jsonable(state)
            row.steps = steps
            row.next_node = next_node
            row.updated_at = _now()
            control = row.control
            if control in ("pause", "cancel"):
                row.control = None
            await s.commit()
            return control

    # ---- node bodies --------------------------------------------------------
    async def _learner_context(self, state: WfState) -> tuple[dict, str]:
        out = await learner_context_agent.run(self.session, self.actor.tenant_id, UUID(state["learner_id"]))
        goal = state.get("goal_skill_code") or out.data.get("goal_skill_code")
        ctx = {**out.data, "goal_skill_code": goal}
        return {"context": ctx}, out.summary

    async def _knowledge_tracing(self, state: WfState) -> tuple[dict, str]:
        learner = UUID(state["learner_id"])
        tenant = self.actor.tenant_id
        mastery = await knowledge_tracing_agent.load_mastery(self.session, tenant, learner)
        skill_ids = {row.code: row.id for row in (await self.session.execute(
            select(Skill).where(Skill.tenant_id == tenant))).scalars()}
        for code, sid in skill_ids.items():
            recent = await knowledge_tracing_agent.recent_evidence(self.session, tenant, learner, sid)
            entry = mastery.setdefault(code, {
                "p_mastery": bkt.DEFAULT_PARAMS.p_init, "uncertainty": 1.0, "evidence_count": 0,
                "model_version": bkt.MODEL_VERSION})
            entry["attempt_ids"] = [a for a, _ in recent]
            entry["recent_wrong_streak"] = knowledge_tracing_agent.wrong_streak(recent)
        out = knowledge_tracing_agent.summarize(mastery)
        return {"mastery": mastery}, out.summary

    async def _content_mapping(self, state: WfState) -> tuple[dict, str]:
        tenant = self.actor.tenant_id
        skills_rows = (await self.session.execute(select(Skill).where(Skill.tenant_id == tenant))).scalars().all()
        by_id = {s.id: s for s in skills_rows}
        prereqs: dict[str, list[str]] = {s.code: [] for s in skills_rows}
        for edge in (await self.session.execute(
                select(SkillPrerequisite).where(SkillPrerequisite.tenant_id == tenant))).scalars():
            prereqs[by_id[edge.skill_id].code].append(by_id[edge.prerequisite_id].code)
        skills = {s.code: SkillNode(code=s.code, name=s.name, prerequisites=prereqs[s.code]) for s in skills_rows}
        items_rows = (await self.session.execute(
            select(AssessmentItem).where(AssessmentItem.tenant_id == tenant))).scalars().all()
        items = [ItemRef(code=i.code, skill_code=by_id[i.skill_id].code, difficulty=i.difficulty, hint=i.hint)
                 for i in items_rows]
        out = content_mapping_agent.map_content(skills, items, state.get("goal_skill_code"))
        return {"mapping": out.data["mapping"], "scope": out.data["scope"]}, out.summary

    async def _intervention_planner(self, state: WfState) -> tuple[dict, str]:
        tenant = self.actor.tenant_id
        skills_rows = (await self.session.execute(select(Skill).where(Skill.tenant_id == tenant))).scalars().all()
        by_id = {s.id: s for s in skills_rows}
        prereqs: dict[str, list[str]] = {s.code: [] for s in skills_rows}
        for edge in (await self.session.execute(
                select(SkillPrerequisite).where(SkillPrerequisite.tenant_id == tenant))).scalars():
            prereqs[by_id[edge.skill_id].code].append(by_id[edge.prerequisite_id].code)
        skills = {s.code: SkillNode(code=s.code, name=s.name, prerequisites=prereqs[s.code]) for s in skills_rows}
        out = intervention_planner_agent.plan_interventions(
            skills, state.get("mastery", {}), state.get("mapping", {}), state.get("scope", []))
        return {"recommendations": out.data["recommendations"]}, out.summary

    async def _assessment_coach(self, state: WfState) -> tuple[dict, str]:
        recs = [dict(r) for r in state.get("recommendations", [])]
        hints: list[str] = []
        ctx = ToolContext(session=self.session, actor=self.actor, correlation_id=self.correlation_id,
                          embedder=self.embedder)
        for rec in recs:
            if not rec.get("target_item_code"):
                continue
            item = (await self.session.execute(select(AssessmentItem).where(
                AssessmentItem.tenant_id == self.actor.tenant_id,
                AssessmentItem.code == rec["target_item_code"]))).scalar_one()
            retrieved = await REGISTRY.invoke("search_content", ctx, {"query": rec["skill_code"].replace(".", " ").replace("_", " ")})
            snippet = retrieved["items"][0]["text"] if retrieved["items"] else ""
            out = await assessment_coach_agent.coach(
                self.llm, skill_name=rec["skill_code"], hint=item.hint or "Re-read the definition.",
                correct=False, answer_key=item.answer_key, choices=list(item.choices), context=snippet)
            # the coach receives no prompt text and no answer key; the key is used only for the leak check
            rec["coach_hint"] = out.data["feedback"]
            rec["coach_leak_blocked"] = out.data["leak_blocked"]
            hints.append(rec["target_item_code"])
            break  # one hint per run keeps the demo bounded; more can be added per policy
        return {"recommendations": recs}, f"coach produced hints for {len(hints)} item(s)"

    async def _fairness_evaluator(self, state: WfState) -> tuple[dict, str]:
        recs = [dict(r) for r in state.get("recommendations", [])]
        out = fairness_evaluator_agent.evaluate(recs)
        if out.data["verdict"] == "needs_human_review":
            for r in recs:
                if r.get("human_review_required") or r.get("rule") == "review_prerequisite":
                    r["human_review_required"] = True
        return {"fairness": out.data, "recommendations": recs}, out.summary

    async def _persist(self, state: WfState) -> tuple[dict, str]:
        tenant = self.actor.tenant_id
        skill_by_code = {s.code: s for s in (await self.session.execute(
            select(Skill).where(Skill.tenant_id == tenant))).scalars()}
        item_by_code = {i.code: i for i in (await self.session.execute(
            select(AssessmentItem).where(AssessmentItem.tenant_id == tenant))).scalars()}
        created = 0
        for rec in state.get("recommendations", []):
            target = item_by_code.get(rec.get("target_item_code") or "")
            row = Recommendation(
                tenant_id=tenant,
                learner_id=UUID(state["learner_id"]),
                workflow_run_id=self.run_id,
                skill_id=skill_by_code[rec["skill_code"]].id,
                intervention_kind=rec["intervention_kind"],
                target_item_code=target.code if target else None,
                rationale=rec["rationale"],
                confidence=rec["confidence"],
                uncertainty=rec["uncertainty"],
                evidence_refs=rec["evidence_refs"],
                provenance={
                    "agents": NODES[:-1],
                    "schema_version": SCHEMA_VERSION,
                    "policy_version": "policy-2026.1",
                    "model_version": rec["evidence_refs"].get("model_version"),
                    "llm": self.llm.name,
                    "fairness_verdict": state.get("fairness", {}).get("verdict"),
                    "rule": rec.get("rule"),
                    "coach_hint": rec.get("coach_hint"),
                    "auto_apply": False,
                },
                human_review_required=bool(rec.get("human_review_required")),
                status="proposed",
            )
            self.session.add(row)
            created += 1
        await self.session.flush()
        return {}, f"persisted {created} proposed recommendation(s); none auto-applied"

    async def run_node(self, name: str, state: WfState) -> dict[str, Any]:
        """Executes one node with tracing, step record and checkpoint. Returns a state update."""
        started = _now()
        t0 = time.perf_counter()
        handler = getattr(self, "_" + name)
        status, summary, update = "succeeded", "", {}
        with tracer.start_as_current_span(f"agent.{name}") as span:
            span.set_attribute("workflow.id", str(self.run_id))
            try:
                update, summary = await handler(state)
            except DomainError as exc:
                status, summary = "failed", f"{exc.code}: {exc.detail}"
                update = {"error": exc.code, "halt": "failed"}
            except TimeoutError:
                status, summary = "failed", "timeout"
                update = {"error": "timeout", "halt": "timed_out"}
            if status == "failed":
                await self.session.rollback()
        AGENT_TRANSITIONS.labels(name, status).inc()
        step = {"agent": name, "status": status, "output_schema_version": SCHEMA_VERSION, "summary": summary,
                "started_at": started.isoformat(), "finished_at": _now().isoformat(),
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2)}
        merged = {**state, **update}
        steps = (await self._load_steps()) + [step]
        if status == "failed":
            await self.checkpoint({**merged}, steps, None)
            return update
        pause_after = state.get("pause_after_node")
        control = await self.checkpoint({**merged}, steps, _next_of(name))
        if control == "cancel":
            return {**update, "halt": "cancelled"}
        if control == "pause" or pause_after == name:
            return {**update, "halt": "paused"}
        return update

    async def _load_steps(self) -> list[dict]:
        async with new_session(self.actor.tenant_id) as s:
            row = await s.get(WorkflowRun, self.run_id)
            return list(row.steps or [])


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (UUID, datetime)):
        return str(value)
    return value


def build_graph(runner: Runner):
    graph = StateGraph(WfState)

    def make(name: str):
        async def _node(state: WfState) -> dict[str, Any]:
            return await runner.run_node(name, state)

        return _node

    for name in NODES:
        graph.add_node(name, make(name))
    graph.set_conditional_entry_point(lambda s: s.get("next_node") or NODES[0], {n: n for n in NODES})

    def after(name: str):
        def _route(state: WfState) -> str:
            if state.get("halt"):
                return END
            return _next_of(name) if name != "persist" else END

        return _route

    for name in NODES:
        targets = {n: n for n in NODES} | {END: END}
        graph.add_conditional_edges(name, after(name), targets)
    return graph.compile()


async def _create_run(session: AsyncSession, actor: Actor, learner_id: UUID, correlation_id: str,
                      goal: str | None, pause_after: str | None) -> UUID:
    async with new_session(actor.tenant_id) as s:
        run = WorkflowRun(tenant_id=actor.tenant_id, learner_id=learner_id, status="running",
                          next_node=NODES[0], state={"goal_skill_code": goal, "pause_after_node": pause_after,
                                                     "learner_id": str(learner_id)},
                          steps=[], correlation_id=correlation_id)
        s.add(run)
        await s.commit()
        return run.id


async def execute_run(
    *,
    session: AsyncSession,
    actor: Actor,
    run_id: UUID,
    initial: WfState,
    correlation_id: str,
    settings: Settings,
    embedder: Embedder,
    llm: LLMClient,
) -> str:
    """Runs (or resumes) the graph from state['next_node'] under the workflow timeout.

    Returns the terminal status: succeeded | paused | cancelled | failed | timed_out.
    """
    runner = Runner(session=session, actor=actor, run_id=run_id, correlation_id=correlation_id,
                    settings=settings, embedder=embedder, llm=llm)
    graph = build_graph(runner)
    t0 = time.perf_counter()
    status = "succeeded"
    try:
        with tracer.start_as_current_span("workflow.run") as span:
            span.set_attribute("workflow.id", str(run_id))
            span.set_attribute("trace.current", current_trace_id())
            final = await asyncio.wait_for(graph.ainvoke(initial), timeout=settings.workflow_timeout_s)
        halt = final.get("halt")
        if halt == "failed":
            status = "failed"
        elif halt == "timed_out":
            status = "timed_out"
        elif halt in ("paused", "cancelled"):
            status = halt
        if status == "succeeded":
            await session.commit()
        else:
            await session.rollback()
        error = final.get("error")
    except TimeoutError:
        await session.rollback()
        status, error = "timed_out", "workflow timeout"
    except Exception as exc:  # unexpected: classify as failed, never swallow silently
        logger.exception("workflow run failed", extra={"workflow_id": str(run_id), "outcome": "failed"})
        await session.rollback()
        status, error = "failed", f"internal: {type(exc).__name__}"
    WORKFLOW_DURATION.observe(time.perf_counter() - t0)
    WORKFLOW_RUNS.labels(status).inc()
    async with new_session(actor.tenant_id) as s:
        row = await s.get(WorkflowRun, run_id)
        row.status = transition_workflow(row.status, status)
        row.error = error if status in ("failed", "timed_out") else None
        if status == "succeeded":
            row.next_node = None
        row.updated_at = _now()
        await s.commit()
    return status


async def start_run(*, session: AsyncSession, actor: Actor, learner_id: UUID, goal: str | None,
                    pause_after: str | None, correlation_id: str, settings: Settings,
                    embedder: Embedder, llm: LLMClient) -> tuple[UUID, str]:
    run_id = await _create_run(session, actor, learner_id, correlation_id, goal, pause_after)
    initial: WfState = {"learner_id": str(learner_id), "goal_skill_code": goal,
                        "pause_after_node": pause_after, "next_node": NODES[0], "halt": None}
    status = await execute_run(session=session, actor=actor, run_id=run_id, initial=initial,
                               correlation_id=correlation_id, settings=settings, embedder=embedder, llm=llm)
    return run_id, status


async def resume_run(*, session: AsyncSession, actor: Actor, run_id: UUID, correlation_id: str,
                     settings: Settings, embedder: Embedder, llm: LLMClient) -> str:
    async with new_session(actor.tenant_id) as s:
        row = await s.get(WorkflowRun, run_id)
        if row is None or row.tenant_id != actor.tenant_id:
            raise DomainError(404, "workflow_run_not_found", "workflow run not found")
        try:
            row.status = transition_workflow(row.status, "running")  # only paused / failed / timed_out resume
        except InvalidTransition as exc:
            raise DomainError(409, "invalid_state_transition", str(exc)) from exc
        row.control = None
        row.error = None
        cp = dict(row.state or {})
        next_node = row.next_node or NODES[0]
        await s.commit()
    initial: WfState = {**cp, "next_node": next_node, "halt": None, "pause_after_node": None}
    return await execute_run(session=session, actor=actor, run_id=run_id, initial=initial,
                             correlation_id=correlation_id, settings=settings, embedder=embedder, llm=llm)
