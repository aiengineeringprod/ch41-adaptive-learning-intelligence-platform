"""Thin HTTP client from the MCP server to the Learning API. The API re-authorizes every call.

Authentication: MCP_BEARER_TOKEN if provided (production-style service token). Otherwise, in demo mode,
a dev token is requested once for the configured demo service identity. The MCP process holds no
database credentials.
"""

from __future__ import annotations

import os
from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(f"{status} {code}: {detail}")
        self.status, self.code, self.detail = status, code, detail


class ApiClient:
    def __init__(self, base_url: str | None = None, transport: httpx.AsyncBaseTransport | None = None,
                 token: str | None = None):
        self.base_url = (base_url or os.environ.get("API_BASE_URL", "http://localhost:8041")).rstrip("/")
        self._transport = transport
        self._token = token or os.environ.get("MCP_BEARER_TOKEN")

    async def _ensure_token(self, client: httpx.AsyncClient) -> str:
        if self._token:
            return self._token
        resp = await client.post(f"{self.base_url}/v1/auth/dev-token", json={
            "subject": os.environ.get("MCP_DEMO_SUBJECT", "mcp-service-instructor"),
            "tenant_id": os.environ.get("MCP_DEMO_TENANT", "institution-demo"),
            "role": os.environ.get("MCP_DEMO_ROLE", "instructor"),
        })
        if resp.status_code != 200:
            raise ApiError(resp.status_code, "token_unavailable", resp.text[:200])
        self._token = resp.json()["access_token"]
        return self._token

    async def request(self, method: str, path: str, *, params: dict | None = None,
                      json_body: dict | None = None) -> Any:
        async with httpx.AsyncClient(timeout=10.0, transport=self._transport) as client:
            token = await self._ensure_token(client)
            resp = await client.request(method, f"{self.base_url}{path}", params=params, json=json_body,
                                        headers={"Authorization": f"Bearer {token}",
                                                 "X-Correlation-ID": "mcp-" + os.urandom(4).hex()})
        if resp.status_code >= 400:
            try:
                body = resp.json()
                raise ApiError(resp.status_code, body.get("code", "error"), body.get("detail", ""))
            except ValueError as exc:
                raise ApiError(resp.status_code, "error", resp.text[:200]) from exc
        return resp.json()
