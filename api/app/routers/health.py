"""Liveness + readiness endpoints (Kubernetes / Docker friendly)."""

from fastapi import APIRouter, Depends, Response, status

from app.core.deps import get_db
from app.db.database import Database

router = APIRouter(tags=["meta"])


@router.get("/healthz", summary="Liveness probe")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness probe (checks DB)")
async def readyz(db: Database = Depends(get_db)) -> Response:
    if await db.ping():
        return Response(
            content='{"status":"ok"}',
            media_type="application/json",
            status_code=status.HTTP_200_OK,
        )
    return Response(
        content='{"status":"db_unavailable"}',
        media_type="application/json",
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    )
