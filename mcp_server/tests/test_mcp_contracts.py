"""MCP tool contract tests: names, schemas, annotations, side-effect classes, approval requirements."""

from __future__ import annotations

import pytest

from mcp_server.api_client import ApiClient
from mcp_server.policy import CONTRACTS
from mcp_server.server import build_server


@pytest.fixture()
def server():
    return build_server(client=ApiClient(base_url="http://api.test", token="t" * 20))


async def _tools(server):
    return {t.name: t for t in await server.list_tools()}


async def test_exposed_tools_match_contract_table(server):
    tools = await _tools(server)
    assert set(tools) == set(CONTRACTS)


async def test_every_tool_has_an_input_schema_and_description(server):
    for name, tool in (await _tools(server)).items():
        assert tool.description, name
        assert tool.inputSchema["type"] == "object", name


async def test_read_tools_are_annotated_read_only(server):
    tools = await _tools(server)
    for name, contract in CONTRACTS.items():
        ann = tools[name].annotations
        if contract.side_effect == "read":
            assert ann is not None and ann.readOnlyHint is True, name
        else:
            assert ann is not None and ann.readOnlyHint is False, name


async def test_mutation_tools_require_approval_and_are_not_idempotent(server):
    mutations = [c for c in CONTRACTS.values() if c.side_effect == "mutation"]
    assert mutations, "expected at least one mutation tool"
    for c in mutations:
        assert c.requires_approval is True, c.name
        assert c.idempotent is False, c.name
        assert c.roles and "learner" not in c.roles, c.name


async def test_read_tools_do_not_require_approval(server):
    for c in CONTRACTS.values():
        if c.side_effect == "read":
            assert c.requires_approval is False, c.name


async def test_input_schema_declares_required_fields(server):
    tools = await _tools(server)
    assert set(tools["get_learner_mastery"].inputSchema["required"]) == {"learner_id"}
    assert set(tools["propose_recommendation_override"].inputSchema["required"]) == {
        "recommendation_id", "intervention_kind", "reason"}
    assert set(tools["execute_approved_override"].inputSchema["required"]) == {"approval_id", "approval_token"}


async def test_intervention_kind_is_an_enum_in_the_schema(server):
    schema = (await _tools(server))["propose_recommendation_override"].inputSchema
    prop = schema["properties"]["intervention_kind"]
    assert set(prop["enum"]) == {"practice", "explanation", "review", "diagnostic"}


async def test_custom_health_route_is_registered(server):
    paths = [getattr(r, "path", "") for r in server._custom_starlette_routes]
    assert "/healthz" in paths
