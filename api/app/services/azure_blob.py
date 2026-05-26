"""Azure Blob Storage integration.

A real Azure Blob client is used when ``USE_AZURE_BLOB`` is set to true and a
connection string is provided. Otherwise a *local mock* implementation is used
that lists / reads files from ``MOCK_DATASETS_DIR``. This makes the project
fully runnable for an interview demo without any real Azure account, while
still exercising the exact same code paths the production wiring uses.

Supported dataset formats: CSV and JSON (list of objects).
"""

from __future__ import annotations

import csv
import io
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import get_settings
from app.schemas.datasets import BlobItem

logger = logging.getLogger(__name__)


@dataclass
class BlobPayload:
    name: str
    rows: list[dict]
    uri: str


class _MockBlobClient:
    def __init__(self, directory: str) -> None:
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)

    def list_blobs(self) -> Iterable[BlobItem]:
        for p in sorted(self.dir.glob("*")):
            if p.is_file() and p.suffix.lower() in (".csv", ".json"):
                stat = p.stat()
                yield BlobItem(
                    name=p.name,
                    size=stat.st_size,
                    last_modified=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
                )

    def download(self, blob_name: str) -> BlobPayload:
        path = self.dir / blob_name
        if not path.exists():
            raise FileNotFoundError(f"mock blob not found: {blob_name}")
        rows = _parse_bytes(blob_name, path.read_bytes())
        return BlobPayload(name=blob_name, rows=rows, uri=f"mock://{path.as_posix()}")


class _AzureBlobClient:
    def __init__(self, connection_string: str, container: str, *, max_retries: int = 3) -> None:
        from azure.core.exceptions import HttpResponseError, ServiceRequestError
        from azure.storage.blob import BlobServiceClient

        self._service = BlobServiceClient.from_connection_string(connection_string)
        self._container_name = container
        self._container = self._service.get_container_client(container)
        self._max_retries = max_retries
        self._retryable: tuple[type[Exception], ...] = (HttpResponseError, ServiceRequestError)

    def _retry(self):
        return retry(
            reraise=True,
            stop=stop_after_attempt(self._max_retries),
            wait=wait_exponential(multiplier=0.5, max=8),
            retry=retry_if_exception_type(self._retryable),
            before_sleep=lambda rs: logger.warning(
                "Azure call failed (attempt %s), retrying: %s",
                rs.attempt_number,
                rs.outcome.exception(),
            ),
        )

    def list_blobs(self) -> Iterable[BlobItem]:
        @self._retry()
        def _list():
            return list(self._container.list_blobs())

        for b in _list():
            yield BlobItem(name=b.name, size=b.size, last_modified=b.last_modified)

    def download(self, blob_name: str) -> BlobPayload:
        client = self._container.get_blob_client(blob_name)

        @self._retry()
        def _download() -> bytes:
            return client.download_blob().readall()

        data = _download()
        rows = _parse_bytes(blob_name, data)
        return BlobPayload(name=blob_name, rows=rows, uri=client.url)


def _parse_bytes(name: str, data: bytes) -> list[dict]:
    lower = name.lower()
    if lower.endswith(".json"):
        parsed = json.loads(data.decode("utf-8"))
        if isinstance(parsed, dict):
            return [parsed]
        if isinstance(parsed, list):
            return [r for r in parsed if isinstance(r, dict)]
        raise ValueError(f"unsupported JSON shape in {name}")
    if lower.endswith(".csv"):
        text = data.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        return [dict(row) for row in reader]
    raise ValueError(f"unsupported file type: {name}")


def get_blob_client():
    settings = get_settings()
    if settings.use_azure_blob and settings.azure_storage_connection_string:
        logger.info("Using real Azure Blob Storage (container=%s)", settings.azure_blob_container)
        return _AzureBlobClient(
            settings.azure_storage_connection_string,
            settings.azure_blob_container,
            max_retries=settings.azure_max_retries,
        )
    logger.info("Using mock Blob Storage at %s", settings.mock_datasets_dir)
    return _MockBlobClient(settings.mock_datasets_dir)
