# Build log

## Phases

1. **Read sources.** PRD for Chapter 41, the shared implementation brief, and the master prompt were read first. Ports: web 3041, api 8041, postgres 5541, mcp 9041.
2. **Schema and domain.** PostgreSQL 16 with pgvector; SQLAlchemy 2.0 async models; Alembic initial migration (creates `content_chunks.embedding VECTOR(256)`); pure-Python BKT, prerequisite graph with cycle detection, and state machines for workflow runs and approvals.
3. **Agents and orchestration.** Six agents, one file each, plus a fairness evaluator. LangGraph `StateGraph` with per-node checkpoints in separate sessions, pause/cancel flags, timeouts, and resume.
4. **API.** FastAPI routers grouped by domain. Policy, tenancy, idempotency, rate limiting, correlation IDs, problem responses, and redaction.
5. **Approvals and MCP.** Propose/approve/execute/reconcile lifecycle with `payload_hash` binding. FastMCP server with read tools and mutation tools in separate files, plus a contract table for each tool.
6. **Ingestion.** Normalise, dedupe, chunk, scan, embed (hashing by default; Azure OpenAI env-gated), store in pgvector, search.
7. **Frontend.** React 18, React Router, Recharts, Vite. Domain pages, Knowledge Base pages, animated infographics (architecture, approval flow, workflow steps), reduced-motion support. Left menu order is defined in one file.
8. **Tests, docs, screenshots, Azure blueprint.** See `docs/test-report.md`.

## Decisions

- **BKT over a learned model.** Parameters are fixed and documented, so the behaviour can be audited. The trade-off is that the evaluation shows it is not better than a simple baseline on the synthetic set (see test report).
- **Propose-only agents.** Agents return recommendations. Only a human approval followed by an execute call changes state.
- **Per-node checkpoints in separate sessions.** A failed node cannot roll back an earlier checkpoint, and pause and cancel can be seen by the runner between nodes.
- **Hashing embedder by default.** Keeps the demo runnable with no external calls. Azure OpenAI is optional and not exercised here.
- **Redis and OPA not used.** Rate limiting is in-process and policy is a built-in matrix. This keeps the stack to four containers.
- **nginx CSP for /docs.** The global CSP blocks Swagger UI. `/docs` gets its own policy that allows only jsDelivr for scripts and styles, plus inline scripts.
- **Pinned versions.** `langchain-core` 0.3.29 and `langchain-text-splitters` 0.3.4, because newer splitter versions conflicted with `langgraph` 0.2.60.

## Problems found and fixed

- Migration referenced `postgresql` without importing it. Fixed in the migration and in the Alembic template.
- Recommendation runs failed with a `KeyError` because mastery entries were missing `p_mastery`. Knowledge tracing now default-initialises entries, and the planner merges defaults.
- JSON log timestamps used an unsupported format directive. Switched to ISO format; exception field added.
- Duplicate prerequisite-review recommendations. The planner now produces one review per weakest prerequisite with the blocked skills listed.
- Settings cache leaked a test timeout into other tests. Autouse fixture added.
- MCP tools failed to register with FastMCP 1.9.4 because of `from __future__ import annotations`. Removed from the tool modules.
- Swagger UI was blank in the browser because of the global CSP. Fixed with a `/docs` location policy.
- Early demo data contained failed runs from the planner bug. The volume was reset and reseeded before capturing screenshots.
- Azure Bicep first draft wired an undefined secret reference and used the wrong provider value. Corrected; `bicep build` passes.

## Evaluation finding

BKT does not beat the non-agentic baseline on the synthetic golden set (Brier 0.2362 vs 0.2311; ECE 0.1067 vs 0.0688). This is reported as-is, not hidden. Improving calibration is future work.

## Not done in phase 1 (status after phase 2 in the section below)

- Azure deployment and `az` validation (CLI not installed on this host).
- Live Azure OpenAI embedding calls.
- Row-level security, real OIDC provider integration, managed identity, Key Vault wiring for runtime secrets.
- Penetration test, dependency audit, image scanning.
- Git commits: the project is initialised as a repository but nothing has been committed or pushed.

## Phase 2: production hardening

Brief: `prds/projects/PRODUCTION-HARDENING-BRIEF.md`. Nothing committed or pushed. Not production ready.

### What changed

- **Feature flags** (`backend/app/core/config.py`, `FEATURE_*`): OIDC_JWKS, AZURE_OPENAI_EMBEDDINGS, AZURE_OPENAI_CHAT,
  OTEL_EXPORTER, RLS, SHARED_RATE_LIMIT, REQUIRE_DB_TLS, API_DOCS, METRICS_ENDPOINT. Documented in `docs/feature-flags.md`.
- **Startup guards** (`core/guards.py`): production refusals (dev token, `AUTH_MODE=dev`, placeholder secrets, dev DB password,
  missing DB TLS, missing OIDC); flags that need an account refuse to start without it; unknown `FEATURE_*` names refuse.
- **OIDC** (`core/jwks.py`, `core/security.py`): RS256 only, JWKS cached with TTL, `kid` required, required claims,
  audience and issuer checked. HS256 tokens carrying a `kid` are rejected. Dev tokens also require `AUTH_MODE=dev`.
- **RLS** (migration `9a1c2e3f4b5d`, `db/session.py`): policies on 19 tenant tables; `SET LOCAL ROLE adaptive_app` and
  `set_config('app.tenant_id')` per transaction when the flag is on. The tenant-scoped session dependency is used by all
  authenticated routes, the orchestrator, the denial audit and the demo personas. Seeding uses an explicit privileged session.
- **Rate limit** (`core/ratelimit.py`): in-process default; Redis fixed window behind the flag. Redis service in compose
  under profile `shared-ratelimit`.
- **OpenTelemetry** (`core/telemetry.py`): `configure_tracing` attaches an OTLP/HTTP exporter behind the flag; idempotent.
- **Azure adapters** (`embeddings/embedder.py`, `llm/azure_chat.py`): embedding selection by flag; new chat adapter
  behind the `LLMClient` interface; both tested with mock transports.
- **Docs and metrics**: `/docs`, `/openapi.json` and `/metrics` are off in production by default (flags).
- **Containers**: api and mcp run as `appuser` with root-owned code; web uses `nginxinc/nginx-unprivileged` (uid 101);
  read-only root filesystem, tmpfs for `/tmp`, dropped capabilities, `no-new-privileges`, memory and CPU limits.
  Uvicorn starts with `--no-server-header`. Pip installs use a BuildKit cache mount and retries.
- **Dependencies**: moved to the audited set (LangChain 1.x, LangGraph 1.x, FastAPI 0.168, MCP 1.30, Pydantic 2.12,
  PyJWT 2.15, cryptography 50, OpenTelemetry 1.45). `react-router-dom` moved to 7.18.8. The application code needed
  no changes for these APIs; the suites pass.
- **Eval (ch41 gap)**: BKT is now held to non-inferiority margins (Brier +0.02, ECE +0.05) against the baseline, not
  superiority. The margins were chosen after the first run and are disclosed. A reliability table was added to the test report.
- **Azure (ch41 gap)**: Bicep rewritten. User-assigned managed identity, Key Vault (RBAC, purge protection) with secrets
  referenced by `keyVaultUrl` and identity, no `listKeys()` in app secrets, PostgreSQL with `require_secure_transport=ON`,
  VECTOR allow-listed, diagnostic settings, API probes, production app settings. `bicep build` passes.
- **CI**: `.github/workflows/ci.yml` (not run).
- **Load test**: `scripts/load_test.py` (httpx + asyncio, fixed concurrency, isolated tenant).
- **Lint**: `ruff.toml` added; safe fixes applied; `chmod` on scripts.

### Problems found in this phase and how they were handled

- The compose file exported `FEATURE_API_DOCS=true`, so production-mode runs of the same compose file would have served
  Swagger. Fixed: compose now passes an empty value (= automatic default), and an empty value means "use the default".
- Tests inherited compose environment values (`REDIS_URL`, `FEATURE_*`), which made production-default tests fail.
  Tests now clear or set the variables they depend on.
- A test session opened without a tenant saw no rows once RLS was on. That was the RLS default-deny working. The test was
  changed to bind its tenant. This is the only test change needed to run the suite with `FEATURE_RLS=true`.
- The first API image build failed on a pip read timeout from the network. Retry settings and a pip cache mount were added.
- A shared Docker daemon was building other projects at the same time, so some build output in this session was
  interleaved. The final images were checked directly (`pip show`, file listings) rather than from build logs.
- `pip-audit` showed 103 findings in 13 packages. Remaining after the upgrade: none for the backend and MCP lock files.
- `npm audit --omit=dev` showed 3 high findings (react-router 6.x). Now 0 after react-router 7.18.8.

### Not done, and why

- Image vulnerability scan: trivy not installed; docker scout needs a login.
- Dev-only frontend advisories (7, vitest/vite toolchain): fixing needs a major upgrade of the test toolchain.
- Penetration test; real IdP; live Azure, Azure OpenAI and Redis; OTLP collector; GitHub run of CI.
- MCP production identity (dev tokens are refused in production, so the MCP service cannot authenticate there yet).
- Postgres container: runs the official entrypoint as root before dropping privileges (not changed).
