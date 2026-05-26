"""Record CRUD endpoints (raw SQL, no ORM)."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.core.deps import current_user, get_db
from app.db.database import Database
from app.schemas.datasets import (
    PaginatedRecords,
    RecordCreate,
    RecordOut,
    RecordUpdate,
)

router = APIRouter(prefix="/datasets/{dataset_id}/records", tags=["records"])


async def _ensure_dataset(db: Database, dataset_id: str) -> None:
    exists = await db.fetch_val(
        "SELECT 1 FROM datasets WHERE id = $1::uuid", dataset_id
    )
    if not exists:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")


def _row_to_record(row: dict) -> RecordOut:
    payload = row["payload"]
    if isinstance(payload, str):
        payload = json.loads(payload)
    return RecordOut(
        id=str(row["id"]),
        dataset_id=str(row["dataset_id"]),
        external_id=row.get("external_id"),
        payload=payload or {},
        notes=row.get("notes"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.get("", response_model=PaginatedRecords)
async def list_records(
    dataset_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    search: str | None = Query(None, description="Substring match on payload (case-insensitive)"),
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> PaginatedRecords:
    """Paginated record listing.

    Filtered counts (`search` set) still need ``count(*)`` because we cannot
    use the cached row count. The unfiltered total falls back to the
    ``record_count`` column on ``datasets`` which is updated transactionally
    on inserts / deletes — O(1) instead of O(n).
    """
    await _ensure_dataset(db, dataset_id)
    offset = (page - 1) * page_size

    where = "WHERE dataset_id = $1::uuid"
    params: list = [dataset_id]
    if search:
        where += " AND payload::text ILIKE $2"
        params.append(f"%{search}%")

    limit_param_idx = len(params) + 1
    offset_param_idx = len(params) + 2
    select_sql = f"""
        SELECT id, dataset_id, external_id, payload, notes, created_at, updated_at
        FROM records
        {where}
        ORDER BY created_at DESC, id DESC
        LIMIT ${limit_param_idx} OFFSET ${offset_param_idx}
    """

    # Total count and page data run in parallel: with two distinct connections
    # from the pool the slower of the two determines latency, not their sum.
    if search:
        rows, total = await asyncio.gather(
            db.fetch_all(select_sql, *params, page_size, offset),
            db.fetch_val(f"SELECT count(*) FROM records {where}", *params),
        )
    else:
        rows, total = await asyncio.gather(
            db.fetch_all(select_sql, *params, page_size, offset),
            db.fetch_val(
                "SELECT record_count FROM datasets WHERE id = $1::uuid", dataset_id
            ),
        )

    return PaginatedRecords(
        items=[_row_to_record(r) for r in rows],
        total=int(total or 0),
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=RecordOut, status_code=status.HTTP_201_CREATED)
async def create_record(
    dataset_id: str,
    body: RecordCreate,
    db: Database = Depends(get_db),
    user: dict = Depends(current_user),
) -> RecordOut:
    await _ensure_dataset(db, dataset_id)
    async with db.transaction() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO records (dataset_id, external_id, payload, notes, created_by)
            VALUES ($1::uuid, $2, $3::jsonb, $4, $5::uuid)
            RETURNING id, dataset_id, external_id, payload, notes, created_at, updated_at
            """,
            dataset_id,
            body.external_id,
            json.dumps(body.payload, default=str),
            body.notes,
            str(user["id"]),
        )
        await conn.execute(
            "UPDATE datasets SET record_count = record_count + 1 WHERE id = $1::uuid",
            dataset_id,
        )
    return _row_to_record(dict(row))


@router.get("/{record_id}", response_model=RecordOut)
async def get_record(
    dataset_id: str,
    record_id: str,
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> RecordOut:
    row = await db.fetch_one(
        """
        SELECT id, dataset_id, external_id, payload, notes, created_at, updated_at
        FROM records
        WHERE id = $1::uuid AND dataset_id = $2::uuid
        """,
        record_id,
        dataset_id,
    )
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Record not found")
    return _row_to_record(row)


@router.patch("/{record_id}", response_model=RecordOut)
async def update_record(
    dataset_id: str,
    record_id: str,
    body: RecordUpdate,
    db: Database = Depends(get_db),
    user: dict = Depends(current_user),
) -> RecordOut:
    sets: list[str] = []
    params: list = []
    if body.external_id is not None:
        params.append(body.external_id)
        sets.append(f"external_id = ${len(params)}")
    if body.payload is not None:
        params.append(json.dumps(body.payload, default=str))
        sets.append(f"payload = ${len(params)}::jsonb")
    if body.notes is not None:
        params.append(body.notes)
        sets.append(f"notes = ${len(params)}")
    if not sets:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields to update")

    params.append(str(user["id"]))
    sets.append(f"updated_by = ${len(params)}::uuid")
    params.append(record_id)
    record_idx = len(params)
    params.append(dataset_id)
    dataset_idx = len(params)

    row = await db.fetch_one(
        f"""
        UPDATE records SET {', '.join(sets)}
        WHERE id = ${record_idx}::uuid AND dataset_id = ${dataset_idx}::uuid
        RETURNING id, dataset_id, external_id, payload, notes, created_at, updated_at
        """,
        *params,
    )
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Record not found")
    return _row_to_record(row)


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def delete_record(
    dataset_id: str,
    record_id: str,
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> Response:
    async with db.transaction() as conn:
        result = await conn.execute(
            "DELETE FROM records WHERE id = $1::uuid AND dataset_id = $2::uuid",
            record_id,
            dataset_id,
        )
        if result.endswith(" 0"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Record not found")
        await conn.execute(
            "UPDATE datasets SET record_count = GREATEST(record_count - 1, 0) WHERE id = $1::uuid",
            dataset_id,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
