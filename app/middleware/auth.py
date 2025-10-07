"""Bearer token authentication middleware."""
from __future__ import annotations

import structlog
from fastapi import Request, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.db import AsyncSessionLocal
from app.db.crud import get_api_key_by_value

logger = structlog.get_logger(__name__)

PUBLIC_PATHS = {"/health", "/ready", "/docs", "/openapi.json", "/redoc"}


class AuthMiddleware(BaseHTTPMiddleware):
    """Validates Bearer token on all protected routes."""

    async def dispatch(self, request: Request, call_next):
        # Skip auth for public endpoints
        if request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return _unauthorized("Missing or invalid Authorization header")

        token = auth_header.removeprefix("Bearer ").strip()

        # Check master key
        if token == settings.master_key:
            request.state.api_key = None
            request.state.is_master = True
            return await call_next(request)

        # Check database
        async with AsyncSessionLocal() as session:
            api_key = await get_api_key_by_value(session, token)

        if api_key is None:
            logger.warning("Invalid API key attempt", prefix=token[:12])
            return _unauthorized("Invalid API key")

        if not api_key.is_active:
            return _unauthorized("API key is disabled")

        # Check expiry
        if api_key.expires_at is not None:
            from datetime import datetime, timezone
            if datetime.now(timezone.utc) > api_key.expires_at:
                return _unauthorized("API key has expired")

        request.state.api_key = api_key
        request.state.is_master = False

        logger.debug("Authenticated", key_prefix=api_key.key_prefix, name=api_key.name)
        return await call_next(request)


def _unauthorized(detail: str):
    from fastapi.responses import JSONResponse
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"error": {"message": detail, "type": "authentication_error"}},
        headers={"WWW-Authenticate": "Bearer"},
    )
