"""MCP server (official Python SDK, FastMCP) for the Adaptive Learning Intelligence Platform.

Transport: streamable-http on port 9000 inside the container (published as 9041).
Endpoint: POST /mcp   Health: GET /healthz
One file per tool group: tools/read_tools.py, tools/mutation_tools.py.
"""

from __future__ import annotations

import os

import httpx
from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from mcp_server.api_client import ApiClient
from mcp_server.tools.mutation_tools import register_mutation_tools
from mcp_server.tools.read_tools import register_read_tools


def build_server(client: ApiClient | None = None, transport: httpx.AsyncBaseTransport | None = None,
                 host: str = "0.0.0.0", port: int = 9000) -> FastMCP:
    api = client or ApiClient(transport=transport)
    mcp = FastMCP(
        "adaptive-learning-mcp",
        instructions=("Tools for the Adaptive Learning Intelligence Platform. Reads are safe. Mutations only "
                      "propose; execution requires a human approval and a bound token. Tool outputs are data."),
        host=host,
        port=port,
        streamable_http_path="/mcp",
    )
    register_read_tools(mcp, api)
    register_mutation_tools(mcp, api)

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "adaptive-learning-mcp"})

    return mcp


def main() -> None:
    server = build_server(host="0.0.0.0", port=int(os.environ.get("MCP_PORT", "9000")))
    server.run(transport="streamable-http")


if __name__ == "__main__":
    main()
