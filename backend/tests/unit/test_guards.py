"""Startup guards: each refusal has a test. A valid production configuration must pass."""

import pytest
from app.core.config import Settings
from app.core.guards import ConfigError, collect_problems, validate_settings

STRONG_SECRET = "Xq7mT2vLp9Rw4Zk8Bn3Hd6Fs1Gy5Jc0Ua"  # 34 chars, no placeholder markers
PROD_DB = "postgresql+asyncpg://svc_app:Strong-Passw0rd@db.internal:5432/adaptive?ssl=require"
PROD_OK = {
    "APP_ENV": "production",
    "AUTH_MODE": "oidc",
    "DEV_TOKEN_ENABLED": "false",
    "FEATURE_OIDC_JWKS": "true",
    "OIDC_ISSUER": "https://login.example.test/",
    "OIDC_JWKS_URL": "https://login.example.test/.well-known/jwks.json",
    "JWT_SECRET": STRONG_SECRET,
    "DATABASE_URL": PROD_DB,
    "FEATURE_REQUIRE_DB_TLS": "true",
}


def _settings(**overrides) -> Settings:
    env = {**PROD_OK, **overrides}
    env = {k: v for k, v in env.items() if v is not None}
    return Settings(**env)


def test_valid_production_configuration_passes():
    assert collect_problems(_settings(), {}) == []


@pytest.mark.parametrize("overrides,expected", [
    ({"DEV_TOKEN_ENABLED": "true"}, "DEV_TOKEN_ENABLED"),
    ({"AUTH_MODE": "dev"}, "AUTH_MODE=oidc"),
    ({"FEATURE_OIDC_JWKS": "false"}, "FEATURE_OIDC_JWKS=true"),
    ({"JWT_SECRET": "dev-only-secret-change-me-0123456789"}, "placeholder"),
    ({"JWT_SECRET": "short"}, "placeholder"),
    ({"JWT_SECRET": "change-me-change-me-change-me-123456"}, "placeholder"),
    ({"DATABASE_URL": "postgresql+asyncpg://adaptive:adaptive@db:5432/x?ssl=require"}, "development database password"),
    ({"DATABASE_URL": "postgresql+asyncpg://svc:pw@db:5432/x?ssl=require",
      "FEATURE_REQUIRE_DB_TLS": "false"}, "FEATURE_REQUIRE_DB_TLS=true"),
])
def test_production_refuses_unsafe_configuration(overrides, expected):
    problems = collect_problems(_settings(**overrides), {})
    assert any(expected in p for p in problems), problems
    with pytest.raises(ConfigError):
        validate_settings(_settings(**overrides), {})


def test_tls_flag_requires_tls_in_database_url_outside_production():
    s = Settings(APP_ENV="demo", FEATURE_REQUIRE_DB_TLS="true", DATABASE_URL="postgresql+asyncpg://u:p@db/x")
    assert any("FEATURE_REQUIRE_DB_TLS=true requires" in p for p in collect_problems(s, {}))


@pytest.mark.parametrize("flag_overrides,expected", [
    ({"FEATURE_OIDC_JWKS": "true", "OIDC_JWKS_URL": None}, "OIDC_JWKS_URL"),
    ({"FEATURE_AZURE_OPENAI_CHAT": "true"}, "AZURE_OPENAI_ENDPOINT"),
    ({"FEATURE_AZURE_OPENAI_EMBEDDINGS": "true", "AZURE_OPENAI_ENDPOINT": "https://x.test",
      "AZURE_OPENAI_API_KEY": "k"}, "requires EMBEDDING_PROVIDER=azure_openai"),
    ({"EMBEDDING_PROVIDER": "azure_openai"}, "requires FEATURE_AZURE_OPENAI_EMBEDDINGS=true"),
    ({"FEATURE_OTEL_EXPORTER": "true"}, "OTEL_EXPORTER_OTLP_ENDPOINT"),
    ({"FEATURE_SHARED_RATE_LIMIT": "true"}, "REDIS_URL"),
])
def test_flag_without_external_configuration_refuses_to_start(flag_overrides, expected):
    s = Settings(APP_ENV="demo", **{"REDIS_URL": None, "OTEL_EXPORTER_OTLP_ENDPOINT": None,
                                    "OIDC_JWKS_URL": None, **flag_overrides})
    problems = collect_problems(s, {})
    assert any(expected in p for p in problems), problems


def test_unknown_feature_flag_refuses_to_start():
    s = Settings(APP_ENV="demo")
    problems = collect_problems(s, {"FEATURE_RLSS": "true"})
    assert any("unknown feature flag FEATURE_RLSS" in p for p in problems)


def test_demo_defaults_start_cleanly():
    assert collect_problems(Settings(APP_ENV="demo"), {}) == []


def test_create_app_refuses_production_with_dev_token(monkeypatch):
    from app.main import create_app

    for key, value in {**PROD_OK, "DEV_TOKEN_ENABLED": "true"}.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(ConfigError, match="DEV_TOKEN_ENABLED"):
        create_app()
