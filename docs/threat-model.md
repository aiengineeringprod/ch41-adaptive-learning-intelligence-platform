# Threat model (STRIDE)

Scope: the four containers in `docker-compose.yml` (web, api, mcp, db) and the ingestion and agent paths. Data is synthetic. This is a teaching and demo system; it is not production-ready and has not been penetration tested.

## Assets

- Learner evidence (attempts, mastery estimates): pseudonymous learner IDs, no names or emails are required.
- Assessment answer keys: must never reach a learner or an LLM prompt.
- Approval records and binding hashes: must not allow unapproved execution.
- Tenant data: one institution must not read another's data.

## Trust boundaries

1. Browser to nginx (web) to API.
2. MCP client (agent) to MCP server, then to API with a bearer token.
3. API to PostgreSQL and to optional Azure OpenAI.
4. Ingested document content (untrusted) to the vector index and then to the coach prompt.

## Threats and controls

| STRIDE | Threat | Control | Where | Verified by |
|---|---|---|---|---|
| Spoofing | Forged identity | JWT verification (HS256 demo issuer; RS256 via JWKS when configured); dev issuer refused when `APP_ENV=production` | `backend/app/core/security.py`, `config.py` | `tests/security/test_security.py` |
| Spoofing | Agent impersonates an approver | Four-eyes rule: approver must differ from requester (403) | `app/workflows/approvals.py` | `tests/security/`, `tests/integration/` |
| Tampering | Approved change altered after approval | `payload_hash` (SHA-256 of canonical JSON) checked at execute; single use | `approvals.py`, MCP `policy.py` | `mcp_server/tests/test_mcp_approval_gate.py` |
| Tampering | Ingested text tries to change agent behaviour (prompt injection) | Injection pattern scan (flag only); text delimited as `<untrusted_content>`; coach blocks answer-key leaks | `app/ingestion/pipeline.py`, `app/agents/assessment_coach_agent.py` | `tests/unit/test_agents.py`, ingestion fixture with an injection case |
| Repudiation | Actions without a trail | Audit events for all mutations and policy denials, written in a separate session so denials survive rollback | `app/core/audit.py`, `app/core/policy.py` | `tests/security/`, `tests/integration/` |
| Information disclosure | Answer keys returned to learners | Item listing omits keys; coach refuses responses that leak the key | `app/api/curriculum.py`, coach | `tests/security/`, `tests/unit/test_agents.py` |
| Information disclosure | Secrets or PII in logs | Key-based redaction (token, email, answer_key, health fields) in logs and audit | `app/core/telemetry.py` | `tests/security/` |
| Information disclosure | Small cohorts reveal individuals in instructor insights | Suppression below `MIN_COHORT_SIZE` (5) | `app/api/instructors.py` | `tests/security/`, `tests/unit/` |
| Information disclosure | Cross-tenant reads | `tenant_id` on every row; cross-tenant returns 404 | `app/db/queries.py`, API layer | `tests/security/` |
| Denial of service | Request floods | Sliding-window rate limit (429); workflow and execute timeouts; approval TTL | `app/core/middleware.py`, `config.py` | `tests/failure/` |
| Denial of service | Hung external call | `asyncio` timeouts map to `tool_timeout` or `unknown_outcome` | `app/workflows/orchestrator.py`, `approvals.py` | `tests/failure/test_failure_injection.py` |
| Elevation of privilege | Learner reads another learner | Default-deny policy plus learner self-ownership | `app/core/policy.py` | `tests/security/`, MCP contract tests |
| Elevation of privilege | Agent executes a mutation directly | MCP exposes only propose and execute-with-token; reads are annotated read-only; no tool bypasses the API gate | `mcp_server/tools/` | `mcp_server/tests/test_mcp_contracts.py` |

## Known gaps (not mitigated in this build)

- Tenant isolation is enforced in application queries. With `FEATURE_RLS=true` PostgreSQL row-level security also applies, through the `adaptive_app` role; with the flag off (default) only application queries enforce it.
- The demo dev-token issuer and demo personas are intentionally available in `demo` mode. A real deployment needs an external OIDC provider and `APP_ENV=production`.
- The MCP service in demo mode mints a dev token for its own identity. Production needs `MCP_BEARER_TOKEN` with a managed identity.
- The Azure blueprint references the database URL, JWT secret and Azure OpenAI key from Key Vault through the apps' managed identity. The secret values must be created by an operator; they are not in the template. The blueprint has not been deployed, so the Key Vault wiring is validated only by `bicep build`.
- Prompt-injection scanning is pattern-based and can be bypassed. It is a flag, not a guarantee.
- No OPA: policy is a built-in matrix. Redis is optional: `FEATURE_SHARED_RATE_LIMIT` with the `shared-ratelimit` compose profile; the default is in-process rate limiting.
- OpenTelemetry exports spans only when `FEATURE_OTEL_EXPORTER=true` (tested with an in-memory exporter; no collector was run). Metrics are Prometheus-compatible; there is no alerting.
- No penetration test, dependency audit, or container image scan has been run.
