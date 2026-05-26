from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DatasetOut(BaseModel):
    id: str
    name: str
    source_blob: str
    source_uri: str | None = None
    description: str | None = None
    record_count: int = 0
    status: str
    imported_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class BlobItem(BaseModel):
    """Item returned by the Azure Blob listing (or the mock)."""

    name: str
    size: int | None = None
    last_modified: datetime | None = None
    is_imported: bool = False


class ImportRequest(BaseModel):
    blob_name: str = Field(..., description="Blob to import from the configured container")
    name: str | None = Field(default=None, description="Display name; defaults to the blob name")
    description: str | None = None


class RecordOut(BaseModel):
    id: str
    dataset_id: str
    external_id: str | None = None
    payload: dict[str, Any]
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class RecordCreate(BaseModel):
    external_id: str | None = None
    payload: dict[str, Any]
    notes: str | None = None


class RecordUpdate(BaseModel):
    external_id: str | None = None
    payload: dict[str, Any] | None = None
    notes: str | None = None


class PaginatedRecords(BaseModel):
    items: list[RecordOut]
    total: int
    page: int
    page_size: int
