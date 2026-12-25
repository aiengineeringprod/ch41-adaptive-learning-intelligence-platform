"""FEATURE_API_DOCS and FEATURE_METRICS_ENDPOINT: OFF/ON behaviour, and the production surface."""

import httpx
import pytest
from app.core.config import Settings
from app.main import create_app

pytestmark = pytest.mark.flags


def _clean_surface_env(monkeypatch):
    # Compose exports the demo values into the container; the production default must come from code.
    monkeypatch.delenv("FEATURE_API_DOCS", raising=False)
    monkeypatch.delenv("FEATURE_METRICS_ENDPOINT", raising=False)


def _app_for(monkeypatch, **env):
    _clean_surface_env(monkeypatch)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    from app.core.config import get_settings

    get_settings.cache_clear()
    return create_app()


async def _status(app, path):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        return (await c.get(path)).status_code


async def test_demo_defaults_serve_docs_and_metrics(monkeypatch):
    app = _app_for(monkeypatch, APP_ENV="demo")
    assert await _status(app, "/docs") == 200
    assert await _status(app, "/openapi.json") == 200
    assert await _status(app, "/metrics") == 200


async def test_docs_flag_off_hides_swagger_and_openapi(monkeypatch):
    app = _app_for(monkeypatch, APP_ENV="demo", FEATURE_API_DOCS="false")
    assert await _status(app, "/docs") == 404
    assert await _status(app, "/redoc") == 404
    assert await _status(app, "/openapi.json") == 404


async def test_metrics_flag_off_hides_metrics(monkeypatch):
    app = _app_for(monkeypatch, APP_ENV="demo", FEATURE_METRICS_ENDPOINT="false")
    assert await _status(app, "/metrics") == 404
    assert await _status(app, "/v1/health") == 200


async def test_production_hides_docs_and_metrics_by_default(monkeypatch):
    from tests.unit.test_guards import PROD_OK

    app = _app_for(monkeypatch, **PROD_OK)
    assert await _status(app, "/docs") == 404
    assert await _status(app, "/openapi.json") == 404
    assert await _status(app, "/metrics") == 404


async def test_production_refuses_dev_token_endpoint(monkeypatch):
    from tests.unit.test_guards import PROD_OK

    app = _app_for(monkeypatch, **PROD_OK)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        r = await c.post("/v1/auth/dev-token", json={"subject": "a", "tenant_id": "t", "role": "admin"})
    assert r.status_code in (403, 404)


def test_settings_default_for_docs_is_not_production(monkeypatch):
    _clean_surface_env(monkeypatch)
    assert Settings(APP_ENV="production").docs_enabled is False
