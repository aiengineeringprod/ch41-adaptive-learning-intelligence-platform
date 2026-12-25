"""Shared API dependencies: actor, authorization with denial audit, idempotency, pagination, LLM/embedder."""

from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.config import Settings, get_settings
from app.core.errors import DomainError
from app.core.policy import get_policy
from app.core.security import Actor, current_actor
from app.core.telemetry import POLICY_DENIALS
from app.db.models import IdempotencyKey
from app.db.session import _scoped, new_session
from app.embeddings.embedder import Embedder, get_embedder
from app.llm.client import FakeLLMClient, LLMClient


def get_actor(request: Request) -> Actor:
    return current_actor(request)


ActorDep = Depends(get_actor)


async def get_tenant_session(actor: Actor = Depends(get_actor)) -> AsyncIterator[AsyncSession]:
    """Authenticated session bound to the caller's tenant (RLS-enforced when FEATURE_RLS=true)."""
    async for session in _scoped(actor.tenant_id):
        yield session


SessionDep = Depends(get_tenant_session)


async def authorize(actor: Actor, action: str, learner_id: UUID | str | None = None) -> None:
    """Policy check in code. A denial is audited in its own transaction (the request will roll back)."""
    decision = get_policy().decide(actor, action, learner_id)
    if decision.allowed:
        return
    POLICY_DENIALS.labels(action).inc()
    async with new_session(actor.tenant_id) as s:
        await record_audit(s, actor, action, "policy", str(learner_id or ""), decision="deny",
                           outcome="denied", details={"reason": decision.reason})
        await s.commit()
    raise DomainError(403, "policy_denied", decision.reason)


def body_hash(body: Any) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


async def idempotency_lookup(session: AsyncSession, actor: Actor, scope: str, key: str | None, digest: str):
    """Returns the stored (status, body) for a replay, None for a new key; 409 if the key was reused differently."""
    if not key:
        return None
    row = (await session.execute(select(IdempotencyKey).where(
        IdempotencyKey.tenant_id == actor.tenant_id, IdempotencyKey.scope == scope, IdempotencyKey.key == key
    ))).scalar_one_or_none()
    if row is None:
        return None
    if row.request_hash != digest:
        raise DomainError(409, "idempotency_key_reused", "Idempotency-Key was used with a different request")
    return row.response_status, row.response_body


async def idempotency_store(session: AsyncSession, actor: Actor, scope: str, key: str | None, digest: str,
                            status_code: int, body: dict) -> None:
    if not key:
        return
    session.add(IdempotencyKey(tenant_id=actor.tenant_id, scope=scope, key=key, request_hash=digest,
                               response_status=status_code, response_body=body))
    await session.flush()


def idempotency_key_header(idempotency_key: str | None = Header(default=None, alias="Idempotency-Key",
                                                                 max_length=128)) -> str | None:
    return idempotency_key


IdemKey = Depends(idempotency_key_header)


class Page:
    def __init__(self, limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0)):
        self.limit = limit
        self.offset = offset


PageDep = Depends(Page)


def settings_dep() -> Settings:
    return get_settings()


SettingsDep = Depends(settings_dep)


@lru_cache
def _embedder() -> Embedder:
    return get_embedder(get_settings())


def embedder_dep() -> Embedder:
    return _embedder()


EmbedderDep = Depends(embedder_dep)


@lru_cache
def _llm() -> LLMClient:
    settings = get_settings()
    if settings.feature_azure_openai_chat:
        from app.llm.azure_chat import AzureOpenAIChatClient

        return AzureOpenAIChatClient(settings)
    return FakeLLMClient()


def llm_dep() -> LLMClient:
    """Deterministic fake by default; Azure chat behind FEATURE_AZURE_OPENAI_CHAT."""
    return _llm()


LLMDep = Depends(llm_dep)


def require_correlation(request: Request) -> str:
    return getattr(request.state, "correlation_id", "")


CorrelationDep = Depends(require_correlation)

__all__ = ["HTTPException", "status"]
