from __future__ import annotations

import asyncio
import hashlib
import json
import time
from abc import ABC, abstractmethod
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class CacheStats:
    backend: str
    hits: int
    misses: int
    size: int

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return round(self.hits / total, 4) if total else 0.0


def build_scoped_cache_key(
    *,
    tenant_id: str,
    role: str,
    connection_id: str,
    schema_version: str,
    namespace: str,
    key: str,
) -> str:
    """Build a strictly isolated SHA-256 cache key across tenant, role, connection, and schema."""
    material = json.dumps(
        [tenant_id, role, connection_id, schema_version, namespace, key],
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    digest = hashlib.sha256(material).hexdigest()
    return f"sentinel:{namespace}:{digest}"


class CacheBackend(ABC):
    """Abstract async cache backend with permission-aware scoping."""

    @abstractmethod
    async def get(self, key: str) -> Any | None: ...

    @abstractmethod
    async def set(self, key: str, value: Any, ttl_seconds: int = 120) -> None: ...

    @abstractmethod
    async def delete(self, key: str) -> None: ...

    @abstractmethod
    async def clear(self) -> None: ...

    @abstractmethod
    def stats(self) -> CacheStats: ...


class InMemoryTTLCache(CacheBackend):
    """Async-safe bounded LRU cache with per-entry TTL expiration."""

    def __init__(self, max_size: int = 512) -> None:
        self._max_size = max_size
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = asyncio.Lock()
        self._hits = 0
        self._misses = 0

    async def get(self, key: str) -> Any | None:
        now = time.monotonic()
        async with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                self._misses += 1
                return None
            self._store.move_to_end(key)
            self._hits += 1
            return value

    async def set(self, key: str, value: Any, ttl_seconds: int = 120) -> None:
        if ttl_seconds <= 0:
            return
        expires_at = time.monotonic() + ttl_seconds
        async with self._lock:
            self._store[key] = (expires_at, value)
            self._store.move_to_end(key)
            while len(self._store) > self._max_size:
                self._store.popitem(last=False)

    async def delete(self, key: str) -> None:
        async with self._lock:
            self._store.pop(key, None)

    async def clear(self) -> None:
        async with self._lock:
            self._store.clear()

    def stats(self) -> CacheStats:
        return CacheStats(
            backend="memory",
            hits=self._hits,
            misses=self._misses,
            size=len(self._store),
        )


class RedisCacheBackend(CacheBackend):
    """Optional Redis JSON cache adapter used only when REDIS_URL is configured."""

    def __init__(self, redis_url: str) -> None:
        try:
            import redis.asyncio as aioredis  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "REDIS_URL is configured but the optional 'redis' package is not installed. "
                "Install with: uv pip install '.[redis]'"
            ) from exc
        self._client = aioredis.from_url(redis_url, encoding="utf-8", decode_responses=True)
        self._hits = 0
        self._misses = 0

    async def get(self, key: str) -> Any | None:
        raw = await self._client.get(key)
        if raw is None:
            self._misses += 1
            return None
        self._hits += 1
        return json.loads(raw)

    async def set(self, key: str, value: Any, ttl_seconds: int = 120) -> None:
        if ttl_seconds <= 0:
            return
        await self._client.setex(key, ttl_seconds, json.dumps(value, default=str))

    async def delete(self, key: str) -> None:
        await self._client.delete(key)

    async def clear(self) -> None:
        keys = await self._client.keys("sentinel:*")
        if keys:
            await self._client.delete(*keys)

    def stats(self) -> CacheStats:
        return CacheStats(
            backend="redis",
            hits=self._hits,
            misses=self._misses,
            size=0,
        )


def create_cache_backend(redis_url: str = "", max_size: int = 512) -> CacheBackend:
    if redis_url.strip():
        return RedisCacheBackend(redis_url.strip())
    return InMemoryTTLCache(max_size=max_size)
