"""Simple in-memory token-bucket rate limiter.

Good enough for a single-instance deployment. If you scale horizontally,
swap the storage for Redis (the public API is unchanged).
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from dataclasses import dataclass

from fastapi import HTTPException, Request, status

logger = logging.getLogger(__name__)


@dataclass
class _Bucket:
    tokens: float
    last_refill: float


class RateLimiter:
    def __init__(self, *, rate_per_minute: int, burst: int | None = None) -> None:
        self.rate_per_second = rate_per_minute / 60.0
        self.capacity = float(burst or rate_per_minute)
        self._buckets: dict[str, _Bucket] = defaultdict(
            lambda: _Bucket(tokens=self.capacity, last_refill=time.monotonic())
        )
        self._lock = asyncio.Lock()

    async def hit(self, key: str) -> bool:
        async with self._lock:
            bucket = self._buckets[key]
            now = time.monotonic()
            elapsed = now - bucket.last_refill
            bucket.tokens = min(
                self.capacity, bucket.tokens + elapsed * self.rate_per_second
            )
            bucket.last_refill = now
            if bucket.tokens < 1.0:
                return False
            bucket.tokens -= 1.0
            return True


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def limit_dependency(limiter: RateLimiter, *, scope: str):
    """Build a FastAPI dependency enforcing ``limiter`` per (scope, IP)."""

    async def dep(request: Request) -> None:
        key = f"{scope}:{_client_ip(request)}"
        if not await limiter.hit(key):
            logger.warning("rate limit hit: %s", key)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests, please slow down",
            )

    return dep


login_limiter = RateLimiter(rate_per_minute=10, burst=5)
global_limiter = RateLimiter(rate_per_minute=300, burst=60)
