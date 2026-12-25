"""FEATURE_SHARED_RATE_LIMIT: the Redis store shares one counter across replicas. Uses fakeredis (in-memory)."""

import fakeredis
import pytest
from app.core.ratelimit import InProcessRateLimitStore, RedisRateLimitStore, build_store

pytestmark = pytest.mark.flags


async def test_in_process_store_denies_after_limit():
    store = InProcessRateLimitStore()
    results = [await store.allow("tok:a", 3, 60.0) for _ in range(5)]
    assert results == [True, True, True, False, False]
    assert await store.allow("tok:b", 3, 60.0) is True  # keys are independent


async def test_redis_store_denies_after_limit():
    store = RedisRateLimitStore(fakeredis.aioredis.FakeRedis(decode_responses=True))
    results = [await store.allow("tok:a", 2, 60.0) for _ in range(3)]
    assert results == [True, True, False]


async def test_two_replicas_share_one_counter():
    server = fakeredis.FakeServer()
    replica_1 = RedisRateLimitStore(fakeredis.aioredis.FakeRedis(server=server, decode_responses=True))
    replica_2 = RedisRateLimitStore(fakeredis.aioredis.FakeRedis(server=server, decode_responses=True))
    assert await replica_1.allow("ip:1", 2, 60.0) is True
    assert await replica_2.allow("ip:1", 2, 60.0) is True
    assert await replica_1.allow("ip:1", 2, 60.0) is False  # third hit, seen by the other replica's counter
    assert await replica_2.allow("ip:1", 2, 60.0) is False


async def test_redis_key_gets_an_expiry():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    store = RedisRateLimitStore(client)
    await store.allow("ip:9", 10, 60.0)
    keys = [k async for k in client.scan_iter()]
    ttls = [await client.ttl(k) for k in keys]
    assert keys and all(t > 0 for t in ttls)


def test_flag_off_uses_in_process_store():
    assert isinstance(build_store(None, shared=False), InProcessRateLimitStore)


def test_flag_on_builds_redis_store_without_connecting():
    store = build_store("redis://redis.invalid:6379/0", shared=True)
    assert isinstance(store, RedisRateLimitStore)
