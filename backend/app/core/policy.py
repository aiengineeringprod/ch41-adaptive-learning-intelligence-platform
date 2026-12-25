"""Isolated PolicyEngine interface.

The built-in implementation is a role-to-action matrix with learner self-ownership checks.
An OPA adapter could implement the same `decide` signature; it is not required.
Authorization is enforced here (in code), never by prompt text.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.core.security import Actor

# action -> roles allowed (learner self-access is an extra check below)
ACTION_ROLES: dict[str, frozenset[str]] = {
    "learner.create": frozenset({"instructor", "admin"}),
    "learner.read": frozenset({"learner", "instructor", "admin", "analyst"}),
    "consent.grant": frozenset({"learner", "admin"}),
    "consent.withdraw": frozenset({"learner", "admin"}),
    "learner.export": frozenset({"learner", "admin"}),
    "learner.delete": frozenset({"admin"}),
    "curriculum.import": frozenset({"instructor", "admin"}),
    "curriculum.read": frozenset({"learner", "instructor", "admin", "analyst"}),
    "attempt.submit": frozenset({"learner"}),
    "mastery.read": frozenset({"learner", "instructor", "admin", "analyst"}),
    "workflow.run": frozenset({"learner", "instructor", "admin"}),
    "workflow.read": frozenset({"learner", "instructor", "admin", "analyst"}),
    "workflow.control": frozenset({"instructor", "admin"}),
    "recommendation.feedback": frozenset({"learner", "instructor"}),
    "recommendation.override": frozenset({"instructor"}),
    "approval.approve": frozenset({"instructor", "admin"}),
    "approval.execute": frozenset({"instructor", "admin"}),
    "approval.read": frozenset({"instructor", "admin", "analyst"}),
    "insights.read": frozenset({"instructor", "admin", "analyst"}),
    "experiment.manage": frozenset({"admin", "analyst"}),
    "audit.read": frozenset({"admin", "analyst"}),
    "ingestion.write": frozenset({"instructor", "admin"}),
    "content.read": frozenset({"learner", "instructor", "admin", "analyst"}),
}
LEARNER_SELF_ACTIONS = frozenset(
    {"consent.grant", "consent.withdraw", "learner.export", "learner.read", "attempt.submit",
     "mastery.read", "workflow.run", "workflow.read", "recommendation.feedback"}
)


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


class PolicyEngine(Protocol):
    def decide(self, actor: Actor, action: str, learner_id: UUID | str | None = None) -> Decision: ...


class BuiltinPolicyEngine:
    version = "builtin-rbac-1"

    def decide(self, actor: Actor, action: str, learner_id: UUID | str | None = None) -> Decision:
        roles = ACTION_ROLES.get(action)
        if roles is None:
            return Decision(False, "unknown action (default deny)")
        if actor.role not in roles:
            return Decision(False, f"role '{actor.role}' not permitted for {action}")
        if actor.role == "learner" and action in LEARNER_SELF_ACTIONS and (
            learner_id is None or str(learner_id) != actor.subject
        ):
            return Decision(False, "learner may only act on own record")
        return Decision(True, "allowed by builtin-rbac-1")


_engine: PolicyEngine = BuiltinPolicyEngine()


def get_policy() -> PolicyEngine:
    return _engine
