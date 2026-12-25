"""Feature-flag parsing and defaults. Every flag has an OFF test here; ON paths are in tests/flags/."""

import pytest
from app.core.config import KNOWN_FEATURE_FLAGS, Settings
from app.core.guards import unknown_feature_flags
from pydantic import ValidationError

FLAG_FIELDS = {
    "FEATURE_OIDC_JWKS": "feature_oidc_jwks",
    "FEATURE_AZURE_OPENAI_EMBEDDINGS": "feature_azure_openai_embeddings",
    "FEATURE_AZURE_OPENAI_CHAT": "feature_azure_openai_chat",
    "FEATURE_OTEL_EXPORTER": "feature_otel_exporter",
    "FEATURE_RLS": "feature_rls",
    "FEATURE_SHARED_RATE_LIMIT": "feature_shared_rate_limit",
    "FEATURE_REQUIRE_DB_TLS": "feature_require_db_tls",
}


@pytest.fixture(autouse=True)
def _no_flags_in_env(monkeypatch):
    for name in KNOWN_FEATURE_FLAGS:
        monkeypatch.delenv(name, raising=False)


@pytest.mark.flags
@pytest.mark.parametrize("flag", sorted(FLAG_FIELDS))
def test_every_flag_defaults_off(flag):
    s = Settings()
    assert getattr(s, FLAG_FIELDS[flag]) is False, f"{flag} must default OFF"


@pytest.mark.flags
@pytest.mark.parametrize("raw,expected", [("true", True), ("1", True), ("on", True), ("false", False), ("0", False)])
def test_flag_accepts_standard_booleans(monkeypatch, raw, expected):
    monkeypatch.setenv("FEATURE_RLS", raw)
    assert Settings().feature_rls is expected


@pytest.mark.flags
@pytest.mark.parametrize("raw", ["maybe", "yes please", "2", "enabled"])
def test_malformed_flag_value_fails_startup(monkeypatch, raw):
    monkeypatch.setenv("FEATURE_RLS", raw)
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.flags
def test_unknown_feature_flag_name_is_reported():
    env = {"FEATURE_RLSS": "true", "FEATURE_RLS": "true", "PATH": "/bin"}
    assert unknown_feature_flags(env) == ["FEATURE_RLSS"]


@pytest.mark.flags
def test_docs_and_metrics_default_on_outside_production_and_off_in_production():
    assert Settings(APP_ENV="demo").docs_enabled is True
    assert Settings(APP_ENV="demo").metrics_enabled is True
    assert Settings(APP_ENV="production").docs_enabled is False
    assert Settings(APP_ENV="production").metrics_enabled is False


@pytest.mark.flags
def test_docs_flag_overrides_default():
    assert Settings(APP_ENV="demo", FEATURE_API_DOCS="false").docs_enabled is False
    assert Settings(APP_ENV="production", FEATURE_API_DOCS="true").docs_enabled is True


@pytest.mark.flags
def test_invalid_auth_mode_fails_startup(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "none")
    with pytest.raises(ValidationError):
        Settings()
