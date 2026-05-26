"""Global exception handlers producing a consistent error envelope."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette import status

from app.core.logging import request_id_ctx

logger = logging.getLogger(__name__)


def _envelope(
    *, status_code: int, code: str, message: str, details: Any | None = None
) -> JSONResponse:
    body: dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id_ctx.get(),
        }
    }
    if details is not None:
        body["error"]["details"] = details
    return JSONResponse(status_code=status_code, content=body)


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_exc(_: Request, exc: HTTPException):
        return _envelope(
            status_code=exc.status_code,
            code=f"http_{exc.status_code}",
            message=exc.detail if isinstance(exc.detail, str) else "HTTP error",
            details=exc.detail if not isinstance(exc.detail, str) else None,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exc(_: Request, exc: RequestValidationError):
        # Pydantic v2 may stash the original exception (eg. a ValueError raised
        # by a ``field_validator``) inside ``error["ctx"]["error"]``. Those are
        # not JSON-serialisable, so we strip them before returning.
        cleaned = []
        for err in exc.errors():
            safe = {k: v for k, v in err.items() if k != "ctx"}
            if "ctx" in err and isinstance(err["ctx"], dict):
                safe["ctx"] = {
                    k: (str(v) if isinstance(v, Exception) else v)
                    for k, v in err["ctx"].items()
                }
            cleaned.append(safe)
        return _envelope(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="validation_error",
            message="Request validation failed",
            details=cleaned,
        )

    @app.exception_handler(Exception)
    async def unhandled_exc(_: Request, exc: Exception):
        logger.exception("Unhandled exception: %s", exc)
        return _envelope(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="internal_error",
            message="Internal server error",
        )
