"""Runtime configuration from environment (never from committed secrets).

Feature flags are `FEATURE_<NAME>` environment variables. They default OFF unless noted. Pydantic
rejects malformed booleans and `validate_settings` (core/guards.py) rejects unknown FEATURE_* names,
so a typo fails at startup instead of silently disabling a control.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_ISSUER = "https://dev-issuer.adaptive-learning.local"  # clearly labelled demo issuer
DEV_JWT_SECRET = "dev-only-secret-change-me-0123456789"  # refused when APP_ENV=production

# Every flag the application understands. Anything else named FEATURE_* fails startup.
KNOWN_FEATURE_FLAGS = (
    "FEATURE_OIDC_JWKS",
    "FEATURE_AZURE_OPENAI_EMBEDDINGS",
    "FEATURE_AZURE_OPENAI_CHAT",
    "FEATURE_OTEL_EXPORTER",
    "FEATURE_RLS",
    "FEATURE_SHARED_RATE_LIMIT",
    "FEATURE_REQUIRE_DB_TLS",
    "FEATURE_API_DOCS",
    "FEATURE_METRICS_ENDPOINT",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    app_env: str = Field(default="demo", alias="APP_ENV")
    auth_mode: Literal["dev", "oidc"] = Field(default="dev", alias="AUTH_MODE")
    database_url: str = Field(
        default="postgresql+asyncpg://adaptive:adaptive@localhost:5541/adaptive_learning",
        alias="DATABASE_URL",
    )
    jwt_secret: str = Field(default=DEV_JWT_SECRET, alias="JWT_SECRET")
    jwt_audience: str = Field(default="adaptive-learning-api", alias="JWT_AUDIENCE")
    oidc_issuer: str = Field(default=DEV_ISSUER, alias="OIDC_ISSUER")
    oidc_jwks_url: str | None = Field(default=None, alias="OIDC_JWKS_URL")
    oidc_jwks_ttl_s: float = Field(default=300.0, alias="OIDC_JWKS_TTL_S")
    rate_limit_per_minute: int = Field(default=600, alias="RATE_LIMIT_PER_MINUTE")
    workflow_timeout_s: float = Field(default=20.0, alias="WORKFLOW_TIMEOUT_S")
    execute_timeout_s: float = Field(default=10.0, alias="EXECUTE_TIMEOUT_S")
    approval_ttl_minutes: int = Field(default=30, alias="APPROVAL_TTL_MINUTES")
    min_cohort_size: int = Field(default=5, alias="MIN_COHORT_SIZE")
    embedding_provider: Literal["hashing", "azure_openai"] = Field(default="hashing", alias="EMBEDDING_PROVIDER")
    azure_openai_endpoint: str | None = Field(default=None, alias="AZURE_OPENAI_ENDPOINT")
    azure_openai_api_key: str | None = Field(default=None, alias="AZURE_OPENAI_API_KEY")
    azure_openai_embedding_deployment: str = Field(
        default="text-embedding-3-small", alias="AZURE_OPENAI_EMBEDDING_DEPLOYMENT"
    )
    azure_openai_chat_deployment: str = Field(default="gpt-4o-mini", alias="AZURE_OPENAI_CHAT_DEPLOYMENT")
    otel_exporter_otlp_endpoint: str | None = Field(default=None, alias="OTEL_EXPORTER_OTLP_ENDPOINT")
    redis_url: str | None = Field(default=None, alias="REDIS_URL")
    dev_token_enabled: bool = Field(default=True, alias="DEV_TOKEN_ENABLED")

    # Feature flags (default OFF unless noted in docs/feature-flags.md)
    feature_oidc_jwks: bool = Field(default=False, alias="FEATURE_OIDC_JWKS")
    feature_azure_openai_embeddings: bool = Field(default=False, alias="FEATURE_AZURE_OPENAI_EMBEDDINGS")
    feature_azure_openai_chat: bool = Field(default=False, alias="FEATURE_AZURE_OPENAI_CHAT")
    feature_otel_exporter: bool = Field(default=False, alias="FEATURE_OTEL_EXPORTER")
    feature_rls: bool = Field(default=False, alias="FEATURE_RLS")
    feature_shared_rate_limit: bool = Field(default=False, alias="FEATURE_SHARED_RATE_LIMIT")
    feature_require_db_tls: bool = Field(default=False, alias="FEATURE_REQUIRE_DB_TLS")
    # Default is ON outside production and OFF in production (see docs_enabled / metrics_enabled).
    feature_api_docs: bool | None = Field(default=None, alias="FEATURE_API_DOCS")
    feature_metrics_endpoint: bool | None = Field(default=None, alias="FEATURE_METRICS_ENDPOINT")

    @field_validator("feature_api_docs", "feature_metrics_endpoint", mode="before")
    @classmethod
    def _unset_means_default(cls, value):
        # An empty value (e.g. compose `${FLAG:-}`) means "use the environment default", not an error.
        return None if value in ("", "auto", None) else value

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def docs_enabled(self) -> bool:
        return self.feature_api_docs if self.feature_api_docs is not None else not self.is_production

    @property
    def metrics_enabled(self) -> bool:
        return self.feature_metrics_endpoint if self.feature_metrics_endpoint is not None else not self.is_production


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
