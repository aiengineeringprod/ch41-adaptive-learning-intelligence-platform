"""Async engine and request-scoped sessions. NullPool keeps connections loop-agnostic (tests, demo).

Tenant binding (FEATURE_RLS=true): a session opened with a tenant runs each transaction as the
non-owner role `adaptive_app` with `app.tenant_id` set (SET LOCAL), so PostgreSQL row-level security
policies apply. A session opened without a tenant sees no tenant rows. Privileged sessions (seed,
migrations-adjacent tooling) bypass the binding and must be opened explicitly with privileged=True.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy import event, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, SessionTransaction
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

APP_ROLE = "adaptive_app"


@lru_cache
def get_engine(url: str | None = None) -> AsyncEngine:
    return create_async_engine(url or get_settings().database_url, poolclass=NullPool, future=True)


@lru_cache
def _sessionmaker(url: str | None = None) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(url), expire_on_commit=False, class_=AsyncSession)


@event.listens_for(Session, "after_begin")
def _bind_tenant_for_rls(session: Session, transaction: SessionTransaction, connection: Connection) -> None:
    if not session.info.get("rls"):
        return
    connection.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
    connection.execute(
        text("SELECT set_config('app.tenant_id', :tenant, true)"),
        {"tenant": session.info.get("tenant_id") or ""},
    )


def new_session(tenant_id: str | None = None, *, privileged: bool = False) -> AsyncSession:
    rls = get_settings().feature_rls and not privileged
    return _sessionmaker()(info={"rls": rls, "tenant_id": tenant_id})


async def _scoped(tenant_id: str | None, privileged: bool = False) -> AsyncIterator[AsyncSession]:
    async with new_session(tenant_id, privileged=privileged) as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
