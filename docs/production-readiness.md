# Production readiness (Chapter 41 companion)

**Verdict: this project is NOT production ready.** It is a teaching and demo system with synthetic data.
Every item below is either implemented behind a flag and tested with fakes, implemented and tested locally,
or explicitly not verifiable in this environment. Nothing here has been deployed to Azure.

Status values: **Done** (implemented and exercised locally), **Flagged OFF** (implemented, default OFF,
ON path tested with fakes), **Not verifiable here** (needs a real account, host, or environment).

## 1. Feature flags

| Item | Status | Evidence | What remains in a real environment |
|---|---|---|---|
| Central flag registry, `FEATURE_*`, default OFF, malformed or unknown names refuse startup | Done | `backend/app/core/config.py`, `tests/unit/test_features.py` (every flag OFF default; malformed; unknown name) | none |
| Flags documented: default, enables, requires, still unverified | Done | `docs/feature-flags.md` | keep in sync when flags change |
| `FEATURE_OIDC_JWKS` | Flagged OFF | `tests/flags/test_oidc_jwks.py` (12 tests: valid RS256, audience, expiry, issuer, unknown kid, wrong key, HS256-with-kid rejected, missing iat, IdP outage = 503, JWKS cache, flag OFF refuses OIDC) | real identity provider, token revocation, role and tenant claim mapping |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | Flagged OFF | `tests/flags/test_azure_adapters.py` (MockTransport: URL, key header, dimensions, ordering, HTTP error raised) | live embedding call, retrieval quality on real content |
| `FEATURE_AZURE_OPENAI_CHAT` | Flagged OFF | `tests/flags/test_azure_adapters.py` (learner text wrapped as `<untrusted>`, output capped at 500 chars, flag OFF returns the fake) | live chat call, hint quality, prompt-injection evaluation against a real model |
| `FEATURE_OTEL_EXPORTER` | Flagged OFF | `tests/flags/test_otel_exporter.py` (spans reach an in-memory exporter; OTLP endpoint gets `/v1/traces`; idempotent) | export to a real collector |
| `FEATURE_RLS` (PostgreSQL row-level security, 19 tables) | Done (runtime tested on real Postgres) | migration `9a1c2e3f4b5d`; `tests/flags/test_rls.py` (no-tenant query returns nothing, own tenant visible, cross-tenant read and update affect 0 rows, moving a row to another tenant refused by WITH CHECK, flag-ON session binding, privileged session); full API suite run with `FEATURE_RLS=true` (153 passed); migration re-applied twice (downgrade, upgrade, stamp, upgrade) with 19 policies still in place | the compose owner is a superuser, so enforcement depends on the per-transaction role switch. Confirm the Azure admin role may `SET ROLE adaptive_app`. Confirm the app role has no BYPASSRLS. |
| `FEATURE_SHARED_RATE_LIMIT` (Redis, compose profile `shared-ratelimit`) | Flagged OFF | `tests/flags/test_rate_limit_store.py` (fakeredis: limit enforced, two replicas share one counter, key has TTL, flag OFF uses in-process store) | live Redis container with two API replicas. Redis outage currently surfaces as an error, not a controlled 503. |
| `FEATURE_REQUIRE_DB_TLS` | Flagged OFF (required in production) | `tests/unit/test_guards.py` (URL without `ssl=require` refused) | TLS handshake against a TLS-enabled PostgreSQL |
| `FEATURE_API_DOCS`, `FEATURE_METRICS_ENDPOINT` | Done | `tests/flags/test_production_surface.py` (demo: 200; flag OFF: 404; production default: 404) | `/metrics` has no authentication. Restrict at the network layer. |

## 2. Production guards (APP_ENV=production)

| Item | Status | Evidence | What remains |
|---|---|---|---|
| Dev token issuer refused | Done | `tests/unit/test_guards.py::test_production_refuses_unsafe_configuration`, `tests/security/test_security.py::test_dev_issuer_is_refused_in_production`; live: `docker compose run --rm --no-deps -e APP_ENV=production api python -c "from app.main import create_app; create_app()"` exits 1 and lists every problem | none |
| `AUTH_MODE=dev` refused in production | Done | guard test; startup message | none |
| Default, placeholder or short `JWT_SECRET` refused | Done | guard tests (dev secret, short, `change-me`) | secret rotation process |
| Development database password refused | Done | guard test | secret management in Key Vault (see section 4) |
| `FEATURE_REQUIRE_DB_TLS` required in production | Done (config check) | guard test | TLS not verified end to end |
| Any flag with no external configuration refuses to start | Done | `test_flag_without_external_configuration_refuses_to_start` (6 cases) | none |
| Containers non-root | Done | `docker inspect` on running stack: api and mcp `appuser` (uid 10001); web `101` (nginx-unprivileged). Postgres container runs its official entrypoint as root, then drops privileges. | none for app containers |
| Read-only root filesystem | Done | `ReadonlyRootfs=true` for api, mcp, web; a write to `/srv/backend` fails with "Read-only file system"; `/tmp` is a tmpfs | Postgres container not read-only |
| No secrets baked into images | Done | `.dockerignore` excludes `.env*`; secrets come from environment only; Compose defaults are dev-only values | Review before any real deployment |
| Resource limits | Done | `deploy.resources.limits` (api 1 CPU, 512M; mcp 0.5 CPU, 256M; web 0.5 CPU, 128M; db 1 CPU, 1G); `docker inspect` memory values match | limits are not tuned for load |
| Capabilities dropped, no-new-privileges | Done | `CapDrop=[ALL]`, `no-new-privileges:true` on api, mcp, web, redis | none |
| Health checks retained | Done | Compose healthchecks for db, api, mcp, web; all reported `healthy` after rebuild | none |
| Structured logs with redaction | Done (re-run) | `tests/security/test_security.py` and the redaction tests pass with flags off and with `FEATURE_RLS=true` | penetration test of log handling |

## 3. Security and quality checks (commands and counts in docs/test-report.md)

| Item | Status | Evidence | What remains |
|---|---|---|---|
| Backend dependency audit (`pip-audit`) | Done: 0 known vulnerabilities in `backend/requirements.lock.txt` | `docs/test-report.md` | Re-run on every dependency change. The lock file includes dev packages. |
| MCP dependency audit (`pip-audit`) | Done: 0 known vulnerabilities in `mcp_server/requirements.lock.txt` | `docs/test-report.md` | same |
| Frontend production dependencies (`npm audit --omit=dev`) | Done: 0 vulnerabilities | `docs/test-report.md` | none |
| Frontend dev dependencies (`npm audit`, full) | **Not fixed**: 7 advisories in the test toolchain (vitest 2.x, vite 5.x, esbuild, tinypool). Not in the shipped image (nginx serves only `dist/`). Fix needs a vitest and vite major upgrade. | `docs/test-report.md` | vitest and vite major upgrade |
| Lint (`ruff check`) | Done: clean with `ruff.toml` | `docs/test-report.md` | none |
| Image vulnerability scan | **Not performed**: `trivy` is not installed; `docker scout` is installed but needs a Docker login, which this environment does not have | none | run `docker scout cves` or `trivy image` in CI with registry access |
| Load test (local, single host) | Done (local only) | `scripts/load_test.py`; numbers in `docs/test-report.md` | capacity testing in Azure with realistic data and concurrency |
| Penetration test | Not done | none | external test |

## 4. Azure (validated only; nothing deployed)

| Item | Status | Evidence | What remains |
|---|---|---|---|
| `bicep build` passes with no warnings | Done | `deploy/azure/main.bicep` | `az bicep build` in CI (the `az` CLI is not installed here; the standalone `bicep` CLI was used) |
| User-assigned managed identity for Container Apps | Done | `identity` resource and `identity:` on each app | role assignment scope review |
| Key Vault with RBAC, purge protection, soft delete 90 days | Done | `Microsoft.KeyVault/vaults` resource | network restriction (private endpoint) |
| Secrets referenced by identity (`keyVaultUrl` + `identity`) | Done | `database-url`, `jwt-secret`, `azure-openai-key` in `apiApp.configuration.secrets` | operators must create the three secrets; Bicep does not contain values |
| No `listKeys()` in app secrets | Done | the earlier draft used `aoai.listKeys()` and `log.listKeys()`; removed (Container Apps uses `azure-monitor` log destination) | none |
| PostgreSQL Flexible Server 16, pgvector allow-listed, TLS required | Done (config) | `azure.extensions=VECTOR`, `require_secure_transport=ON` | confirm the pgvector extension is created by migration on Azure; confirm the `adaptive_app` role model works with the admin login |
| Diagnostic settings | Done | `Microsoft.Insights/diagnosticSettings` to the Log Analytics workspace | retention and alerting |
| Liveness and readiness probes on the API | Done | `probes` on the API container | none |
| Azure OpenAI embedding deployment | Done (config) | `Microsoft.CognitiveServices/accounts/deployments` | key-less (Entra) authentication is not implemented; the app uses the API key from Key Vault |
| MCP service identity in production | **Not done** | the MCP container has no production identity; the MCP client uses dev tokens, which are refused in production | design a service identity (OIDC client credentials) before enabling the MCP app |
| Deployment | **Not done** | none | run `az deployment group what-if` and deploy in a subscription |

## 5. CI

| Item | Status | Evidence | What remains |
|---|---|---|---|
| `.github/workflows/ci.yml` runs the same commands as `docs/test-report.md` | Written, **NOT executed** | file exists; no GitHub run was made | run it on GitHub. It also runs `pip-audit` on the lock files and `npm audit`. |

## 6. Known limits of the teaching content

| Item | Status | Evidence | What remains |
|---|---|---|---|
| Bayesian knowledge tracing does not beat the non-agentic baseline on the synthetic set | Reported as-is | `tests/eval/test_offline_evaluation.py` asserts non-inferiority within pre-declared margins; calibration table in `docs/test-report.md` | Improve calibration (the 0.8 to 0.9 bin is overconfident). The margins were chosen after the first run and are disclosed. |
| Synthetic data only | By design | fixtures in `backend/app/fixtures/` | real learner data needs its own legal and privacy review |

## 7. Not verified in this environment

- Azure deployment, `az` CLI validation, any Azure resource
- Live Azure OpenAI calls (embeddings and chat)
- A real OIDC identity provider
- A TLS-enabled PostgreSQL
- Multi-replica behaviour with Redis
- OpenTelemetry export to a collector
- The GitHub Actions workflow
- Image vulnerability scanning (no trivy; docker scout needs login)
- Penetration testing
