# Adaptive Learning Intelligence Platform

A companion project for Chapter 41. It shows an adaptive-learning workflow built from agents, with a human approval gate for every change. All data is synthetic. This is a demo and teaching system. **It is not production ready.** See [docs/production-readiness.md](docs/production-readiness.md) for what is done, what is behind a flag, and what cannot be verified here.

## What it does

- Tracks learner mastery with Bayesian Knowledge Tracing, including uncertainty.
- Runs a LangGraph workflow (context, knowledge tracing, content mapping, planning, coaching, fairness) with checkpoints, pause, cancel, and resume.
- Proposes recommendations. Instructor overrides become approval requests that a different person must approve before a single execution.
- Ingests course content into PostgreSQL with pgvector and searches it.
- Exposes the same capabilities to agents through an MCP server, with read tools and approval-gated mutation tools.

## Quick start (Docker Compose)

```bash
cp .env.example .env          # demo defaults only; never commit .env
docker compose up -d --build  # db, api, mcp, web; wait for all four to be healthy
docker compose ps
```

| Service | URL |
|---|---|
| Web app | http://localhost:3041 |
| Swagger UI | http://localhost:3041/docs (also http://localhost:8041/docs) |
| API (direct) | http://localhost:8041/v1/health |
| MCP (streamable HTTP) | http://localhost:9041/mcp (health: `/healthz`) |

Sign in with a demo persona on the first screen. Dev tokens are refused when `APP_ENV=production`.

## Configuration

See [`.env.example`](.env.example) for every variable. Key settings: `APP_ENV`, `AUTH_MODE`, `WORKFLOW_TIMEOUT_S`, `APPROVAL_TTL_MINUTES`, `MIN_COHORT_SIZE`, `RATE_LIMIT_PER_MINUTE`.

### Feature flags

Capabilities that are disabled, simulated, or need an external account are behind `FEATURE_<NAME>` flags. All default OFF except the API docs and metrics endpoints (on outside production). Unknown or malformed flags, and flags without their required configuration, stop the API from starting.

| Flag | What it does | Default |
|---|---|---|
| `FEATURE_OIDC_JWKS` | Validates RS256 JWTs against a JWKS URL | off |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | Azure OpenAI embeddings for ingestion and search | off |
| `FEATURE_AZURE_OPENAI_CHAT` | Azure OpenAI chat for formative hints | off |
| `FEATURE_OTEL_EXPORTER` | OTLP trace export | off |
| `FEATURE_RLS` | PostgreSQL row-level security per tenant | off |
| `FEATURE_SHARED_RATE_LIMIT` | Redis-backed rate limit for several replicas (`--profile shared-ratelimit`) | off |
| `FEATURE_REQUIRE_DB_TLS` | Requires TLS in `DATABASE_URL` | off (on in production) |
| `FEATURE_API_DOCS` / `FEATURE_METRICS_ENDPOINT` | Swagger and `/metrics` | on outside production |

Each flag's default, what it requires, and what is still unverified when it is on are in [docs/feature-flags.md](docs/feature-flags.md).

Production (`APP_ENV=production`) refuses to start unless the dev token is off, `AUTH_MODE=oidc`, OIDC is on, the JWT secret is strong, the database password is not the development one, and DB TLS is required.

## Screenshots

Captured from the running stack (`docs/screenshots/`).

| Dashboard | Primary workflow |
|---|---|
| ![Dashboard](docs/screenshots/01-dashboard.png) | ![Primary workflow](docs/screenshots/02-primary-workflow.png) |
| **Approval gate** | **Audit** |
| ![Approval gate](docs/screenshots/03-approval-gate.png) | ![Audit](docs/screenshots/04-audit.png) |
| **Term glossary** | **Tools & Frameworks** |
| ![Glossary](docs/screenshots/05-glossary.png) | ![Tools](docs/screenshots/06-tools-frameworks.png) |
| **Explain the Code** | **API Reference** |
| ![Explain the code](docs/screenshots/07-explain-code.png) | ![API reference](docs/screenshots/08-api-reference.png) |
| **Check My Understanding** | **Swagger UI** |
| ![Check my understanding](docs/screenshots/09-check-understanding.png) | ![Swagger](docs/screenshots/10-swagger.png) |

Recapture after a run with `pip install -r scripts/requirements-screenshots.txt && python -m playwright install chromium && python scripts/capture_screenshots.py`.

## Documentation

- [Architecture (Mermaid)](docs/architecture.md)
- [API reference](docs/api.md) and [OpenAPI document](docs/openapi.json)
- [Feature flags](docs/feature-flags.md)
- [Production readiness checklist](docs/production-readiness.md)
- [Threat model (STRIDE)](docs/threat-model.md)
- [Test report](docs/test-report.md)
- [Build log](docs/build-log.md)
- Azure blueprint: [`deploy/azure/main.bicep`](deploy/azure/main.bicep) (validated with `bicep build`, not deployed; managed identity and Key Vault references)
- CI: [`.github/workflows/ci.yml`](.github/workflows/ci.yml) (written, not yet run on GitHub)

## Running tests

Run inside the stack. These are the commands and counts from [docs/test-report.md](docs/test-report.md).

```bash
docker compose run --rm api pytest -q -p no:cacheprovider                              # 153 passed
docker compose run --rm -e FEATURE_RLS=true api pytest -q -p no:cacheprovider          # 153 passed (RLS on)
docker compose run --rm --entrypoint "" mcp sh -c "cd /srv && python -m pytest -q mcp_server/tests"   # 26 passed
cd frontend && npm install && npm test -- --run && npm run typecheck                   # 15 passed
```

Local load test against the running stack (labelled single-host, not a capacity claim):

```bash
python scripts/load_test.py --base-url http://localhost:8041 --concurrency 10 --requests 2000
```

Dependency and lint checks: `pip-audit -r backend/requirements.lock.txt`, `pip-audit -r mcp_server/requirements.lock.txt`, `ruff check backend mcp_server scripts`, `cd frontend && npm audit --omit=dev`.

## Limitations

- No real Azure deployment has been run. The Bicep template has only been compiled. Secrets must be created in Key Vault by an operator.
- Azure OpenAI embeddings and chat were not called live; they are tested with mock transports.
- The OIDC path has not been tested against a real identity provider. The MCP service has no production identity yet.
- Row-level security is enforced at runtime through the `adaptive_app` role; the compose owner is a superuser and bypasses it unless the flag is on.
- The Bayesian model does not beat a simple baseline on the synthetic evaluation set (see the test report, which also gives the calibration table).
- No image vulnerability scan was run (trivy is not installed; docker scout needs a login). Seven dev-only frontend advisories remain (test toolchain, not shipped).
- Not penetration tested. See [docs/threat-model.md](docs/threat-model.md) and [docs/production-readiness.md](docs/production-readiness.md).
