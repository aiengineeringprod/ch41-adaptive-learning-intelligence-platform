"""FastAPI application: routers, OpenAPI metadata, middleware, problem responses, /metrics.

Swagger UI: /docs   ReDoc: /redoc   OpenAPI document: /openapi.json
(the three are disabled when FEATURE_API_DOCS is off; the default is off in production)
"""

from __future__ import annotations

import os

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.api import (
    approvals,
    attempts,
    audit,
    curriculum,
    demo,
    ingestion,
    instructors,
    learners,
    system,
    workflows,
)
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.guards import validate_settings
from app.core.middleware import CorrelationAndRateLimitMiddleware
from app.core.ratelimit import build_store
from app.core.telemetry import configure_logging, configure_tracing

DESCRIPTION = """
Adaptive Learning Intelligence Platform (Chapter 41 companion).

Learner-centred adaptive practice with **separated** evidence, derived mastery (BKT with uncertainty),
explainable advisory interventions, instructor override behind a **four-eyes approval gate**, and an
ingestion pipeline into pgvector.

**Auth:** `Authorization: Bearer <token>`. Demo tokens come from `POST /v1/auth/dev-token`
(refused when `APP_ENV=production`). **Errors** use `application/problem+json` with a `correlation_id`.
**Idempotency:** send `Idempotency-Key` on attempts and recommendation runs.
"""

TAGS = [
    {"name": "system", "description": "Dev token, health"},
    {"name": "learners", "description": "Pseudonymous learners, consent, export and deletion"},
    {"name": "curriculum", "description": "Skill graph, learning objects and items (no answer keys returned)"},
    {"name": "attempts", "description": "Evidence capture and mastery"},
    {"name": "workflows", "description": "LangGraph orchestrator runs, feedback and overrides"},
    {"name": "approvals", "description": "Approval gate for consequential mutations"},
    {"name": "instructors", "description": "Class insights (pseudonymous aggregates)"},
    {"name": "experiments", "description": "Controlled experiments with deterministic assignment"},
    {"name": "audit", "description": "Audit trail"},
    {"name": "ingestion", "description": "Document ingestion into pgvector"},
    {"name": "content", "description": "Tenant-scoped content search"},
    {"name": "demo", "description": "Demo personas (disabled in production)"},
]


def create_app() -> FastAPI:
    settings = get_settings()
    validate_settings(settings, dict(os.environ))  # refuses to start on unsafe or incomplete configuration
    configure_logging()
    if settings.feature_otel_exporter:
        configure_tracing(settings.otel_exporter_otlp_endpoint)
    docs = settings.docs_enabled
    app = FastAPI(
        title="Adaptive Learning Intelligence Platform API",
        version="0.1.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        license_info={"name": "Educational companion code, not for production use"},
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    store = build_store(settings.redis_url, settings.feature_shared_rate_limit)
    app.add_middleware(CorrelationAndRateLimitMiddleware, store=store)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3041", "http://127.0.0.1:3041"],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Correlation-ID"],
        expose_headers=["X-Correlation-ID", "Idempotent-Replayed"],
    )
    install_error_handlers(app)
    for router in (system.router, learners.router, curriculum.router, attempts.router, workflows.router,
                   approvals.router, instructors.router, audit.router, ingestion.router, demo.router):
        app.include_router(router)

    if settings.metrics_enabled:
        @app.get("/metrics", include_in_schema=False)
        async def metrics() -> Response:
            return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.state.settings = settings
    return app


app = create_app()
