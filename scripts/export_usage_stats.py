#!/usr/bin/env python3
"""Export usage statistics to CSV or JSON."""
from __future__ import annotations

import asyncio
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select
from app.db import AsyncSessionLocal
from app.db.models import APIKey, UsageLog


async def export_stats(output_format: str = "json", output_file: str = "usage_stats"):
    async with AsyncSessionLocal() as session:
        # Get all API keys
        keys_result = await session.execute(select(APIKey))
        keys = {k.id: k for k in keys_result.scalars().all()}

        # Get all usage logs
        logs_result = await session.execute(
            select(UsageLog).order_by(UsageLog.created_at.desc())
        )
        logs = logs_result.scalars().all()

    records = [
        {
            "id": log.id,
            "api_key": log.api_key_prefix,
            "api_key_name": keys.get(log.api_key_id, type("", (), {"name": "unknown"})).name,
            "model": log.model,
            "prompt_tokens": log.prompt_tokens,
            "completion_tokens": log.completion_tokens,
            "total_tokens": log.total_tokens,
            "response_time_ms": log.response_time_ms,
            "streaming": log.streaming,
            "created_at": log.created_at.isoformat(),
            "error": log.error,
        }
        for log in logs
    ]

    if output_format == "json":
        path = Path(f"{output_file}.json")
        path.write_text(json.dumps(records, indent=2))
    else:
        path = Path(f"{output_file}.csv")
        if records:
            with open(path, "w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=records[0].keys())
                writer.writeheader()
                writer.writerows(records)

    print(f"✅ Exported {len(records)} records to {path}")

    # Summary
    total_tokens = sum(r["total_tokens"] for r in records)
    print(f"\n📊 Summary:")
    print(f"  Total requests: {len(records)}")
    print(f"  Total tokens: {total_tokens:,}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--format", choices=["json", "csv"], default="json")
    parser.add_argument("--output", default="usage_stats")
    args = parser.parse_args()
    asyncio.run(export_stats(args.format, args.output))
