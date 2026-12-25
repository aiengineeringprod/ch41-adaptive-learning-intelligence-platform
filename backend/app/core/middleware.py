"""Correlation IDs and rate limiting (per bearer token suffix, else per client IP).

The store is injected: InProcessRateLimitStore by default, RedisRateLimitStore behind
FEATURE_SHARED_RATE_LIMIT. Health and metrics probes are never limited.
"""

from __future__ import annotations

import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import get_settings
from app.core.ratelimit import InProcessRateLimitStore, RateLimitStore
from app.core.telemetry import correlation_id_var

UNLIMITED_PATHS = ("/v1/health", "/metrics")


class CorrelationAndRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, window_s: float = 60.0, store: RateLimitStore | None = None):
        super().__init__(app)
        self._window = window_s
        self._store: RateLimitStore = store or InProcessRateLimitStore()

    def _key(self, request: Request) -> str:
        auth = request.headers.get("authorization", "")
        if auth:
            return "tok:" + auth[-16:]
        return "ip:" + (request.client.host if request.client else "unknown")

    async def dispatch(self, request: Request, call_next):
        cid = request.headers.get("x-correlation-id") or str(uuid.uuid4())
        request.state.correlation_id = cid
        token = correlation_id_var.set(cid)
        try:
            if request.url.path not in UNLIMITED_PATHS:
                limit = get_settings().rate_limit_per_minute
                if not await self._store.allow(self._key(request), limit, self._window):
                    return JSONResponse(
                        {
                            "type": "https://adaptive-learning.local/problems/rate_limited",
                            "title": "Too many requests",
                            "status": 429,
                            "code": "rate_limited",
                            "detail": "rate limit exceeded; retry later",
                            "instance": request.url.path,
                            "correlation_id": cid,
                        },
                        status_code=429,
                        headers={"Retry-After": "60", "X-Correlation-ID": cid},
                        media_type="application/problem+json",
                    )
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = cid
            return response
        finally:
            correlation_id_var.reset(token)
