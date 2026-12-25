"""Local load test: fixed concurrency (asyncio + httpx) against primary read endpoints and one write path.

Usage (stack running locally):
    python scripts/load_test.py --base-url http://localhost:8041 --concurrency 10 --requests 300

The script uses its own tenant (`load-test` by default), imports the synthetic curriculum into it, and
never writes to the demo tenant. The write path creates one pseudonymous learner per request in that tenant.
Run it against a local stack whose API has RATE_LIMIT_PER_MINUTE raised, or the 429 responses dominate.
Writes JSON to stdout. Measurements are LOCAL, SINGLE-HOST numbers from one Docker Compose stack.
They are not capacity claims.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field

import httpx

DEFAULT_TENANT = "load-test"
CURRICULUM = "backend/app/fixtures/curriculum.json"


@dataclass
class Stats:
    latencies_ms: list[float] = field(default_factory=list)
    ok: int = 0
    rate_limited: int = 0
    errors: int = 0
    status_counts: dict[str, int] = field(default_factory=dict)

    def record(self, status: int | None, elapsed_ms: float) -> None:
        self.latencies_ms.append(elapsed_ms)
        key = str(status) if status is not None else "exception"
        self.status_counts[key] = self.status_counts.get(key, 0) + 1
        if status is not None and 200 <= status < 300:
            self.ok += 1
        elif status == 429:
            self.rate_limited += 1
        else:
            self.errors += 1

    def summary(self) -> dict:
        xs = sorted(self.latencies_ms)
        n = len(xs)

        def pct(p: float) -> float:
            return round(xs[min(n - 1, round(p * (n - 1)))], 2) if n else 0.0

        total = self.ok + self.rate_limited + self.errors
        return {
            "requests": total,
            "ok": self.ok,
            "rate_limited_429": self.rate_limited,
            "errors_non_2xx_or_exception": self.errors,
            "error_rate": round(self.errors / total, 4) if total else 0.0,
            "p50_ms": pct(0.50),
            "p95_ms": pct(0.95),
            "p99_ms": pct(0.99),
            "status_counts": self.status_counts,
        }


async def _token(client: httpx.AsyncClient, base: str, tenant: str, role: str) -> str:
    resp = await client.post(f"{base}/v1/auth/dev-token", json={
        "subject": f"load-test-{role}", "tenant_id": tenant, "role": role})
    resp.raise_for_status()
    return resp.json()["access_token"]


def _curriculum_payload(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:  # sync, before the event loop starts
        raw = json.load(fh)
    return {"skills": raw["skills"], "learning_objects": raw["learning_objects"], "items": raw["items"]}


async def _import_curriculum(client: httpx.AsyncClient, base: str, token: str, body: dict) -> None:
    resp = await client.post(f"{base}/v1/curriculum/import", json=body,
                             headers={"Authorization": f"Bearer {token}"})
    resp.raise_for_status()


async def _one(client: httpx.AsyncClient, base: str, tokens: dict[str, str], kind: str, stats: Stats) -> None:
    headers = {"Authorization": f"Bearer {tokens['admin' if kind == 'audit' else 'instructor']}"}
    started = time.perf_counter()
    try:
        if kind == "write":
            body = {"pseudonym": f"load-{uuid.uuid4().hex[:12]}", "class_id": "class-load", "age_band": "18_plus"}
            resp = await client.post(f"{base}/v1/learners", json=body, headers=headers)
        elif kind == "skills":
            resp = await client.get(f"{base}/v1/curriculum/skills", headers=headers)
        elif kind == "items":
            resp = await client.get(f"{base}/v1/curriculum/items", headers=headers)
        else:
            resp = await client.get(f"{base}/v1/audit-events", params={"limit": 20}, headers=headers)
        stats.record(resp.status_code, (time.perf_counter() - started) * 1000)
    except httpx.HTTPError:
        stats.record(None, (time.perf_counter() - started) * 1000)


async def run(base: str, concurrency: int, total: int, mix: list[str], tenant: str, curriculum: dict) -> dict:
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    per_kind: dict[str, Stats] = {k: Stats() for k in set(mix)}
    async with httpx.AsyncClient(timeout=15.0, limits=limits) as client:
        tokens = {role: await _token(client, base, tenant, role) for role in ("instructor", "admin")}
        await _import_curriculum(client, base, tokens["instructor"], curriculum)
        queue: asyncio.Queue[str] = asyncio.Queue()
        for i in range(total):
            queue.put_nowait(mix[i % len(mix)])

        async def worker() -> None:
            while True:
                try:
                    kind = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                await _one(client, base, tokens, kind, per_kind[kind])

        started = time.perf_counter()
        await asyncio.gather(*(worker() for _ in range(concurrency)))
        wall = time.perf_counter() - started
    per = {k: v.summary() for k, v in per_kind.items()}
    combined = Stats()
    for v in per_kind.values():
        combined.latencies_ms += v.latencies_ms
        combined.ok += v.ok
        combined.rate_limited += v.rate_limited
        combined.errors += v.errors
        for code, n in v.status_counts.items():
            combined.status_counts[code] = combined.status_counts.get(code, 0) + n
    return {
        "scope": "local single-host measurement, Docker Compose, not a capacity claim",
        "base_url": base,
        "tenant": tenant,
        "concurrency": concurrency,
        "requests": total,
        "wall_seconds": round(wall, 2),
        "throughput_rps": round(total / wall, 2) if wall else 0.0,
        "overall": combined.summary(),
        "per_endpoint": per,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://localhost:8041")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--requests", type=int, default=300)
    parser.add_argument("--tenant", default=DEFAULT_TENANT)
    parser.add_argument("--curriculum", default=CURRICULUM, help="path to the synthetic curriculum JSON")
    parser.add_argument("--mix", default="skills,items,audit,write",
                        help="comma-separated: skills,items,audit,write (cycled)")
    args = parser.parse_args()
    mix = [m.strip() for m in args.mix.split(",") if m.strip()]
    payload = _curriculum_payload(args.curriculum)
    result = asyncio.run(run(args.base_url.rstrip("/"), args.concurrency, args.requests, mix, args.tenant, payload))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
