# API reference

The API is documented in three places that come from the same FastAPI application:

- Swagger UI: `http://localhost:3041/docs` (served by the web container; the API container serves it at `:8041/docs`).
- OpenAPI document: `http://localhost:3041/openapi.json`, also saved as [`openapi.json`](openapi.json).
- In the app: the **API Reference** page under Knowledge Base.

The contract is enforced by `backend/tests/contract/test_openapi_contract.py`, which compares every operation (method, path, operationId, response codes) with `backend/tests/contract/openapi_contract.json`. Regenerate both with `scripts/export_openapi.py` only after a deliberate API change.

Conventions: all responses are JSON. Errors use problem+json (`code`, `detail`, `correlation_id`). Mutating endpoints that create work accept `Idempotency-Key`. Replays return `Idempotent-Replayed: true`. Responses never include answer keys or raw tokens.

## Operations (35)

| Tag | Method | Path | Summary |
|---|---|---|---|
| approvals | GET | `/v1/approvals` | List approvals |
| approvals | GET | `/v1/approvals/{approval_id}` | Get an approval (state, binding, outcome) |
| approvals | POST | `/v1/approvals/{approval_id}/approve` | Approve (approver must differ from requester) |
| approvals | POST | `/v1/approvals/{approval_id}/execute` | Execute an approved action exactly once; a timeout becomes unknown_outcome |
| approvals | POST | `/v1/approvals/{approval_id}/reconcile` | Resolve unknown_outcome by reading the real target state (never retries blindly) |
| attempts | GET | `/v1/learners/{learner_id}/mastery` | Mastery estimates with uncertainty, interval and unmet prerequisites |
| attempts | POST | `/v1/attempts` | Submit an assessment attempt (evidence capture and BKT mastery update) |
| audit | GET | `/v1/audit-events` | List audit events (newest first) |
| curriculum | GET | `/v1/curriculum/items` | List assessment items WITHOUT answer keys |
| curriculum | GET | `/v1/curriculum/skills` | List skills with prerequisites |
| curriculum | POST | `/v1/curriculum/import` | Import or update the skill graph, learning objects and items (idempotent upsert) |
| demo | GET | `/v1/demo/personas` | Demo personas for sign-in (dev only) |
| ingestion | GET | `/v1/content/search` | Vector search over tenant content (pgvector cosine) |
| ingestion | GET | `/v1/ingestion/documents` | List ingested documents |
| ingestion | POST | `/v1/ingestion/documents` | Ingest a document: load, normalise, dedupe, chunk, scan, embed, store in pgvector |
| instructors | GET | `/v1/experiments` | List experiments with assignments |
| instructors | GET | `/v1/instructors/classes/{class_id}/insights` | Class insights: aggregate mastery per skill; cohorts below MIN_COHORT_SIZE are suppressed |
| instructors | POST | `/v1/experiments` | Create a controlled experiment and assign learners deterministically |
| learners | DELETE | `/v1/learners/{learner_id}` | Delete a learner's data (retention and deletion workflow) |
| learners | GET | `/v1/learners/{learner_id}` | Get a learner profile |
| learners | GET | `/v1/learners/{learner_id}/export` | Export a learner's data (portability) |
| learners | POST | `/v1/learners` | Create a pseudonymous learner profile |
| learners | POST | `/v1/learners/{learner_id}/consents` | Grant consent for a processing purpose |
| learners | POST | `/v1/learners/{learner_id}/consents/{consent_id}/withdraw` | Withdraw consent; future processing stops and derived recommendations are suspended |
| system | GET | `/v1/health` | Liveness and PostgreSQL readiness |
| system | POST | `/v1/auth/dev-token` | DEMO ONLY: issue a dev token from the labelled dev issuer (refused in production) |
| workflows | GET | `/v1/learners/{learner_id}/recommendations` | List a learner's recommendations (newest first) |
| workflows | GET | `/v1/workflow-runs` | List workflow runs |
| workflows | GET | `/v1/workflow-runs/{run_id}` | Get a workflow run with steps and checkpoint |
| workflows | POST | `/v1/interventions/recommend` | Run the primary workflow: context, mastery, mapping, planning, coaching, fairness |
| workflows | POST | `/v1/recommendations/{rec_id}/feedback` | Learner or instructor feedback (accept, reject, helpful, contest) |
| workflows | POST | `/v1/recommendations/{rec_id}/override` | Instructor override: creates an approval request (nothing is applied yet) |
| workflows | POST | `/v1/workflow-runs/{run_id}/cancel` | Request cancellation at the next checkpoint |
| workflows | POST | `/v1/workflow-runs/{run_id}/pause` | Request a pause at the next checkpoint |
| workflows | POST | `/v1/workflow-runs/{run_id}/resume` | Resume from the last checkpoint (paused, failed or timed_out runs only) |
