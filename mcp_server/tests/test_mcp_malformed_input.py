"""Malformed-input tests: every bad argument is rejected before any HTTP call is made."""

from __future__ import annotations

import httpx
import pytest

from mcp_server.api_client import ApiClient
from mcp_server.server import build_server


def _server_with_counter():
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        return httpx.Response(200, json={"items": [], "total": 0, "limit": 5, "offset": 0})

    client = ApiClient(base_url="http://api.test", transport=httpx.MockTransport(handler), token="t" * 20)
    return build_server(client=client), calls


@pytest.mark.parametrize("name,args", [
    ("get_learner_mastery", {"learner_id": "not-a-uuid"}),
    ("get_approval_status", {"approval_id": "../../etc"}),
    ("search_course_content", {"query": "ab"}),            # below min_length
    ("search_course_content", {"query": "valid query", "k": 999}),  # above max
    ("list_skills", {"limit": 0}),
    ("propose_recommendation_override", {"recommendation_id": "x", "intervention_kind": "practice",
                                         "reason": "long enough reason"}),
    ("propose_recommendation_override", {"recommendation_id": "00000000-0000-4000-8000-000000000001",
                                         "intervention_kind": "delete_everything", "reason": "long enough reason"}),
    ("propose_recommendation_override", {"recommendation_id": "00000000-0000-4000-8000-000000000001",
                                         "intervention_kind": "review", "reason": "short"}),
    ("execute_approved_override", {"approval_id": "00000000-0000-4000-8000-000000000001", "approval_token": "short"}),
    ("execute_approved_override", {"approval_id": "00000000-0000-4000-8000-000000000001"}),  # missing token
])
async def test_malformed_arguments_are_rejected_without_http_calls(name, args):
    server, calls = _server_with_counter()
    with pytest.raises(Exception):
        await server.call_tool(name, args)
    assert calls == []


async def test_unknown_tool_is_rejected():
    server, calls = _server_with_counter()
    with pytest.raises(Exception):
        await server.call_tool("drop_tables", {})
    assert calls == []


async def test_extra_unknown_argument_does_not_grant_power():
    server, calls = _server_with_counter()
    try:
        await server.call_tool("list_skills", {"limit": 5, "role": "admin"})
    except Exception:
        pass
    # any call that did happen is a read with the server-held token; no role override is possible
    assert all(c.startswith("GET ") for c in calls)
