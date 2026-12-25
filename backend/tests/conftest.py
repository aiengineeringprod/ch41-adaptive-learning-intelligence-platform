"""Shared fixtures. Integration-level tests run against the REAL PostgreSQL+pgvector container
(DATABASE_URL points at the compose `db` service). Each test uses its own tenant for isolation.
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

import httpx
import pytest

os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "100000")  # rate-limit behaviour is tested separately
os.environ.setdefault("APP_ENV", "demo")

from app.core.config import DEV_ISSUER, get_settings
from app.core.security import Actor, issue_dev_token
from app.main import create_app

FIXTURES = Path(__file__).resolve().parent.parent / "app" / "fixtures"


@pytest.fixture(autouse=True)
def _fresh_settings():
    """Settings are cached per process; clear around every test so env overrides cannot leak."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def app():
    return create_app()


@pytest.fixture()
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def token(subject: str, tenant: str, role: str) -> str:
    return issue_dev_token(subject, tenant, role, get_settings())


def headers(subject: str, tenant: str, role: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token(subject, tenant, role)}"}


def new_tenant() -> str:
    return f"t-{uuid.uuid4().hex[:10]}"


def curriculum_payload() -> dict:
    raw = json.loads((FIXTURES / "curriculum.json").read_text(encoding="utf-8"))
    return {"skills": raw["skills"], "learning_objects": raw["learning_objects"], "items": raw["items"]}


@pytest.fixture()
async def tenant_env(client):
    """A fresh tenant with curriculum, an instructor, an admin, and one consented adult learner."""
    tenant = new_tenant()
    instr = headers("instructor-test", tenant, "instructor")
    admin = headers("admin-test", tenant, "admin")
    r = await client.post("/v1/curriculum/import", json=curriculum_payload(), headers=instr)
    assert r.status_code == 200, r.text
    r = await client.post("/v1/learners", headers=instr, json={
        "pseudonym": f"l-{uuid.uuid4().hex[:8]}", "class_id": "class-test", "age_band": "18_plus"})
    assert r.status_code == 201, r.text
    learner_id = r.json()["id"]
    lh = headers(learner_id, tenant, "learner")
    r = await client.post(f"/v1/learners/{learner_id}/consents", headers=lh, json={
        "purpose": "adaptive_practice", "basis": "self", "granted_by": "learner"})
    assert r.status_code == 201, r.text
    consent_id = r.json()["id"]
    return {"tenant": tenant, "instr": instr, "admin": admin, "learner_id": learner_id, "lh": lh,
            "consent_id": consent_id}


def answer_key(item_code: str) -> str:
    raw = json.loads((FIXTURES / "curriculum.json").read_text(encoding="utf-8"))
    return next(i["answer_key"] for i in raw["items"] if i["code"] == item_code)


def actor(subject: str = "x", tenant: str = "t", role: str = "admin") -> Actor:
    return Actor(subject=subject, tenant_id=tenant, role=role, issuer=DEV_ISSUER)
