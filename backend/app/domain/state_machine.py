"""Explicit, validated state machines for workflow runs and approvals (PRD 8, brief 5).

Every transition goes through `transition()`; illegal transitions raise InvalidTransition,
which the API maps to 409 Conflict. UNKNOWN_OUTCOME is never retried blindly: it can only
move to a reconciled terminal state.
"""

from __future__ import annotations

from typing import Final


class InvalidTransition(Exception):
    def __init__(self, machine: str, src: str, dst: str):
        super().__init__(f"{machine}: illegal transition {src} -> {dst}")
        self.machine, self.src, self.dst = machine, src, dst


WORKFLOW_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    "running": frozenset({"paused", "succeeded", "failed", "timed_out", "cancelled"}),
    "paused": frozenset({"running", "cancelled"}),
    "failed": frozenset({"running"}),  # resume from checkpoint
    "timed_out": frozenset({"running"}),  # resume from checkpoint
    "succeeded": frozenset(),
    "cancelled": frozenset(),
}

APPROVAL_TRANSITIONS: Final[dict[str, frozenset[str]]] = {
    "proposed": frozenset({"approved", "rejected", "expired"}),
    "approved": frozenset({"executing", "expired"}),
    "executing": frozenset({"succeeded", "failed", "unknown_outcome"}),
    "unknown_outcome": frozenset({"succeeded", "failed"}),  # reconciliation only
    "succeeded": frozenset(),
    "failed": frozenset(),
    "rejected": frozenset(),
    "expired": frozenset(),
}

APPROVAL_STATES: Final[tuple[str, ...]] = tuple(APPROVAL_TRANSITIONS)
WORKFLOW_STATES: Final[tuple[str, ...]] = tuple(WORKFLOW_TRANSITIONS)


def transition(machine: dict[str, frozenset[str]], name: str, src: str, dst: str) -> str:
    if dst not in machine.get(src, frozenset()):
        raise InvalidTransition(name, src, dst)
    return dst


def transition_workflow(src: str, dst: str) -> str:
    return transition(WORKFLOW_TRANSITIONS, "workflow_run", src, dst)


def transition_approval(src: str, dst: str) -> str:
    return transition(APPROVAL_TRANSITIONS, "approval", src, dst)
