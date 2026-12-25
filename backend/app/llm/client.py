"""Provider-neutral LLM interface. The deterministic fake is the default and the only one used by tests.

No live model is ever mandatory. A provider adapter must implement `LLMClient.complete` and sit behind
this interface; it must never receive protected answer keys and its output is never executed.
"""

from __future__ import annotations

import hashlib
from typing import Protocol


class LLMClient(Protocol):
    name: str

    async def complete(self, system: str, user: str) -> str: ...


class FakeLLMClient:
    """Deterministic: same prompt -> same output. Produces short formative hints only."""

    name = "fake-deterministic-v1"

    async def complete(self, system: str, user: str) -> str:
        digest = hashlib.sha256(f"{system}\n{user}".encode()).hexdigest()
        templates = [
            "Re-read the prompt and eliminate choices that break the definition.",
            "Check the units and the direction of the relationship before choosing.",
            "Try a smaller worked example first, then return to the full question.",
        ]
        return templates[int(digest[:2], 16) % len(templates)]
