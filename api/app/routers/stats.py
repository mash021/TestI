"""Pipeline-wide metrics for the dashboard.

The stats use Postgres' planner-maintained ``pg_class.reltuples`` for the
``records`` count rather than ``SELECT count(*)``. With a million rows
``count(*)`` is a sequential scan and would take 100ms+; ``reltuples`` is an
O(1) lookup that's accurate to within a few percent after ``ANALYZE``.

The result is also memoised for a short TTL so the dashboard can refresh
aggressively without hammering the database.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.deps import current_user, get_db
from app.db.database import Database
from app.services.azure_blob import get_blob_client

router = APIRouter(prefix="/stats", tags=["stats"])

_CACHE_TTL_SECONDS = 5
_cache: tuple[float, "PipelineStats"] | None = None
_lock = asyncio.Lock()


class PipelineStats(BaseModel):
    source_blobs: int
    active_pipelines: int
    total_records: int
    last_run_at: datetime | None
    last_run_dataset: str | None


async def _query_stats(db: Database) -> PipelineStats:
    try:
        source_blobs = len(list(get_blob_client().list_blobs()))
    except Exception:
        source_blobs = 0

    row = await db.fetch_one(
        """
        SELECT
            (SELECT count(*) FROM datasets) AS pipelines,
            (SELECT reltuples::bigint FROM pg_class WHERE relname = 'records') AS records,
            (SELECT name FROM datasets
                ORDER BY imported_at DESC NULLS LAST LIMIT 1) AS last_name,
            (SELECT imported_at FROM datasets
                ORDER BY imported_at DESC NULLS LAST LIMIT 1) AS last_at
        """
    )
    return PipelineStats(
        source_blobs=source_blobs,
        active_pipelines=int(row["pipelines"] or 0),
        total_records=max(int(row["records"] or 0), 0),
        last_run_at=row["last_at"],
        last_run_dataset=row["last_name"],
    )


@router.get("", response_model=PipelineStats)
async def pipeline_stats(
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> PipelineStats:
    global _cache
    now = time.monotonic()
    if _cache and now - _cache[0] < _CACHE_TTL_SECONDS:
        return _cache[1]
    async with _lock:
        if _cache and time.monotonic() - _cache[0] < _CACHE_TTL_SECONDS:
            return _cache[1]
        stats = await _query_stats(db)
        _cache = (time.monotonic(), stats)
        return stats
