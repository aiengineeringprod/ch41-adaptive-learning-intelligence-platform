"""Append-only audit events: actor, action, resource, policy decision, approval, outcome. Redacted."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Actor
from app.core.telemetry import correlation_id_var, redact
from app.db.models import AuditEvent


async def record_audit(
    session: AsyncSession,
    actor: Actor,
    action: str,
    resource_type: str,
    resource_id: str = "",
    *,
    decision: str = "allow",
    outcome: str = "succeeded",
    approval_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditEvent(
            tenant_id=actor.tenant_id,
            actor_id=actor.subject,
            actor_role=actor.role,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id),
            decision=decision,
            approval_id=str(approval_id) if approval_id else None,
            outcome=outcome,
            correlation_id=correlation_id_var.get("") or "none",
            details=redact(details or {}),
        )
    )
    await session.flush()
