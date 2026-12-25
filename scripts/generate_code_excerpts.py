#!/usr/bin/env python3
"""Generate frontend/src/content/code-excerpts.json from the REAL repository files.

Each excerpt is located by a marker string inside the named file and copied verbatim, so the
Explain the Code page never shows invented code. Re-run after editing the sources:

    python3 scripts/generate_code_excerpts.py

Standard library only. Fails loudly if a marker is missing, so stale excerpts cannot ship silently.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "frontend" / "src" / "content" / "code-excerpts.json"

# (id, group, file, marker, line_count, title, explanation)
EXCERPTS = [
    ("learner-context", "Agents", "backend/app/agents/learner_context_agent.py", "async def run(", 26,
     "Learner Context Agent",
     "Loads only pseudonymous fields and refuses to continue without an active adaptive_practice consent (403). Consent is a gate in code, not in a prompt."),
    ("knowledge-tracing", "Agents", "backend/app/agents/knowledge_tracing_agent.py", "async def apply_attempt(", 40,
     "Knowledge Tracing Agent",
     "Appends a raw EvidenceEvent first, then updates the derived MasteryEstimate with BKT. Raw evidence and derived features stay separate, as the PRD requires."),
    ("content-mapping", "Agents", "backend/app/agents/content_mapping_agent.py", "def map_content(", 22,
     "Content Mapping Agent",
     "A pure function over the skill graph. It maps items to skills, prerequisites and difficulty, and its output contains no answer keys."),
    ("planner", "Agents", "backend/app/agents/intervention_planner_agent.py", "def plan_interventions(", 40,
     "Intervention Planner Agent",
     "Explainable rules in priority order. Unmet prerequisites produce one human-reviewed prerequisite review; thin evidence produces a diagnostic. Every item carries evidence references and confidence."),
    ("coach", "Agents", "backend/app/agents/assessment_coach_agent.py", "def leaks_answer(", 12,
     "Assessment Coach: answer-key leak guard",
     "Model output is untrusted. If it reveals the correct option letter or choice text, the text is replaced with a safe fallback."),
    ("fairness", "Agents", "backend/app/agents/fairness_evaluator_agent.py", "def evaluate(", 20,
     "Fairness and Quality Evaluator",
     "Attaches a verdict and flags. It never auto-applies anything; a needs_human_review verdict routes the recommendation to an instructor."),
    ("orchestrator-graph", "Workflow", "backend/app/workflows/orchestrator.py", "def build_graph(", 30,
     "LangGraph orchestrator",
     "Builds the state graph. Conditional edges stop the run on pause, cancel or failure, and the entry router resumes from the saved checkpoint."),
    ("checkpoint", "Workflow", "backend/app/workflows/orchestrator.py", "async def checkpoint(", 18,
     "Checkpoint in its own transaction",
     "After each agent, state and next_node are committed in a separate session. A crash or timeout therefore resumes from the last completed node."),
    ("approval-execute", "Approval gate", "backend/app/workflows/approvals.py", "async def execute(", 40,
     "Single-use execution with unknown outcome",
     "Only an approved record can execute. It is committed as executing before the side effect. A timeout becomes unknown_outcome and is never retried blindly."),
    ("approval-binding", "Approval gate", "backend/app/workflows/approvals.py", "def payload_hash(", 10,
     "Approval binding hash",
     "A SHA-256 over action, target and parameters. Execution is refused if the stored payload no longer matches the hash it was approved with."),
    ("tool-registry", "Tools and MCP", "backend/app/tools/registry.py", "async def invoke(", 22,
     "Allowlisted tool invocation",
     "The only path for an agent to call a tool. Unknown tools are denied, roles are checked, inputs are validated, and timeouts are enforced."),
    ("mcp-binding", "Tools and MCP", "mcp_server/policy.py", "def verify_approval_binding(", 8,
     "MCP approval-token check",
     "The MCP layer refuses to call execute unless the token equals the approval's hash and the approval is approved, so no side effect happens before the gate."),
    ("mcp-mutation", "Tools and MCP", "mcp_server/tools/mutation_tools.py", "@mcp.tool(name=\"propose_recommendation_override\"", 14,
     "MCP mutation tool: propose only",
     "The mutation tool creates an approval request and returns applied=false. Only the separate execute tool, with a bound token, can change state."),
    ("policy", "Security", "backend/app/core/policy.py", "def decide(self, actor", 12,
     "Policy engine in code",
     "Role matrix with learner self-ownership and default deny for unknown actions. The same decision applies in every route."),
    ("token", "Security", "backend/app/core/security.py", "def verify_token(", 30,
     "Token validation",
     "Checks issuer and audience. The demo dev issuer is refused when APP_ENV=production. OIDC keys are fetched from the JWKS URL."),
    ("tenancy", "Data", "backend/app/db/queries.py", "async def skill_graph(", 10,
     "Tenant-scoped queries",
     "Every repository helper filters by tenant_id. Cross-tenant identifiers are simply not found, which returns 404."),
    ("ingest", "Ingestion", "backend/app/ingestion/pipeline.py", "async def ingest(", 36,
     "Ingestion pipeline",
     "Dedupes by content hash, chunks with LangChain's RecursiveCharacterTextSplitter, scans for injection markers, embeds, and writes chunks with vectors to pgvector."),
    ("search", "Ingestion", "backend/app/ingestion/pipeline.py", "async def search(", 22,
     "pgvector cosine search",
     "Orders chunks by cosine distance inside the tenant boundary. Results are returned as untrusted text."),
    ("bkt", "Domain", "backend/app/domain/bkt.py", "def update_mastery(", 14,
     "BKT update step",
     "The standard Bayesian Knowledge Tracing posterior and learning transition. The four parameters are explicit and versioned as bkt-v1."),
    ("attempt-route", "API", "backend/app/api/attempts.py", "async def submit_attempt(", 36,
     "Attempt endpoint",
     "Authorizes, checks consent, scores the answer on the server against the protected key, records evidence, updates mastery and replays idempotent retries."),
]

FOLDER_MAP = [
    "backend/app/main.py            FastAPI app, routers, OpenAPI metadata, /metrics",
    "backend/app/core/              config, JWT auth, policy, audit, errors, telemetry, middleware",
    "backend/app/domain/            Pydantic schemas, BKT, state machines, prerequisite graph",
    "backend/app/db/                SQLAlchemy models (pgvector column), tenant-scoped queries",
    "backend/app/agents/            one file per agent (six agents)",
    "backend/app/tools/             allowlisted tool registry and tool groups",
    "backend/app/workflows/         LangGraph orchestrator and the approval gate",
    "backend/app/ingestion/         load, chunk, scan, embed, store",
    "backend/app/embeddings/        hashing embedder (default) and Azure OpenAI adapter",
    "backend/app/llm/               provider-neutral LLMClient and deterministic fake",
    "backend/app/api/               one router per resource",
    "backend/alembic/               migrations (the only schema path)",
    "mcp_server/                    FastMCP server; read_tools.py and mutation_tools.py",
    "frontend/src/                  React + Vite UI; content/ holds the Knowledge Base data",
    "scripts/                       screenshot capture and code-excerpt generation",
    "deploy/azure/                  Bicep for Container Apps, PostgreSQL and Azure OpenAI",
]

REQUEST_FLOW = [
    "1. Browser calls /api/v1/... ; nginx strips /api and forwards to FastAPI.",
    "2. Middleware assigns a correlation id and applies the rate limit.",
    "3. current_actor() validates the JWT (issuer, audience, expiry, role, tenant).",
    "4. authorize() asks the PolicyEngine; a denial is audited in its own transaction.",
    "5. The router validates the body with Pydantic and checks consent where required.",
    "6. Workflows run the LangGraph graph; each agent writes a checkpoint and a step record.",
    "7. Mutations create approvals; execution is single-use and bound to a hash.",
    "8. Every decision and outcome is written to audit_events with redaction.",
]


def extract(rel: str, marker: str, count: int) -> tuple[str, int, int]:
    path = ROOT / rel
    lines = path.read_text(encoding="utf-8").splitlines()
    for idx, line in enumerate(lines):
        if marker in line:
            chunk = lines[idx: idx + count]
            return "\n".join(chunk).rstrip(), idx + 1, idx + len(chunk)
    raise SystemExit(f"marker not found in {rel}: {marker!r}")


def main() -> None:
    items = []
    for eid, group, rel, marker, count, title, explanation in EXCERPTS:
        code, start, end = extract(rel, marker, count)
        items.append({"id": eid, "group": group, "file": rel, "title": title,
                      "explanation": explanation, "lines": [start, end], "code": code})
    payload = {"generated_from": "repository source files (read verbatim)", "folder_map": FOLDER_MAP,
               "request_flow": REQUEST_FLOW, "excerpts": items}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(items)} excerpts to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
