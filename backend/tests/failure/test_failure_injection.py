"""Failure-injection tests: timeouts, duplicate delivery, database outage, unknown outcome, pause/resume/cancel.

Each test injects the fault deterministically (monkeypatch) and asserts the documented behaviour:
retryable faults are reported, unknown outcomes are never retried blindly, and state is never silently lost.
"""

from __future__ import annotations

import asyncio

import pytest
from app.workflows import approvals as gate

from tests.conftest import headers

pytestmark = pytest.mark.failure


async def _proposed_override(client, env):
    await client.post("/v1/attempts", headers=env["lh"], json={
        "learner_id": env["learner_id"], "item_code": "frac.q1", "selected_answer": "A"})
    run = (await client.post("/v1/interventions/recommend", headers=env["lh"],
                             json={"learner_id": env["learner_id"]})).json()
    rec = run["recommendations"][0]["id"]
    prop = await client.post(f"/v1/recommendations/{rec}/override", headers=env["instr"],
                             json={"intervention_kind": "explanation", "reason": "fault injection scenario"})
    assert prop.status_code == 202
    instr2 = headers("instructor-fault", env["tenant"], "instructor")
    assert (await client.post(f"/v1/approvals/{prop.json()['id']}/approve", headers=instr2)).status_code == 200
    return prop.json()["id"], rec, instr2


async def test_execute_timeout_becomes_unknown_outcome_and_is_not_retried(client, tenant_env, monkeypatch):
    env = tenant_env
    approval_id, rec_id, instr2 = await _proposed_override(client, env)

    async def hangs(session, approval):
        await asyncio.sleep(5)

    monkeypatch.setattr(gate, "apply_override", hangs)
    from app.core import config as cfg
    monkeypatch.setenv("EXECUTE_TIMEOUT_S", "0.2")
    cfg.get_settings.cache_clear()
    try:
        r = await client.post(f"/v1/approvals/{approval_id}/execute", headers=instr2)
        assert r.status_code == 200 and r.json()["status"] == "unknown_outcome"
        retry = await client.post(f"/v1/approvals/{approval_id}/execute", headers=instr2)
        assert retry.status_code == 409  # never blindly retried
    finally:
        cfg.get_settings.cache_clear()


async def test_reconciliation_resolves_unknown_outcome_from_real_state(client, tenant_env, monkeypatch):
    env = tenant_env
    approval_id, rec_id, instr2 = await _proposed_override(client, env)

    async def hangs(session, approval):
        await asyncio.sleep(5)

    monkeypatch.setattr(gate, "apply_override", hangs)
    from app.core import config as cfg
    monkeypatch.setenv("EXECUTE_TIMEOUT_S", "0.2")
    cfg.get_settings.cache_clear()
    try:
        await client.post(f"/v1/approvals/{approval_id}/execute", headers=instr2)
    finally:
        cfg.get_settings.cache_clear()
    rec = await client.get(f"/v1/learners/{env['learner_id']}/recommendations", headers=env["lh"])
    assert next(r for r in rec.json() if r["id"] == rec_id)["status"] == "proposed"  # side effect never happened
    rec_state = await client.post(f"/v1/approvals/{approval_id}/reconcile", headers=instr2)
    assert rec_state.status_code == 200 and rec_state.json()["status"] == "failed"
    assert "not applied" in rec_state.json()["outcome_detail"]


async def test_permanent_failure_in_apply_is_failed_not_retried(client, tenant_env, monkeypatch):
    env = tenant_env
    approval_id, _, instr2 = await _proposed_override(client, env)

    async def boom(session, approval):
        raise RuntimeError("simulated constraint violation")

    monkeypatch.setattr(gate, "apply_override", boom)
    r = await client.post(f"/v1/approvals/{approval_id}/execute", headers=instr2)
    assert r.status_code == 200 and r.json()["status"] == "failed"


async def test_duplicate_delivery_with_same_key_replays_original_response(client, tenant_env):
    env = tenant_env
    h = {**env["lh"], "Idempotency-Key": "dup-delivery-001"}
    body = {"learner_id": env["learner_id"], "item_code": "alg.q1", "selected_answer": "B"}
    first = await client.post("/v1/attempts", headers=h, json=body)
    second = await client.post("/v1/attempts", headers=h, json=body)
    assert first.status_code == second.status_code == 201
    assert first.json()["attempt_id"] == second.json()["attempt_id"]
    assert second.headers.get("Idempotent-Replayed") == "true"
    mastery = (await client.get(f"/v1/learners/{env['learner_id']}/mastery", headers=env["lh"])).json()
    alg = next(m for m in mastery["items"] if m["skill_code"] == "algebra.linear")
    assert alg["evidence_count"] == 1  # the duplicate did not add evidence twice


async def test_database_outage_is_reported_as_503(client, monkeypatch):
    from app.api import system

    class Broken:
        async def __aenter__(self):
            raise OSError("connection refused (simulated outage)")

        async def __aexit__(self, *a):
            return False

    monkeypatch.setattr(system, "new_session", lambda: Broken())
    r = await client.get("/v1/health")
    assert r.status_code == 503
    assert r.json()["code"] == "database_unavailable"


async def test_workflow_timeout_marks_run_timed_out_and_resume_completes_it(client, tenant_env, monkeypatch):
    env = tenant_env
    from app.core import config as cfg
    from app.workflows import orchestrator as orch

    monkeypatch.setenv("WORKFLOW_TIMEOUT_S", "0.05")
    cfg.get_settings.cache_clear()
    original = orch.Runner._knowledge_tracing

    async def slow(self, state):
        await asyncio.sleep(0.5)
        return await original(self, state)

    monkeypatch.setattr(orch.Runner, "_knowledge_tracing", slow)
    try:
        run = await client.post("/v1/interventions/recommend", headers=env["lh"], json={"learner_id": env["learner_id"]})
    finally:
        cfg.get_settings.cache_clear()
    data = run.json()
    assert data["status"] == "timed_out"
    assert data["error"] == "workflow timeout"
    monkeypatch.setattr(orch.Runner, "_knowledge_tracing", original)
    monkeypatch.setenv("WORKFLOW_TIMEOUT_S", "20")
    cfg.get_settings.cache_clear()
    resumed = await client.post(f"/v1/workflow-runs/{data['id']}/resume", headers=env["instr"])
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["status"] == "succeeded"


async def test_pause_after_node_then_resume_from_checkpoint(client, tenant_env):
    env = tenant_env
    await client.post("/v1/attempts", headers=env["lh"], json={
        "learner_id": env["learner_id"], "item_code": "frac.q1", "selected_answer": "A"})
    run = (await client.post("/v1/interventions/recommend", headers=env["lh"], json={
        "learner_id": env["learner_id"], "pause_after_node": "content_mapping"})).json()
    assert run["status"] == "paused"
    assert run["next_node"] == "intervention_planner"
    assert [s["agent"] for s in run["steps"]][-1] == "content_mapping"
    resumed = (await client.post(f"/v1/workflow-runs/{run['id']}/resume", headers=env["instr"])).json()
    assert resumed["status"] == "succeeded"
    assert [s["agent"] for s in resumed["steps"]][-1] == "persist"


async def test_cancel_request_stops_run_at_next_checkpoint(client, tenant_env, monkeypatch):
    env = tenant_env
    from app.workflows import orchestrator as orch
    original = orch.Runner._content_mapping

    async def cancel_then_map(self, state):
        # a concurrent operator requests cancellation while this node runs
        from app.db.models import WorkflowRun
        from app.db.session import new_session
        async with new_session(env["tenant"]) as s:  # bound to the tenant (required when FEATURE_RLS=true)
            row = await s.get(WorkflowRun, self.run_id)
            row.control = "cancel"
            await s.commit()
        return await original(self, state)

    monkeypatch.setattr(orch.Runner, "_content_mapping", cancel_then_map)
    run = (await client.post("/v1/interventions/recommend", headers=env["lh"],
                             json={"learner_id": env["learner_id"]})).json()
    assert run["status"] == "cancelled"
    assert run["recommendations"] == []  # nothing persisted after cancellation
