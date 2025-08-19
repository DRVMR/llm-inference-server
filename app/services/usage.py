"""Usage tracking service."""
from __future__ import annotations

from typing import Optional

import structlog

from app.db import AsyncSessionLocal
from app.db.crud import log_usage

logger = structlog.get_logger(__name__)


class UsageTracker:
    """Tracks token usage per API key."""

    async def record(
        self,
        api_key_id: int,
        api_key_prefix: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        response_time_ms: Optional[int] = None,
        streaming: bool = False,
        error: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> None:
        """Record a completed request to the database."""
        try:
            async with AsyncSessionLocal() as session:
                await log_usage(
                    session=session,
                    api_key_id=api_key_id,
                    api_key_prefix=api_key_prefix,
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    response_time_ms=response_time_ms,
                    streaming=streaming,
                    error=error,
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
                await session.commit()
        except Exception as e:
            logger.error("Failed to record usage", error=str(e))
