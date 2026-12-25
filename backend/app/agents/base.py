"""Shared agent contract: every agent returns a versioned Pydantic envelope.

Agents are logical roles implemented as independently testable modules (one file per agent).
They never mutate approval state and never execute actions; side effects go through the
orchestrator's persistence step or the approval-gated tool registry.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.schemas import SCHEMA_VERSION


def utc_now() -> datetime:
    return datetime.now(UTC)


class AgentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent: str
    schema_version: str = SCHEMA_VERSION
    status: Literal["succeeded", "failed", "skipped"] = "succeeded"
    summary: str
    data: dict[str, Any] = Field(default_factory=dict)
    produced_at: datetime = Field(default_factory=utc_now)


UNTRUSTED_OPEN = "<untrusted_content>"
UNTRUSTED_CLOSE = "</untrusted_content>"


def delimit_untrusted(text: str) -> str:
    """Untrusted text (documents, learner text, tool output) is passed as data inside delimiters."""
    safe = text.replace(UNTRUSTED_CLOSE, "")
    return f"{UNTRUSTED_OPEN}{safe}{UNTRUSTED_CLOSE}"
