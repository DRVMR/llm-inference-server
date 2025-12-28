#!/usr/bin/env python3
"""Script to create a new API key."""
from __future__ import annotations

import asyncio
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db import AsyncSessionLocal, engine
from app.db.crud import create_api_key
from app.db.models import Base


async def main():
    import argparse
    parser = argparse.ArgumentParser(description="Create a new API key")
    parser.add_argument("name", help="Descriptive name for the key")
    parser.add_argument("--rpm", type=int, default=60, help="Rate limit (requests/min)")
    parser.add_argument("--tpd", type=int, default=100000, help="Token limit per day")
    parser.add_argument("--models", help="Comma-separated allowed models (leave empty for all)")
    args = parser.parse_args()

    # Create tables if needed
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    raw_key = f"sk-{secrets.token_urlsafe(32)}"
    allowed_models = None
    if args.models:
        import json
        allowed_models = json.dumps([m.strip() for m in args.models.split(",")])

    async with AsyncSessionLocal() as session:
        api_key = await create_api_key(
            session=session,
            raw_key=raw_key,
            name=args.name,
            rate_limit_rpm=args.rpm,
            rate_limit_tpd=args.tpd,
            allowed_models=allowed_models,
        )
        await session.commit()

    print(f"\n✅ API Key created!")
    print(f"Name:     {args.name}")
    print(f"Key:      {raw_key}")
    print(f"Prefix:   {raw_key[:12]}")
    print(f"RPM:      {args.rpm}")
    print(f"TPD:      {args.tpd}")
    print(f"\n⚠️  Save this key — it won't be shown again!")


if __name__ == "__main__":
    asyncio.run(main())
