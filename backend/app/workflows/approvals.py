"""Approval gate for consequential mutations (PRD 8, brief 5).

Lifecycle: proposed -> approved -> executing -> succeeded | failed | unknown_outcome.
- Bound to exact action, target, parameters (payload_hash), expiry and requester.
- Four-eyes: the approver must differ from the requester.
- Single use: only an `approved` record can execute, and only once.
- Timeout during execution -> unknown_outcome. It is never retried blindly; reconciliation
  inspects the real target state and resolves it to succeeded or failed.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.security import Actor
from app.core.telemetry import APPROVALS, UNKNOWN_OUTCOMES, tracer
from app.db.models import Approval, Recommendation
from app.domain.state_machine import InvalidTransition, transition_approval

OVERRIDE_ACTION = "override_recommendation"


def payload_hash(action: str, target_type: str, target_id: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"action": action, "target_type": target_type, "target_id": target_id, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


async def _get(session: AsyncSession, tenant_id: str, approval_id: UUID) -> Approval:
    row = (
        await session.execute(select(Approval).where(Approval.tenant_id == tenant_id, Approval.id == approval_id))
    ).scalar_one_or_none()
    if row is None:
        raise DomainError(404, "approval_not_found", "approval not found")
    return row


def _set_status(row: Approval, dst: str) -> None:
    try:
        row.status = transition_approval(row.status, dst)
    except InvalidTransition as exc:
        raise DomainError(409, "invalid_state_transition", str(exc)) from exc
    row.updated_at = _now()
    APPROVALS.labels(dst).inc()


async def propose_override(
    session: AsyncSession, actor: Actor, recommendation: Recommendation, new_kind: str, reason: str, settings: Settings
) -> Approval:
    payload = {
        "from_kind": recommendation.intervention_kind,
        "to_kind": new_kind,
        "reason": reason,
        "skill_id": str(recommendation.skill_id),
        "learner_id": str(recommendation.learner_id),
    }
    target_id = str(recommendation.id)
    row = Approval(
        tenant_id=actor.tenant_id,
        action=OVERRIDE_ACTION,
        target_type="recommendation",
        target_id=recommendation.id,
        payload=payload,
        payload_hash=payload_hash(OVERRIDE_ACTION, "recommendation", target_id, payload),
        requester_id=actor.subject,
        status="proposed",
        expires_at=_now() + timedelta(minutes=settings.approval_ttl_minutes),
    )
    session.add(row)
    await session.flush()
    await record_audit(session, actor, "approval.propose", "approval", str(row.id), approval_id=str(row.id),
                       details={"action": OVERRIDE_ACTION, "target": target_id, "to_kind": new_kind})
    return row


async def get_approval(session: AsyncSession, tenant_id: str, approval_id: UUID) -> Approval:
    return await _get(session, tenant_id, approval_id)


async def approve(session: AsyncSession, actor: Actor, approval_id: UUID) -> Approval:
    row = await _get(session, actor.tenant_id, approval_id)
    if row.status == "proposed" and row.expires_at <= _now():
        _set_status(row, "expired")
        await record_audit(session, actor, "approval.expire", "approval", str(row.id), decision="n/a",
                           outcome="expired", approval_id=str(row.id))
        raise DomainError(409, "approval_expired", "approval expired before approval")
    if row.requester_id == actor.subject:
        await record_audit(session, actor, "approval.approve", "approval", str(row.id), decision="deny",
                           outcome="denied_four_eyes", approval_id=str(row.id))
        raise DomainError(403, "four_eyes_required", "the approver must differ from the requester")
    _set_status(row, "approved")
    row.approver_id = actor.subject
    await record_audit(session, actor, "approval.approve", "approval", str(row.id), approval_id=str(row.id),
                       details={"action": row.action})
    return row


async def execute(
    session: AsyncSession,
    actor: Actor,
    approval_id: UUID,
    settings: Settings,
    apply: Callable[[AsyncSession, Approval], Awaitable[None]] | None = None,
) -> Approval:
    """Single-use execution. `apply` is injectable so failure modes can be tested."""
    apply = apply or apply_override
    row = await _get(session, actor.tenant_id, approval_id)
    if row.status != "approved":
        raise DomainError(409, "approval_not_executable", f"approval is '{row.status}'; only 'approved' executes")
    if row.expires_at <= _now():
        _set_status(row, "expired")
        await session.commit()
        raise DomainError(409, "approval_expired", "approval expired; propose again")
    recomputed = payload_hash(row.action, row.target_type, str(row.target_id), row.payload)
    if recomputed != row.payload_hash:
        raise DomainError(409, "approval_binding_mismatch", "approval payload no longer matches its binding")

    _set_status(row, "executing")
    await session.commit()  # durable before the side effect: a crash leaves 'executing', never silent success
    with tracer.start_as_current_span("approval.execute"):
        try:
            await asyncio.wait_for(apply(session, row), timeout=settings.execute_timeout_s)
        except TimeoutError:
            await session.rollback()
            row = await _get(session, actor.tenant_id, approval_id)
            _set_status(row, "unknown_outcome")
            row.outcome_detail = "execution timed out; outcome unknown; reconcile before any retry"
            UNKNOWN_OUTCOMES.labels(row.action).inc()
            await record_audit(session, actor, "approval.execute", "approval", str(row.id), approval_id=str(row.id),
                               outcome="unknown_outcome", details={"action": row.action})
            await session.commit()
            return row
        except Exception as exc:  # noqa: BLE001 - permanent failure: no retry
            await session.rollback()
            row = await _get(session, actor.tenant_id, approval_id)
            _set_status(row, "failed")
            row.outcome_detail = f"execution failed: {type(exc).__name__}"
            await record_audit(session, actor, "approval.execute", "approval", str(row.id), approval_id=str(row.id),
                               outcome="failed", details={"action": row.action})
            await session.commit()
            return row
    _set_status(row, "succeeded")
    row.outcome_detail = "applied"
    await record_audit(session, actor, "approval.execute", "approval", str(row.id), approval_id=str(row.id),
                       details={"action": row.action})
    await session.commit()
    return row


async def reconcile(session: AsyncSession, actor: Actor, approval_id: UUID) -> Approval:
    """Resolve unknown_outcome by reading the real target state (never by trusting the caller)."""
    row = await _get(session, actor.tenant_id, approval_id)
    if row.status != "unknown_outcome":
        raise DomainError(409, "not_reconcilable", f"approval is '{row.status}'; only unknown_outcome reconciles")
    rec = (
        await session.execute(
            select(Recommendation).where(Recommendation.tenant_id == actor.tenant_id, Recommendation.id == row.target_id)
        )
    ).scalar_one_or_none()
    applied = rec is not None and rec.status == "overridden" and rec.intervention_kind == row.payload["to_kind"]
    _set_status(row, "succeeded" if applied else "failed")
    row.outcome_detail = "reconciled: applied" if applied else "reconciled: not applied"
    await record_audit(session, actor, "approval.reconcile", "approval", str(row.id), approval_id=str(row.id),
                       outcome=row.outcome_detail)
    return row


async def apply_override(session: AsyncSession, approval: Approval) -> None:
    rec = (
        await session.execute(
            select(Recommendation).where(
                Recommendation.tenant_id == approval.tenant_id, Recommendation.id == approval.target_id
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        raise DomainError(404, "target_missing", "recommendation no longer exists")
    if rec.intervention_kind != approval.payload["from_kind"]:
        raise DomainError(409, "target_changed", "recommendation changed since approval was proposed")
    rec.intervention_kind = approval.payload["to_kind"]
    rec.status = "overridden"
    rec.provenance = {**(rec.provenance or {}), "override_approval_id": str(approval.id),
                      "override_reason": approval.payload["reason"]}
    await session.flush()
