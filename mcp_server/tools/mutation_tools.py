"""Mutation MCP tools. Approval-gated: propose creates a request; execute needs a bound, approved token.

- propose_recommendation_override: creates an approval request. Applies nothing.
- execute_approved_override: verifies the approval is 'approved' and that the token equals its
  payload hash (binding to the exact action), then calls the API's single-use execute endpoint.
  A human approver (different from the requester) must have approved it through the API first.
"""


from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from mcp_server.api_client import ApiClient
from mcp_server.policy import verify_approval_binding
from mcp_server.tools.read_tools import _uuid


def register_mutation_tools(mcp: FastMCP, client: ApiClient) -> None:
    mutation = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)

    @mcp.tool(name="propose_recommendation_override",
              description="PROPOSE an override of a recommendation's intervention kind. Creates an approval request; "
                          "nothing is applied. Returns the approval id and its binding token.",
              annotations=mutation)
    async def propose_recommendation_override(
        recommendation_id: Annotated[str, Field(description="Recommendation UUID")],
        intervention_kind: Literal["practice", "explanation", "review", "diagnostic"],
        reason: Annotated[str, Field(min_length=10, max_length=500)],
    ) -> dict[str, Any]:
        rid = _uuid(recommendation_id, "recommendation_id")
        created = await client.request("POST", f"/v1/recommendations/{rid}/override",
                                       json_body={"intervention_kind": intervention_kind, "reason": reason})
        return {"approval_id": created["id"], "status": created["status"],
                "approval_token": created["payload_hash"], "applied": False,
                "next_step": "A different instructor or admin must approve, then call execute_approved_override."}

    @mcp.tool(name="execute_approved_override",
              description="Execute an APPROVED override exactly once. Requires the approval token returned by "
                          "propose_recommendation_override; the token must match the approval's binding.",
              annotations=mutation)
    async def execute_approved_override(
        approval_id: Annotated[str, Field(description="Approval UUID")],
        approval_token: Annotated[str, Field(min_length=64, max_length=64, description="Binding hash from propose")],
    ) -> dict[str, Any]:
        aid = _uuid(approval_id, "approval_id")
        approval = await client.request("GET", f"/v1/approvals/{aid}")
        verify_approval_binding(approval, approval_token)  # raises PolicyViolation before any side effect
        result = await client.request("POST", f"/v1/approvals/{aid}/execute")
        return {"approval_id": result["id"], "status": result["status"], "outcome": result.get("outcome_detail")}
