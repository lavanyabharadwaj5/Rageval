"""Redis-based caching utilities."""

import json
import hashlib
from typing import Optional

import redis.asyncio as redis

from backend.shared.config.settings import get_settings

settings = get_settings()

_redis_pool: Optional[redis.Redis] = None


async def get_redis() -> redis.Redis:
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_pool


def make_cache_key(prefix: str, **kwargs) -> str:
    raw = json.dumps(kwargs, sort_keys=True, default=str)
    h = hashlib.md5(raw.encode()).hexdigest()[:12]
    return f"rageval:{prefix}:{h}"


async def get_cached(key: str) -> Optional[dict]:
    r = await get_redis()
    data = await r.get(key)
    if data:
        return json.loads(data)
    return None


async def set_cached(key: str, value: dict, ttl: Optional[int] = None):
    r = await get_redis()
    ttl = ttl or settings.cache_ttl_seconds
    await r.set(key, json.dumps(value, default=str), ex=ttl)


async def invalidate_cache(pattern: str):
    r = await get_redis()
    keys = []
    async for key in r.scan_iter(match=pattern):
        keys.append(key)
    if keys:
        await r.delete(*keys)
