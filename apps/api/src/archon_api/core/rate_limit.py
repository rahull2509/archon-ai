"""Rate limiting for sensitive authentication, organization, and invitation endpoints.

Uses Redis atomic ``INCR`` + ``EXPIRE`` per fixed window when Redis is available, with a
bounded in-process fallback so unit tests and transient Redis outages remain protected
without silent failure.
"""

from __future__ import annotations

import logging
import math
import time
from collections import defaultdict, deque
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, status
from redis.asyncio import Redis
from redis.exceptions import RedisError

from archon_api.core.errors import ArchonError

logger = logging.getLogger(__name__)


class RateLimitExceededError(ArchonError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "RATE_LIMIT_EXCEEDED"
    title = "Too Many Requests"


class RateLimiter:
    """Per-key fixed-window rate limiter backed by Redis with local fallback."""

    def __init__(self) -> None:
        self._local_windows: dict[str, deque[float]] = defaultdict(deque)

    async def check(
        self,
        *,
        redis_client: Redis | None,
        bucket: str,
        subject: str,
        limit: int,
        window_seconds: int,
    ) -> None:
        key = f"archon:rl:{bucket}:{subject}"
        if redis_client is not None:
            try:
                count = int(await redis_client.incr(key))
                if count == 1:
                    await redis_client.expire(key, window_seconds)
                if count > limit:
                    ttl = int(await redis_client.ttl(key))
                    retry_after = max(1, ttl if ttl > 0 else window_seconds)
                    raise RateLimitExceededError(
                        "Rate limit exceeded. Please retry later.",
                        headers={"Retry-After": str(retry_after)},
                    )
                return
            except RateLimitExceededError:
                raise
            except (RedisError, OSError):
                logger.warning("rate_limit_redis_fallback", extra={"bucket": bucket})

        # Local sliding-window fallback
        now = time.monotonic()
        cutoff = now - window_seconds
        dq = self._local_windows[key]
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, math.ceil(dq[0] + window_seconds - now))
            raise RateLimitExceededError(
                "Rate limit exceeded. Please retry later.",
                headers={"Retry-After": str(retry_after)},
            )
        dq.append(now)


def rate_limit(
    *, bucket: str, limit: int, window_seconds: int
) -> Callable[[Request], Coroutine[Any, Any, None]]:
    """FastAPI dependency enforcing a rate limit keyed by client IP (or forwarded IP)."""

    async def _enforce(request: Request) -> None:
        limiter: RateLimiter = getattr(request.app.state, "rate_limiter", None) or RateLimiter()
        request.app.state.rate_limiter = limiter
        redis_client: Redis | None = getattr(request.app.state, "redis_client", None)
        client_host = request.client.host if request.client else "unknown"
        await limiter.check(
            redis_client=redis_client,
            bucket=bucket,
            subject=client_host,
            limit=limit,
            window_seconds=window_seconds,
        )

    return _enforce
