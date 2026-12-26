from __future__ import annotations

import asyncio
import math
import time
from collections import deque


class SlidingWindowRateLimiter:
    """Async sliding-window rate limiter keyed by (identity, bucket)."""

    def __init__(self) -> None:
        self._windows: dict[tuple[str, str], deque[float]] = {}
        self._lock = asyncio.Lock()

    async def check(
        self,
        *,
        identity: str,
        bucket: str,
        limit: int,
        window_seconds: int = 60,
    ) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (identity, bucket)

        async with self._lock:
            dq = self._windows.get(key)
            if dq is None:
                dq = deque()
                self._windows[key] = dq

            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= limit:
                retry_after = max(1, math.ceil((dq[0] + window_seconds) - now))
                return False, retry_after

            dq.append(now)
            # Periodic lightweight cleanup of stale buckets to cap memory
            if len(self._windows) > 4096:
                stale = [k for k, v in self._windows.items() if not v or v[-1] <= cutoff]
                for k in stale:
                    self._windows.pop(k, None)
            return True, 0

    async def reset(self) -> None:
        async with self._lock:
            self._windows.clear()
