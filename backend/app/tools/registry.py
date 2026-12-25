"""Allowlisted tool registry (PRD 13). The only way an agent may call a tool.

Each ToolSpec declares: input schema, output description, allowed roles (scopes), side-effect
class (read | mutation), idempotency, timeout and whether an approval is required. Unknown
tools are denied. Inputs are validated before execution; timeouts and failures are classified.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.core.security import Actor
from app.core.telemetry import POLICY_DENIALS, TOOL_FAILURES

SideEffect = Literal["read", "mutation"]


@dataclass
class ToolContext:
    session: AsyncSession
    actor: Actor
    correlation_id: str
    embedder: Any = None  # injected embedder; defaults to the configured one when None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[[ToolContext, BaseModel], Awaitable[dict[str, Any]]]
    roles: frozenset[str]
    side_effect: SideEffect
    idempotent: bool
    timeout_s: float = 5.0
    requires_approval: bool = False


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"duplicate tool {spec.name}")
        if spec.side_effect == "mutation" and not spec.requires_approval:
            raise ValueError("mutation tools must require approval")
        self._tools[spec.name] = spec

    def allowlist(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def get(self, name: str) -> ToolSpec:
        if name not in self._tools:
            raise DomainError(403, "tool_not_allowlisted", f"tool '{name}' is not in the allowlist")
        return self._tools[name]

    async def invoke(self, name: str, ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
        spec = self.get(name)
        if ctx.actor.role not in spec.roles:
            POLICY_DENIALS.labels(f"tool:{name}").inc()
            raise DomainError(403, "tool_forbidden", f"role '{ctx.actor.role}' may not call '{name}'")
        try:
            parsed = spec.input_model.model_validate(args)
        except ValidationError as exc:
            raise DomainError(422, "tool_input_invalid", str(exc.errors()[0]["msg"])) from exc
        try:
            return await asyncio.wait_for(spec.handler(ctx, parsed), timeout=spec.timeout_s)
        except TimeoutError as exc:
            TOOL_FAILURES.labels(name).inc()
            raise DomainError(500, "tool_timeout", f"tool '{name}' timed out after {spec.timeout_s}s") from exc
