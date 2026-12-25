# Feature flags

Every capability that is disabled, simulated, or needs an external account is a flag. Flags are read
from `FEATURE_<NAME>` environment variables in `backend/app/core/config.py`.

Rules (enforced in code):

- **Default OFF** unless the table says otherwise. Malformed values (anything other than true/false,
  1/0, yes/no, on/off) fail startup. Unknown `FEATURE_*` names fail startup (`core/guards.py`).
- A flag that needs an external account **refuses to start** when that account is not configured
  (`tests/unit/test_guards.py`).
- Each flag has a test for OFF (current behaviour unchanged) and ON (new path, using a fake or
  mock transport). No test contacts a live provider.

| Flag | Default | What it enables | What it requires | Still unverified when ON |
|---|---|---|---|---|
| `FEATURE_OIDC_JWKS` | off | RS256 JWT validation against `OIDC_JWKS_URL`: issuer, audience, expiry, required claims, `kid`; `alg` must be RS256 (HS256 with a `kid` is rejected). Keys cached for `OIDC_JWKS_TTL_S`. | `OIDC_JWKS_URL`; `OIDC_ISSUER` matching the token `iss`. Production requires it. | Not tested against a real identity provider. Tests use locally generated RSA keys and a mocked JWKS. Token revocation and role mapping from the IdP are not implemented. |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | off | Uses the Azure OpenAI embedding adapter (`text-embedding-3-small`, `dimensions` = stored vector size) for ingestion and search instead of the hashing embedder. | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `EMBEDDING_PROVIDER=azure_openai`. | No live embedding call has been made. Retrieval quality on real content is unmeasured. |
| `FEATURE_AZURE_OPENAI_CHAT` | off | Uses the Azure OpenAI chat adapter behind the `LLMClient` interface for formative hints. Learner and content text is wrapped as untrusted data; output is capped at 500 characters and is never executed. | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_CHAT_DEPLOYMENT`. | No live chat call. Hint quality and prompt-injection resistance against a real model are not evaluated. |
| `FEATURE_OTEL_EXPORTER` | off | Attaches an OTLP/HTTP span exporter to the process tracer; the exporter posts to `<OTEL_EXPORTER_OTLP_ENDPOINT>/v1/traces`. | `OTEL_EXPORTER_OTLP_ENDPOINT`. | Export to a real collector is not run here. Tests use an in-memory exporter and a fake OTLP class. |
| `FEATURE_RLS` | off | PostgreSQL row-level security on the 19 tenant-scoped tables. Each transaction runs as role `adaptive_app` with `SET LOCAL app.tenant_id`. A session with no tenant sees no tenant rows. | Migration `9a1c2e3f4b5d` (applied by the normal `alembic upgrade head`). | The compose owner role is a superuser, which bypasses RLS; enforcement relies on the role switch. Azure's admin user must be allowed to `SET ROLE adaptive_app` (not verified). |
| `FEATURE_SHARED_RATE_LIMIT` | off | Fixed-window rate limit counted in Redis, shared by all API replicas. Default is the in-process sliding window (one replica only). | `REDIS_URL`. Start Redis with `docker compose --profile shared-ratelimit up -d`. | Not exercised against a live Redis container. Tests use `fakeredis`. If Redis is down, requests fail with an error rather than falling back. |
| `FEATURE_REQUIRE_DB_TLS` | off (**on** in production) | Startup refuses a `DATABASE_URL` without `ssl=require` (or `sslmode=require`). | A TLS-enabled database URL. | TLS is not tested against a TLS-enabled PostgreSQL here. |
| `FEATURE_API_DOCS` | auto: on outside production, off in production | Serves `/docs`, `/redoc`, `/openapi.json`. Set explicitly to override. | none | Compose sets an empty value (auto). |
| `FEATURE_METRICS_ENDPOINT` | auto: on outside production, off in production | Serves Prometheus `/metrics`. | none | No authentication on `/metrics`. Keep it off, or restrict it at the network layer, in production. |

Related settings that are not flags: `AUTH_MODE` (`dev` or `oidc`; `dev` is refused in production),
`DEV_TOKEN_ENABLED`, `APP_ENV`, `EMBEDDING_PROVIDER`.

## Production guards (`APP_ENV=production`)

Startup refuses to run unless all of these hold (each refusal has a test in `tests/unit/test_guards.py`):

- `DEV_TOKEN_ENABLED=false` and `AUTH_MODE=oidc`
- `FEATURE_OIDC_JWKS=true` with `OIDC_JWKS_URL`
- `JWT_SECRET` is at least 32 characters and contains no placeholder marker (`change-me`, `dev-only`, ...)
- `DATABASE_URL` does not contain the development password
- `FEATURE_REQUIRE_DB_TLS=true` and TLS is set in `DATABASE_URL`

Those checks are not a substitute for a real environment review; see `docs/production-readiness.md`.

## Reproducing each state

```bash
# OFF (default): the stack starts with every flag off
docker compose up -d --build

# ON, for one run
FEATURE_RLS=true docker compose run --rm api pytest -q -p no:cacheprovider

# Refusal demo: production with the dev token enabled must not start
docker compose run --rm --no-deps -e APP_ENV=production api python -c "from app.main import create_app; create_app()"
```
