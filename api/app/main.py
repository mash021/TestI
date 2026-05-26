import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import get_settings
from app.core.errors import install_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from app.db.database import get_database
from app.routers import auth, datasets, health, records, search, stats

logger = logging.getLogger(__name__)


def _maybe_init_sentry(dsn: str, env: str) -> None:
    if not dsn:
        return
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn,
        environment=env,
        traces_sample_rate=0.1,
        send_default_pii=False,
    )
    logger.info("Sentry initialised")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    db = get_database()
    await db.connect(min_size=settings.db_pool_min, max_size=settings.db_pool_max)
    logger.info("Database pool ready")
    try:
        yield
    finally:
        await db.disconnect()
        logger.info("Database pool closed")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, json_output=settings.log_json)
    _maybe_init_sentry(settings.sentry_dsn, settings.app_env)

    app = FastAPI(
        title=settings.app_name,
        debug=settings.debug,
        lifespan=lifespan,
        docs_url="/docs" if settings.app_env != "prod" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.app_env != "prod" else None,
    )

    if settings.trusted_hosts and settings.trusted_hosts != ["*"]:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_hosts)

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    # gzip JSON responses above 1KB. Records/search payloads are typically
    # 8-100KB of mostly-text JSONB, which compresses 5-10x.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    install_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(datasets.router)
    app.include_router(records.router)
    app.include_router(search.router)
    app.include_router(stats.router)
    return app


app = create_app()
