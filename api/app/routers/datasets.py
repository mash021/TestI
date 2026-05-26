"""Dataset endpoints.

* GET    /datasets/blobs        - list blobs available in Azure (or mock)
* GET    /datasets              - list datasets stored in the CRM
* POST   /datasets/import       - import a blob -> creates a dataset + records
* GET    /datasets/{id}         - retrieve a dataset
* DELETE /datasets/{id}         - delete a dataset (cascades to records)
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.core.deps import current_user, get_db
from app.db.database import Database
from app.schemas.datasets import BlobItem, DatasetOut, ImportRequest
from app.services.azure_blob import get_blob_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.get("/blobs", response_model=list[BlobItem])
async def list_blobs(
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> list[BlobItem]:
    client = get_blob_client()
    blobs = list(client.list_blobs())
    if not blobs:
        return []
    imported = await db.fetch_all(
        "SELECT source_blob FROM datasets WHERE source_blob = ANY($1::text[])",
        [b.name for b in blobs],
    )
    imported_set = {row["source_blob"] for row in imported}
    for b in blobs:
        b.is_imported = b.name in imported_set
    return blobs


@router.get("", response_model=list[DatasetOut])
async def list_datasets(
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> list[DatasetOut]:
    rows = await db.fetch_all(
        """
        SELECT id, name, source_blob, source_uri, description,
               record_count, status, imported_at, created_at, updated_at
        FROM datasets
        ORDER BY created_at DESC
        """
    )
    return [DatasetOut(**{**r, "id": str(r["id"])}) for r in rows]


@router.post("/import", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
async def import_dataset(
    body: ImportRequest,
    db: Database = Depends(get_db),
    user: dict = Depends(current_user),
) -> DatasetOut:
    existing = await db.fetch_one(
        "SELECT id FROM datasets WHERE source_blob = $1", body.blob_name
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Dataset already imported")

    client = get_blob_client()
    try:
        payload = client.download(body.blob_name)
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    async with db.transaction() as conn:
        ds = await conn.fetchrow(
            """
            INSERT INTO datasets
                (name, source_blob, source_uri, description, status,
                 imported_by, imported_at, record_count)
            VALUES ($1, $2, $3, $4, 'imported', $5::uuid, now(), $6)
            RETURNING id, name, source_blob, source_uri, description,
                      record_count, status, imported_at, created_at, updated_at
            """,
            body.name or payload.name,
            payload.name,
            payload.uri,
            body.description,
            str(user["id"]),
            len(payload.rows),
        )
        if payload.rows:
            await conn.executemany(
                """
                INSERT INTO records (dataset_id, external_id, payload, created_by)
                VALUES ($1::uuid, $2, $3::jsonb, $4::uuid)
                """,
                [
                    (
                        str(ds["id"]),
                        _extract_external_id(row),
                        json.dumps(row, default=str),
                        str(user["id"]),
                    )
                    for row in payload.rows
                ],
            )

    return DatasetOut(**{**dict(ds), "id": str(ds["id"])})


@router.get("/{dataset_id}", response_model=DatasetOut)
async def get_dataset(
    dataset_id: str,
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> DatasetOut:
    row = await db.fetch_one(
        """
        SELECT id, name, source_blob, source_uri, description,
               record_count, status, imported_at, created_at, updated_at
        FROM datasets WHERE id = $1::uuid
        """,
        dataset_id,
    )
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    return DatasetOut(**{**row, "id": str(row["id"])})


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def delete_dataset(
    dataset_id: str,
    db: Database = Depends(get_db),
    _: dict = Depends(current_user),
) -> Response:
    result = await db.execute("DELETE FROM datasets WHERE id = $1::uuid", dataset_id)
    if result.endswith(" 0"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _extract_external_id(row: dict) -> str | None:
    for key in ("id", "Id", "ID", "external_id"):
        if key in row and row[key] is not None:
            return str(row[key])
    return None
