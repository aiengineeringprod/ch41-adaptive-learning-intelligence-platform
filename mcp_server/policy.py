"""MCP tool contracts and approval-token binding (PRD 13).

Every tool declares: input schema (its function signature), output summary, side-effect class,
allowed API roles (the API re-checks them), idempotency, timeout and whether an approval is required.
Mutation tools never apply changes directly; execution requires an approval token that is bound to the
exact action: the token must equal the approval's payload_hash and the approval must be 'approved'.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


class PolicyViolation(Exception):
    """Raised when a tool call would bypass a gate. The MCP layer returns it as a tool error."""


@dataclass(frozen=True)
class ToolContract:
    name: str
    side_effect: Literal["read", "mutation"]
    roles: tuple[str, ...]
    requires_approval: bool
    idempotent: bool
    timeout_s: float
    output: str


CONTRACTS: dict[str, ToolContract] = {
    "list_skills": ToolContract("list_skills", "read", ("instructor", "admin", "analyst", "learner"), False, True, 5.0,
                                "page of skills with prerequisites"),
    "get_learner_mastery": ToolContract("get_learner_mastery", "read", ("instructor", "admin", "analyst"), False, True,
                                        5.0, "mastery estimates with uncertainty per skill"),
    "search_course_content": ToolContract("search_course_content", "read", ("instructor", "admin", "analyst", "learner"),
                                          False, True, 5.0, "untrusted passages wrapped in delimiters"),
    "get_approval_status": ToolContract("get_approval_status", "read", ("instructor", "admin", "analyst"), False, True,
                                        5.0, "approval state, binding hash, expiry, outcome"),
    "propose_recommendation_override": ToolContract("propose_recommendation_override", "mutation", ("instructor",),
                                                    True, False, 8.0, "proposed approval and its token (not applied)"),
    "execute_approved_override": ToolContract("execute_approved_override", "mutation", ("instructor", "admin"),
                                              True, False, 12.0, "executed approval (single use)"),
}


def verify_approval_binding(approval: dict[str, Any], token: str) -> None:
    """The token is bound to the exact action: it must equal the approval's payload hash, and the
    approval must be approved (four-eyes is enforced by the API on approve)."""
    if not token or token != approval.get("payload_hash"):
        raise PolicyViolation("approval token does not match this approval's binding")
    if approval.get("status") != "approved":
        raise PolicyViolation(f"approval is '{approval.get('status')}'; only 'approved' can execute")
