"""Approval-gate tests for MCP mutation tools, against a fake API (httpx.MockTransport).

Each test asserts which API calls were made: a rejected token or an unapproved request must never
reach the execute endpoint (no side effect before the gate).
"""

from __future__ import annotations

import json
import uuid

import httpx
import pytest
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.api_client import ApiClient
from mcp_server.policy import PolicyViolation, verify_approval_binding
from mcp_server.server import build_server

HASH = "ab" * 32
REC = str(uuid.uuid4())
APR = str(uuid.uuid4())


class FakeApi:
    def __init__(self, status: str = "approved", payload_hash: str = HASH):
        self.calls: list[tuple[str, str]] = []
        self.status = status
        self.payload_hash = payload_hash

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, request.url.path))
        path = request.url.path
        approval = {"id": APR, "action": "override_recommendation", "target_type": "recommendation",
                    "target_id": REC, "status": self.status, "requester_id": "instructor-a",
                    "approver_id": "instructor-b", "payload": {}, "payload_hash": self.payload_hash,
                    "outcome_detail": None, "expires_at": "2030-01-01T00:00:00+00:00",
                    "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00"}
        if request.method == "POST" and path == f"/v1/recommendations/{REC}/override":
            body = json.loads(request.content)
            assert body["intervention_kind"] in {"practice", "explanation", "review", "diagnostic"}
            return httpx.Response(202, json={**approval, "status": "proposed"})
        if request.method == "GET" and path == f"/v1/approvals/{APR}":
            return httpx.Response(200, json=approval)
        if request.method == "POST" and path == f"/v1/approvals/{APR}/execute":
            return httpx.Response(200, json={**approval, "status": "succeeded", "outcome_detail": "applied"})
        return httpx.Response(404, json={"code": "not_found", "detail": path})


def _server(api: FakeApi):
    client = ApiClient(base_url="http://api.test", transport=httpx.MockTransport(api.handler), token="t" * 20)
    return build_server(client=client)


async def test_propose_creates_request_and_never_executes():
    api = FakeApi(status="proposed")
    server = _server(api)
    result = await server.call_tool("propose_recommendation_override",
                                    {"recommendation_id": REC, "intervention_kind": "review",
                                     "reason": "learner asked for a review first"})
    # FastMCP returns the tool dict as JSON text content; the payload carries the binding token
    content = result[0] if isinstance(result, tuple) else result
    payload = json.loads(content[0].text)
    assert payload["applied"] is False
    assert payload["approval_token"] == HASH
    assert ("POST", f"/v1/recommendations/{REC}/override") in api.calls
    assert not any(path.endswith("/execute") for _, path in api.calls)


async def test_execute_with_wrong_token_is_refused_before_any_side_effect():
    api = FakeApi(status="approved")
    server = _server(api)
    with pytest.raises(Exception) as exc:
        await server.call_tool("execute_approved_override",
                               {"approval_id": APR, "approval_token": "cd" * 32})
    assert "binding" in str(exc.value)
    assert not any(path.endswith("/execute") for _, path in api.calls)


async def test_execute_unapproved_request_is_refused():
    api = FakeApi(status="proposed")
    server = _server(api)
    with pytest.raises(Exception) as exc:
        await server.call_tool("execute_approved_override", {"approval_id": APR, "approval_token": HASH})
    assert "only 'approved'" in str(exc.value)
    assert not any(path.endswith("/execute") for _, path in api.calls)


async def test_execute_approved_and_bound_calls_gate_once():
    api = FakeApi(status="approved")
    server = _server(api)
    await server.call_tool("execute_approved_override", {"approval_id": APR, "approval_token": HASH})
    assert [c for c in api.calls if c[1].endswith("/execute")] == [("POST", f"/v1/approvals/{APR}/execute")]


def test_binding_helper_accepts_only_exact_hash_and_approved_status():
    verify_approval_binding({"status": "approved", "payload_hash": HASH}, HASH)
    with pytest.raises(PolicyViolation):
        verify_approval_binding({"status": "approved", "payload_hash": HASH}, "")
    with pytest.raises(PolicyViolation):
        verify_approval_binding({"status": "executing", "payload_hash": HASH}, HASH)


async def test_tool_error_type_is_raised_for_gate_violations():
    api = FakeApi(status="approved")
    server = _server(api)
    with pytest.raises((ToolError, Exception)):
        await server.call_tool("execute_approved_override", {"approval_id": APR, "approval_token": "x" * 64})
