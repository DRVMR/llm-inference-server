"""Per-key rate limiting using Redis sliding window."""
from __future__ import annotations

import time

import redis.asyncio as aioredis
import structlog
from fastapi import status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings

logger = structlog.get_logger(__name__)

PUBLIC_PATHS = {"/health", "/ready", "/docs", "/openapi.json", "/redoc"}


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding window rate limiter using Redis."""

    def __init__(self, app, redis_url: str = settings.redis_url):
        super().__init__(app)
        self.redis_url = redis_url
        self._redis: aioredis.Redis | None = None

    async def _get_redis(self) -> aioredis.Redis:
        if self._redis is None:
            self._redis = await aioredis.from_url(self.redis_url, decode_responses=True)
        return self._redis

    async def dispatch(self, request, call_next):
        if request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        api_key = getattr(request.state, "api_key", None)
        if api_key is None:
            # Master key — no rate limiting
            return await call_next(request)

        rpm_limit = api_key.rate_limit_rpm
        key_prefix = api_key.key_prefix

        # Sliding window: count requests in the last 60 seconds
        try:
            redis = await self._get_redis()
            now = time.time()
            window_key = f"rl:{key_prefix}:rpm"
            pipe = redis.pipeline()
            pipe.zremrangebyscore(window_key, 0, now - 60)
            pipe.zadd(window_key, {str(now): now})
            pipe.zcard(window_key)
            pipe.expire(window_key, 120)
            results = await pipe.execute()
            request_count = results[2]

            if request_count > rpm_limit:
                logger.warning(
                    "Rate limit exceeded",
                    key_prefix=key_prefix,
                    count=request_count,
                    limit=rpm_limit,
                )
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={
                        "error": {
                            "message": f"Rate limit exceeded: {rpm_limit} requests/min",
                            "type": "rate_limit_error",
                            "code": "rate_limit_exceeded",
                        }
                    },
                    headers={"Retry-After": "60"},
                )
        except Exception as e:
            # Don't block requests if Redis is down
            logger.error("Rate limit check failed", error=str(e))

        return await call_next(request)
