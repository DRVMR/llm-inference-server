"""Database CRUD operations."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import APIKey, UsageLog


def hash_key(api_key: str) -> str:
    """SHA-256 hash an API key for storage."""
    return hashlib.sha256(api_key.encode()).hexdigest()


async def get_api_key_by_value(session: AsyncSession, key: str) -> Optional[APIKey]:
    """Look up an API key by its raw value."""
    key_hash = hash_key(key)
    result = await session.execute(
        select(APIKey).where(APIKey.key_hash == key_hash, APIKey.is_active == True)
    )
    return result.scalar_one_or_none()


async def create_api_key(
    session: AsyncSession,
    raw_key: str,
    name: str,
    rate_limit_rpm: int = 60,
    rate_limit_tpd: int = 100000,
    allowed_models: Optional[str] = None,
    expires_at: Optional[datetime] = None,
) -> APIKey:
    """Create a new API key record."""
    api_key = APIKey(
        key_hash=hash_key(raw_key),
        key_prefix=raw_key[:12],
        name=name,
        rate_limit_rpm=rate_limit_rpm,
        rate_limit_tpd=rate_limit_tpd,
        allowed_models=allowed_models,
        expires_at=expires_at,
    )
    session.add(api_key)
    await session.flush()
    return api_key


async def log_usage(
    session: AsyncSession,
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
) -> UsageLog:
    """Log a completed request."""
    total = prompt_tokens + completion_tokens
    log = UsageLog(
        api_key_id=api_key_id,
        api_key_prefix=api_key_prefix,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total,
        response_time_ms=response_time_ms,
        streaming=streaming,
        error=error,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    session.add(log)

    # Update totals on the API key
    await session.execute(
        update(APIKey)
        .where(APIKey.id == api_key_id)
        .values(
            total_requests=APIKey.total_requests + 1,
            total_tokens=APIKey.total_tokens + total,
        )
    )
    await session.flush()
    return log


async def get_usage_stats(
    session: AsyncSession,
    api_key_id: Optional[int] = None,
    days: int = 30,
) -> dict:
    """Get aggregated usage statistics."""
    from datetime import timedelta
    since = datetime.now(timezone.utc) - timedelta(days=days)

    query = select(
        func.count(UsageLog.id).label("total_requests"),
        func.sum(UsageLog.total_tokens).label("total_tokens"),
        func.avg(UsageLog.response_time_ms).label("avg_response_ms"),
    ).where(UsageLog.created_at >= since)

    if api_key_id is not None:
        query = query.where(UsageLog.api_key_id == api_key_id)

    result = await session.execute(query)
    row = result.one()
    return {
        "total_requests": row.total_requests or 0,
        "total_tokens": int(row.total_tokens or 0),
        "avg_response_ms": float(row.avg_response_ms or 0),
        "period_days": days,
    }
