"""The tool allowlist for this service. Adding a tool here is the only way to expose it."""

from __future__ import annotations

from app.tools.approval_tools import PROPOSE_OVERRIDE
from app.tools.content_tools import SEARCH_CONTENT
from app.tools.mastery_tools import GET_MASTERY
from app.tools.registry import ToolRegistry

REGISTRY = ToolRegistry()
for _spec in (GET_MASTERY, SEARCH_CONTENT, PROPOSE_OVERRIDE):
    REGISTRY.register(_spec)
