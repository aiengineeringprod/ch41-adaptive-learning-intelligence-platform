# Architecture

Adaptive Learning Intelligence Platform (Chapter 41 companion). Synthetic demo data only.

## Container topology

```mermaid
flowchart LR
  user([Instructor / Learner / Admin]) --> web[web: React + Vite build served by nginx :3041]
  web -- "/api/*" --> api[api: FastAPI + LangGraph :8041]
  web -- "/docs, /openapi.json" --> api
  mcp[mcp: FastMCP streamable-http :9041] -- "HTTP with bearer token" --> api
  agent([MCP client / agent]) --> mcp
  api --> db[(PostgreSQL 16 + pgvector :5541)]
  api -. "optional, env-gated" .-> aoai[(Azure OpenAI text-embedding-3-small)]
```

Default embeddings are a local deterministic hashing embedder (dimension 256). Azure OpenAI is used only when `FEATURE_AZURE_OPENAI_EMBEDDINGS=true` (with `EMBEDDING_PROVIDER=azure_openai`); it is tested with mock transports only.

## Primary workflow (LangGraph)

```mermaid
flowchart LR
  A[learner_context] --> B[knowledge_tracing]
  B --> C[content_mapping]
  C --> D[intervention_planner]
  D --> E[assessment_coach]
  E --> F[fairness_evaluator]
  F --> G[persist]
```

- Each node writes a checkpoint in its own database session, so a crash or pause resumes from the last completed node.
- Control flags (pause, cancel) are read from the database at each checkpoint.
- The whole run is bounded by `WORKFLOW_TIMEOUT_S`. Timed-out, failed, or paused runs can be resumed; succeeded runs cannot.
- Agents only propose. Recommendations are stored as `proposed`; nothing is applied automatically.

## Approval gate

```mermaid
stateDiagram-v2
  [*] --> proposed
  proposed --> approved: approve (different person, four-eyes)
  proposed --> rejected
  proposed --> expired: TTL
  approved --> executing: execute (single use, payload_hash checked)
  executing --> succeeded
  executing --> failed
  executing --> unknown_outcome: timeout
  unknown_outcome --> succeeded: reconcile reads real state
  unknown_outcome --> failed: reconcile reads real state
```

`payload_hash` is the SHA-256 of canonical JSON for the proposed change. Execution is refused if the hash or status does not match. The MCP server exposes `propose_recommendation_override` (returns `applied: false` and the binding token) and `execute_approved_override` (verifies the token before calling the API).

## Data model (main tables)

```mermaid
erDiagram
  SKILLS ||--o{ SKILL_PREREQUISITES : "has"
  SKILLS ||--o{ LEARNING_OBJECTS : "covers"
  LEARNING_OBJECTS ||--o{ ASSESSMENT_ITEMS : "contains"
  LEARNERS ||--o{ ATTEMPTS : "submits"
  ATTEMPTS ||--o{ EVIDENCE_EVENTS : "produces"
  LEARNERS ||--o{ MASTERY_ESTIMATES : "derived"
  LEARNERS ||--o{ WORKFLOW_RUNS : "runs"
  WORKFLOW_RUNS ||--o{ RECOMMENDATIONS : "proposes"
  RECOMMENDATIONS ||--o{ APPROVALS : "overrides via"
  CONTENT_DOCUMENTS ||--o{ CONTENT_CHUNKS : "splits into"
```

Every row carries `tenant_id`. Cross-tenant identifiers return 404. `content_chunks.embedding` is `VECTOR(256)` with a cosine index. Raw evidence is kept separately from derived mastery, which can be recomputed.

## Knowledge tracing

Bayesian Knowledge Tracing with fixed parameters (`bkt-v1`): p_init 0.20, transit 0.15, slip 0.10, guess 0.25. Uncertainty is `1/sqrt(1+n)`, and the interval is a 95% Wald interval. Cold-start learners get full uncertainty and no confident recommendation.

## Ingestion pipeline

Normalise (NFKC, strip control characters) → SHA-256 dedupe → `RecursiveCharacterTextSplitter` (600 chars, 80 overlap) → prompt-injection pattern scan (flags only, never removes text) → embed → store in pgvector. Search uses cosine distance. Retrieved text is untrusted and delimited with `<untrusted_content>` tags before reaching the coach.

## Cross-cutting controls

- Auth: HS256 dev issuer (`AUTH_MODE=dev` only, refused in production) or RS256 via JWKS when `FEATURE_OIDC_JWKS=true` and `OIDC_JWKS_URL` is set.
- Policy: default-deny role matrix plus learner self-ownership (`app/core/policy.py`). Denials are audited in a separate session.
- Idempotency-Key on attempt submission and recommendation runs. Same key with a different body returns 409.
- Rate limiting, correlation IDs, RFC 9457-style problem responses, log and audit redaction for sensitive keys.
- Observability: JSON logs, Prometheus `/metrics` (off in production by default), OpenTelemetry API and SDK; OTLP export only with `FEATURE_OTEL_EXPORTER=true`.

## Azure (blueprint only)

`deploy/azure/main.bicep` describes Container Apps for api, mcp (internal ingress) and web, with a user-assigned managed identity that reads secrets from Key Vault (`keyVaultUrl` references, no `listKeys()` in app secrets); PostgreSQL Flexible Server 16 with `azure.extensions = VECTOR` and `require_secure_transport = ON`; Azure OpenAI with a `text-embedding-3-small` deployment; and diagnostic settings to Log Analytics. It validates with `bicep build` and has not been deployed.
