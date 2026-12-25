"""FEATURE_RLS: PostgreSQL row-level security on tenant-scoped tables, against the REAL database.

The compose owner role is a superuser, which bypasses RLS. These tests therefore switch to the
non-owner role `adaptive_app` the same way the application does (SET LOCAL ROLE per transaction).
"""

import pytest
from app.core.config import get_settings
from app.db.session import APP_ROLE, get_engine, new_session
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

pytestmark = [pytest.mark.integration, pytest.mark.flags]

TENANT_TABLE_COUNT = 19


async def _count_learners(tenant: str | None) -> int:
    async with get_engine().connect() as conn:
        tx = await conn.begin()
        try:
            await conn.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
            if tenant is not None:
                await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant})
            return (await conn.execute(text("SELECT count(*) FROM learners"))).scalar_one()
        finally:
            await tx.rollback()


async def test_policies_exist_on_every_tenant_table():
    async with get_engine().connect() as conn:
        n = (await conn.execute(text(
            "SELECT count(*) FROM pg_policies WHERE policyname = 'tenant_isolation'"))).scalar_one()
        enabled = (await conn.execute(text(
            "SELECT count(*) FROM pg_class WHERE relname IN (SELECT tablename FROM pg_policies "
            "WHERE policyname='tenant_isolation') AND relrowsecurity"))).scalar_one()
    assert n == TENANT_TABLE_COUNT
    assert enabled == TENANT_TABLE_COUNT


async def test_query_without_tenant_setting_returns_no_rows(tenant_env):
    assert await _count_learners(None) == 0


async def test_own_tenant_sees_its_rows_and_other_tenants_see_none(tenant_env):
    assert await _count_learners(tenant_env["tenant"]) >= 1
    assert await _count_learners("tenant-that-does-not-exist") == 0


async def test_cross_tenant_update_affects_no_rows(tenant_env):
    async with get_engine().connect() as conn:
        tx = await conn.begin()
        try:
            await conn.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
            await conn.execute(text("SELECT set_config('app.tenant_id', 'tenant-other', true)"))
            result = await conn.execute(text("UPDATE learners SET pseudonym = 'hijacked' WHERE id = :id"),
                                        {"id": tenant_env["learner_id"]})
            assert result.rowcount == 0
        finally:
            await tx.rollback()


async def test_write_that_moves_a_row_to_another_tenant_is_refused(tenant_env):
    async with get_engine().connect() as conn:
        tx = await conn.begin()
        try:
            await conn.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
            await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_env["tenant"]})
            with pytest.raises(DBAPIError) as exc:
                await conn.execute(text("UPDATE learners SET tenant_id = 'tenant-other' WHERE id = :id"),
                                   {"id": tenant_env["learner_id"]})
            assert "row-level security" in str(exc.value)
        finally:
            await tx.rollback()


async def test_flag_on_session_binding_end_to_end(tenant_env, monkeypatch):
    """With FEATURE_RLS=true, sessions opened by the application obey the same rules."""
    monkeypatch.setenv("FEATURE_RLS", "true")
    get_settings.cache_clear()
    try:
        async with new_session() as unbound:
            assert (await unbound.execute(text("SELECT count(*) FROM learners"))).scalar_one() == 0
        async with new_session(tenant_env["tenant"]) as bound:
            assert (await bound.execute(text("SELECT count(*) FROM learners"))).scalar_one() >= 1
        async with new_session("tenant-other") as other:
            assert (await other.execute(text("SELECT count(*) FROM learners"))).scalar_one() == 0
    finally:
        monkeypatch.delenv("FEATURE_RLS")
        get_settings.cache_clear()


async def test_privileged_session_is_not_bound_even_when_flag_on(tenant_env, monkeypatch):
    monkeypatch.setenv("FEATURE_RLS", "true")
    get_settings.cache_clear()
    try:
        async with new_session(privileged=True) as s:
            assert (await s.execute(text("SELECT count(*) FROM learners"))).scalar_one() >= 1
    finally:
        monkeypatch.delenv("FEATURE_RLS")
        get_settings.cache_clear()
