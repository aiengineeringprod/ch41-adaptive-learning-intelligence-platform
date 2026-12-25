export const ABOUT = {
  purpose:
    'A learner-centred adaptive practice system. It separates measured evidence from model inference, proposes explainable next steps, and never changes grades, certification results or eligibility on its own.',
  chapter: {
    number: 41,
    title: 'Adaptive Learning Intelligence Platform',
    book: 'Mastering Agentic AI Engineering - A Complete Reference (Chapter 41)',
    prd: 'Chapter_41_adaptive-learning-intelligence-platform.md',
  },
  scope: [
    'Pseudonymous learner profiles with consent records (adaptive_practice, progress_dashboard).',
    'Curriculum skill graph with prerequisites, learning objects and assessment items (synthetic fixtures).',
    'Attempt capture, Bayesian Knowledge Tracing mastery with uncertainty and 95% intervals.',
    'LangGraph primary workflow: context, tracing, mapping, planning, coaching, fairness, persistence.',
    'Instructor override behind a four-eyes approval gate with single-use execution and reconciliation.',
    'Ingestion of study documents into pgvector with injection flags and tenant-scoped search.',
    'MCP server with read tools and approval-gated mutation tools.',
    'Class insights with cohort suppression, controlled experiments, audit trail, export and deletion.',
  ],
  nonGoals: [
    'No autonomous grading, certification or eligibility decisions.',
    'No live learner, school, identity or model-provider systems are contacted in the demo.',
    'No real student data, no real credentials, no biometric or health inference.',
    'No Kafka, Kubernetes or multiple microservices: a modular monolith plus one MCP process.',
  ],
  productionReadiness: {
    ready: [
      'Unit, integration (real PostgreSQL + pgvector), contract, security, failure and evaluation tests run in containers.',
      'Migrations via Alembic; UUID ids, UTC timestamps, tenant-scoped repositories.',
      'Health checks for every container; JSON logs with redaction; Prometheus metrics at /metrics.',
    ],
    notReady: [
      'No load, soak or penetration test has been run. Latency and cost numbers are not claimed.',
      'Dev-token issuer is a demo only; production needs a real OIDC provider and key rotation.',
      'Azure Bicep was not deployed and `az bicep build` was not available in the build environment.',
      'No row-level security policies in PostgreSQL yet; isolation is enforced in repositories and tests.',
      'OpenTelemetry spans are created but no exporter is configured. Fairness and calibration are offline reports.',
      'Embeddings default to a deterministic local hashing model; the Azure OpenAI adapter is untested against a live endpoint.',
    ],
  },
};
