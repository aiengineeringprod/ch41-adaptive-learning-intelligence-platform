"""Startup validation: refuses unsafe or incomplete configuration before the app serves traffic.

Every rule has a unit test in tests/unit/test_guards.py. Production (APP_ENV=production) adds the
strict rules; flags that need an external account refuse to start without their configuration.
"""

from __future__ import annotations

from collections.abc import Mapping

from app.core.config import DEV_JWT_SECRET, KNOWN_FEATURE_FLAGS, Settings

PLACEHOLDER_MARKERS = ("change-me", "dev-only", "placeholder", "example", "changeme")
DEV_DB_PASSWORDS = ("adaptive:adaptive@", "adaptive-dev-only-password")
TLS_MARKERS = ("ssl=require", "ssl=verify-full", "ssl=verify-ca", "sslmode=require", "sslmode=verify-full",
               "sslmode=verify-ca")


class ConfigError(RuntimeError):
    """Raised at startup. The message lists every problem found, not only the first."""


def unknown_feature_flags(env: Mapping[str, str]) -> list[str]:
    return sorted(k for k in env if k.startswith("FEATURE_") and k not in KNOWN_FEATURE_FLAGS)


def _is_placeholder(secret: str) -> bool:
    lowered = secret.lower()
    return len(secret) < 32 or any(marker in lowered for marker in PLACEHOLDER_MARKERS) or secret == DEV_JWT_SECRET


def collect_problems(s: Settings, env: Mapping[str, str] | None = None) -> list[str]:
    problems: list[str] = []
    for name in unknown_feature_flags(env or {}):
        problems.append(f"unknown feature flag {name}; known flags: {', '.join(KNOWN_FEATURE_FLAGS)}")

    # Flags that need an external account must have that account configured.
    if s.feature_oidc_jwks and not s.oidc_jwks_url:
        problems.append("FEATURE_OIDC_JWKS=true requires OIDC_JWKS_URL")
    if (s.feature_azure_openai_embeddings or s.feature_azure_openai_chat) and (
        not s.azure_openai_endpoint or not s.azure_openai_api_key
    ):
        problems.append("Azure OpenAI flags require AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY")
    if s.feature_azure_openai_embeddings and s.embedding_provider != "azure_openai":
        problems.append("FEATURE_AZURE_OPENAI_EMBEDDINGS=true requires EMBEDDING_PROVIDER=azure_openai")
    if s.embedding_provider == "azure_openai" and not s.feature_azure_openai_embeddings:
        problems.append("EMBEDDING_PROVIDER=azure_openai requires FEATURE_AZURE_OPENAI_EMBEDDINGS=true")
    if s.feature_otel_exporter and not s.otel_exporter_otlp_endpoint:
        problems.append("FEATURE_OTEL_EXPORTER=true requires OTEL_EXPORTER_OTLP_ENDPOINT")
    if s.feature_shared_rate_limit and not s.redis_url:
        problems.append("FEATURE_SHARED_RATE_LIMIT=true requires REDIS_URL")
    if s.feature_require_db_tls and not any(marker in s.database_url.lower() for marker in TLS_MARKERS):
        problems.append("FEATURE_REQUIRE_DB_TLS=true requires DATABASE_URL with ssl=require (or sslmode=require)")

    if s.is_production:
        if s.dev_token_enabled:
            problems.append("production refuses DEV_TOKEN_ENABLED=true (dev token issuer)")
        if s.auth_mode != "oidc":
            problems.append("production requires AUTH_MODE=oidc (AUTH_MODE=dev is refused)")
        if not s.feature_oidc_jwks:
            problems.append("production requires FEATURE_OIDC_JWKS=true")
        if _is_placeholder(s.jwt_secret):
            problems.append("production refuses a default, placeholder or short JWT_SECRET (min 32 chars)")
        if any(marker in s.database_url for marker in DEV_DB_PASSWORDS):
            problems.append("production refuses the development database password in DATABASE_URL")
        if not s.feature_require_db_tls:
            problems.append("production requires FEATURE_REQUIRE_DB_TLS=true")
    return problems


def validate_settings(s: Settings, env: Mapping[str, str] | None = None) -> None:
    problems = collect_problems(s, env)
    if problems:
        raise ConfigError("refusing to start: " + "; ".join(problems))
