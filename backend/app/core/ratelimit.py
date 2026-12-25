"""Rate-limit stores.

InProcessRateLimitStore (default): sliding window per process. Correct for one API replica only.
RedisRateLimitStore (FEATURE_SHARED_RATE_LIMIT=true): fixed window shared by all replicas through
REDIS_URL. Redis is used only for this counter; PostgreSQL stays the source of truth for data.
"""

from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from typing import Any, Protocol


class RateLimitStore(Protocol):
    async def allow(self, key: str, limit: int, window_s: float) -> bool: ...


class InProcessRateLimitStore:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def allow(self, key: str, limit: int, window_s: float) -> bool:
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > window_s:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


class RedisRateLimitStore:
    """Fixed window: INCR on a window-scoped key, EXPIRE set on first hit. Works across replicas."""

    def __init__(self, client: Any, prefix: str = "rl") -> None:
        self._client = client
        self._prefix = prefix

    async def allow(self, key: str, limit: int, window_s: float) -> bool:
        window = math.floor(time.time() / window_s)
        redis_key = f"{self._prefix}:{key}:{window}"
        count = await self._client.incr(redis_key)
        if count == 1:
            await self._client.expire(redis_key, math.ceil(window_s) + 1)
        return count <= limit


def build_store(redis_url: str | None, shared: bool) -> RateLimitStore:
    if not shared:
        return InProcessRateLimitStore()
    import redis.asyncio as redis  # imported only when the flag is on

    return RedisRateLimitStore(redis.from_url(redis_url, socket_timeout=2.0, decode_responses=True))
