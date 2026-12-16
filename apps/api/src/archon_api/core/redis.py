"""Async Redis client factory and readiness probe helper."""

from __future__ import annotations

import asyncio
import time
from typing import Any, cast

import redis.asyncio as aioredis

from archon_api.core.config import Settings


def create_redis_client(settings: Settings) -> aioredis.Redis:
    """Create an async Redis client with explicit connect and socket timeouts."""
    client: Any = aioredis.from_url(  # type: ignore[no-untyped-call]
        settings.redis_url.get_secret_value(),
        socket_timeout=settings.redis_socket_timeout_s,
        socket_connect_timeout=settings.redis_socket_timeout_s,
        decode_responses=True,
    )
    return cast(aioredis.Redis, client)


async def check_redis_ready(client: aioredis.Redis, *, timeout_s: float) -> tuple[bool, float, str | None]:
    """Ping Redis with an explicit timeout. Returns (ok, latency_ms, error_summary)."""
    started = time.perf_counter()
    try:
        pong: Any = await asyncio.wait_for(client.ping(), timeout=timeout_s)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        if pong is True or pong == "PONG":
            return True, latency_ms, None
        return False, latency_ms, "unexpected_ping_response"
    except TimeoutError:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return False, latency_ms, "timeout"
    except (aioredis.RedisError, OSError):
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return False, latency_ms, "connection_error"
