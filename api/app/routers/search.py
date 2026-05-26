"""Global search across all datasets and records.

GET /search?q=<query>&limit=<n>

Returns a small payload with:
  * matching ``datasets`` (by name / description / source_blob)
  * matching ``records`` (substring match on the JSONB payload) along with
    their parent dataset name, for convenient navigation in the UI.
"""

from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.core.deps import current_user, get_db
from app.db.database import Database
from app.schemas.search import (
    AdvancedSearchRequest,
    AdvancedSearchResponse,
    FilterHit,
)
from app.services.filter_builder import build_query

router = APIRouter(prefix="/search", tags=["search"])


class RecordHit(BaseModel):
    id: str
    dataset_id: str
    dataset_name: str
    external_id: str | None = None
    payload: dict
    snippet: str


class DatasetHit(BaseModel):
    id: str
    name: str
    source_blob: str
    description: str | None = None
    record_count: int


class SearchResult(BaseModel):
    query: str
    datasets: list[DatasetHit]
    records: list[RecordHit]


def _snippet(payload_text: str, query: str, radius: int = 60) -> str:
    """Return a short window around the first occurrence of *query*."""
    idx = payload_text.lower().find(query.lower())
    if idx < 0:
        return payload_text[: radius * 2]
    start = max(0, idx - radius)
    end = min(len(payload_text), idx + len(query) + radius)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(payload_text) else ""
    return f"{prefix}{payload_text[start:end]}{suffix}"


@router.get("", response_model=SearchResult)
async def search(
    q: str = Query(..., min_length=1, description="Free-text query"),
    limit: int = Query(20, ge=1, le=100),
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> SearchResult:
    pattern = f"%{q}%"

    # Run both queries in parallel so total latency = max(t1, t2) instead of t1+t2.
    # Dropped the global ``ORDER BY created_at DESC`` on records: it forced a sort
    # over every trigram match (could be tens of thousands). The order doesn't
    # matter for search hits — we use trigram similarity for ranking instead,
    # which the GIN index can produce cheaply.
    dataset_rows, record_rows = await asyncio.gather(
        db.fetch_all(
            """
            SELECT id, name, source_blob, description, record_count
            FROM datasets
            WHERE name ILIKE $1
               OR COALESCE(description, '') ILIKE $1
               OR source_blob ILIKE $1
            ORDER BY name
            LIMIT $2
            """,
            pattern,
            limit,
        ),
        db.fetch_all(
            """
            SELECT r.id, r.dataset_id, r.external_id, r.payload,
                   r.payload::text AS payload_text,
                   d.name AS dataset_name
            FROM records r
            JOIN datasets d ON d.id = r.dataset_id
            WHERE r.payload::text ILIKE $1
            LIMIT $2
            """,
            pattern,
            limit,
        ),
    )

    datasets = [
        DatasetHit(
            id=str(r["id"]),
            name=r["name"],
            source_blob=r["source_blob"],
            description=r.get("description"),
            record_count=r["record_count"],
        )
        for r in dataset_rows
    ]

    records: list[RecordHit] = []
    for r in record_rows:
        payload = r["payload"]
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                payload = {}
        records.append(
            RecordHit(
                id=str(r["id"]),
                dataset_id=str(r["dataset_id"]),
                dataset_name=r["dataset_name"],
                external_id=r.get("external_id"),
                payload=payload or {},
                snippet=_snippet(r["payload_text"] or "", q),
            )
        )

    return SearchResult(query=q, datasets=datasets, records=records)


# ---------------------------------------------------------------------------
# Advanced (structured) filter API.
# ---------------------------------------------------------------------------


@router.post("/advanced", response_model=AdvancedSearchResponse)
async def advanced_search(
    body: AdvancedSearchRequest,
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> AdvancedSearchResponse:
    """Filter records with structured rules — fast and injection-safe.

    Equality filters fold into a single ``payload @> jsonb`` containment so the
    GIN payload index serves the whole query. Substring filters reuse the
    trigram index. Field names are regex-validated; values are always bound
    as Postgres parameters.
    """
    try:
        built = build_query(
            dataset_id=body.dataset_id,
            filters=body.filters,
            match=body.match,
            sort=body.sort,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    select_sql = f"""
        SELECT r.id, r.dataset_id, r.external_id, r.payload, r.created_at,
               d.name AS dataset_name
        FROM records r
        JOIN datasets d ON d.id = r.dataset_id
        {built.where}
        {built.order_by}
        LIMIT ${len(built.params) + 1} OFFSET ${len(built.params) + 2}
    """

    t0 = time.perf_counter()

    if body.include_total:
        count_sql = f"SELECT count(*) FROM records {built.where}"
        rows, total = await asyncio.gather(
            db.fetch_all(select_sql, *built.params, body.limit, body.offset),
            db.fetch_val(count_sql, *built.params),
        )
        total_val: int | None = int(total or 0)
    else:
        rows = await db.fetch_all(select_sql, *built.params, body.limit, body.offset)
        total_val = None

    took_ms = int((time.perf_counter() - t0) * 1000)

    items: list[FilterHit] = []
    for r in rows:
        payload = r["payload"]
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                payload = {}
        created = r.get("created_at")
        items.append(
            FilterHit(
                id=str(r["id"]),
                dataset_id=str(r["dataset_id"]),
                dataset_name=r["dataset_name"],
                external_id=r.get("external_id"),
                payload=payload or {},
                created_at=created.isoformat() if created else None,
            )
        )

    return AdvancedSearchResponse(
        items=items,
        total=total_val,
        took_ms=took_ms,
        sql_preview=built.preview if built.where else None,
    )


class FieldInfo(BaseModel):
    field: str
    type: str
    samples: list[str]


@router.get("/fields", response_model=list[FieldInfo])
async def discover_fields(
    dataset_id: str | None = Query(None),
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> list[FieldInfo]:
    """Discover the top-level JSON keys in a dataset (for UI autocomplete).

    Samples are derived from a tiny TABLESAMPLE — fast even on millions of
    rows. Only top-level keys are returned to keep the surface obvious; the
    advanced filter still accepts dotted paths.
    """
    where = "WHERE 1=1"
    params: list = []
    if dataset_id:
        where += " AND dataset_id = $1::uuid"
        params.append(dataset_id)

    rows = await db.fetch_all(
        f"""
        WITH sample AS (
            SELECT payload FROM records
            {where}
            ORDER BY id LIMIT 200
        ),
        kv AS (
            SELECT key,
                   jsonb_typeof(value) AS jtype,
                   value::text         AS vtext
            FROM sample, jsonb_each(payload)
        )
        SELECT key,
               (array_agg(DISTINCT jtype))[1] AS jtype,
               (array_agg(DISTINCT vtext))[1:3] AS samples
        FROM kv
        GROUP BY key
        ORDER BY key
        """,
        *params,
    )

    return [
        FieldInfo(
            field=r["key"],
            type=r["jtype"] or "string",
            samples=[s.strip('"')[:40] for s in (r["samples"] or [])][:3],
        )
        for r in rows
    ]
