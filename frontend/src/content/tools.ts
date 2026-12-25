export interface Tool {
  name: string;
  version: string;
  layer: 'Backend' | 'Data' | 'AI / agents' | 'Frontend' | 'Testing' | 'Platform';
  role: string;
  why: string;
  source: string;
}

export const TOOLS: Tool[] = [
  { name: 'Python', version: '3.12 (container image)', layer: 'Backend', role: 'Application runtime', why: 'Typed, async-capable, the common language of the agent ecosystem.', source: 'backend/Dockerfile' },
  { name: 'FastAPI', version: '0.115.5', layer: 'Backend', role: 'REST API and OpenAPI generation', why: 'Pydantic-native validation and a live Swagger UI at /docs.', source: 'backend/requirements.txt' },
  { name: 'Uvicorn', version: '0.32.1', layer: 'Backend', role: 'ASGI server', why: 'Standard server for FastAPI.', source: 'backend/requirements.txt' },
  { name: 'Pydantic', version: '2.10.3', layer: 'Backend', role: 'Typed request, response and agent-output schemas', why: 'Versioned contracts validated at every boundary.', source: 'backend/requirements.txt' },
  { name: 'pydantic-settings', version: '2.6.1', layer: 'Backend', role: 'Environment configuration', why: 'Secrets come from the environment, never from code.', source: 'backend/requirements.txt' },
  { name: 'SQLAlchemy', version: '2.0.36', layer: 'Data', role: 'Async ORM and repositories', why: 'Explicit tenant filters on every query.', source: 'backend/requirements.txt' },
  { name: 'asyncpg', version: '0.30.0', layer: 'Data', role: 'PostgreSQL async driver', why: 'Fast, native protocol driver used by SQLAlchemy async.', source: 'backend/requirements.txt' },
  { name: 'Alembic', version: '1.14.0', layer: 'Data', role: 'Schema migrations', why: 'No ORM auto-create: schema changes are reviewed migrations.', source: 'backend/requirements.txt' },
  { name: 'PostgreSQL', version: '16 (pgvector/pgvector:pg16)', layer: 'Data', role: 'Source of truth for all durable state', why: 'Transactions, constraints, JSONB and pgvector in one engine.', source: 'docker-compose.yml' },
  { name: 'pgvector', version: 'extension via pgvector/pgvector:pg16; Python pgvector 0.3.6', layer: 'Data', role: 'Vector storage and cosine-distance search for ingested content', why: 'Retrieval without a second database.', source: 'db/init/01-extensions.sql' },
  { name: 'PyJWT', version: '2.10.1', layer: 'Backend', role: 'JWT validation (HS256 demo, RS256 OIDC)', why: 'Issuer and audience checked; demo issuer refused in production.', source: 'backend/requirements.txt' },
  { name: 'LangChain core', version: '0.3.29', layer: 'AI / agents', role: 'Document and embedding interfaces', why: 'Standard document type used by the ingestion path.', source: 'backend/requirements.txt' },
  { name: 'LangChain text splitters', version: '0.3.4', layer: 'AI / agents', role: 'RecursiveCharacterTextSplitter for chunking', why: 'Overlap-aware chunks for retrieval.', source: 'backend/requirements.txt' },
  { name: 'LangGraph', version: '0.2.60', layer: 'AI / agents', role: 'Primary workflow graph with conditional edges', why: 'Explicit state, pause/cancel/resume routing, node tracing.', source: 'backend/requirements.txt' },
  { name: 'MCP Python SDK (FastMCP)', version: '1.9.4', layer: 'AI / agents', role: 'MCP server with typed tools and annotations', why: 'Official SDK; tool schemas generated from signatures.', source: 'mcp_server/requirements.txt' },
  { name: 'httpx', version: '0.28.1', layer: 'Backend', role: 'HTTP client (MCP to API, Azure OpenAI adapter)', why: 'Async client with a mock transport for tests.', source: 'backend/requirements.txt' },
  { name: 'Prometheus client', version: '0.21.0', layer: 'Platform', role: 'Counters and histograms at /metrics', why: 'Standard scrape format for workflow and approval metrics.', source: 'backend/requirements.txt' },
  { name: 'OpenTelemetry API and SDK', version: '1.28.2', layer: 'Platform', role: 'Spans around workflow nodes, ingestion and approvals', why: 'Vendor-neutral tracing; exporter intentionally not configured.', source: 'backend/requirements.txt' },
  { name: 'React', version: '18.3.1', layer: 'Frontend', role: 'UI components', why: 'Component model with hooks for workflow state.', source: 'frontend/package.json' },
  { name: 'React Router DOM', version: '6.28.0', layer: 'Frontend', role: 'Client-side routes for menus', why: 'Deep links for every Knowledge Base page.', source: 'frontend/package.json' },
  { name: 'Recharts', version: '2.13.3', layer: 'Frontend', role: 'Mastery bar and trend charts', why: 'Declarative SVG charts with tooltips.', source: 'frontend/package.json' },
  { name: 'Vite', version: '5.4.11', layer: 'Frontend', role: 'Dev server and production bundler', why: 'Fast builds; dev proxy to /api.', source: 'frontend/package.json' },
  { name: 'TypeScript', version: '5.6.3', layer: 'Frontend', role: 'Static types for API and UI', why: 'Catches contract drift at compile time.', source: 'frontend/package.json' },
  { name: 'nginx', version: 'nginx:1.27-alpine (container)', layer: 'Platform', role: 'Serves the built UI and proxies /api, /docs, /openapi.json', why: 'Single public origin for the UI and the API.', source: 'frontend/Dockerfile' },
  { name: 'Docker Compose', version: 'Compose v2 (compose spec)', layer: 'Platform', role: 'Local stack: db, api, mcp, web with health checks', why: 'One command reproduces the system.', source: 'docker-compose.yml' },
  { name: 'pytest', version: '8.3.4', layer: 'Testing', role: 'Backend and MCP test runner', why: 'Fixtures and markers per test layer.', source: 'backend/requirements.txt' },
  { name: 'pytest-asyncio', version: '0.24.0', layer: 'Testing', role: 'Async test support', why: 'Tests the async API and orchestrator directly.', source: 'backend/requirements.txt' },
  { name: 'Vitest', version: '2.1.8', layer: 'Testing', role: 'Frontend unit and component tests', why: 'Vite-native test runner.', source: 'frontend/package.json' },
  { name: 'Testing Library', version: '@testing-library/react 16.1.0', layer: 'Testing', role: 'Behaviour-focused component tests', why: 'Tests what the user sees.', source: 'frontend/package.json' },
  { name: 'Playwright (Python)', version: 'see scripts/requirements-screenshots.txt', layer: 'Testing', role: 'Drives the running app to capture screenshots', why: 'Screenshots come from the working stack, not mocks.', source: 'scripts/capture_screenshots.py' },
  { name: 'Azure Container Apps, PostgreSQL Flexible Server, Azure OpenAI', version: 'Bicep (not deployed)', layer: 'Platform', role: 'Target cloud topology and embedding deployment', why: 'Declared as code in deploy/azure; validation pending a CLI run.', source: 'deploy/azure/main.bicep' },
];
