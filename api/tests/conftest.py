"""Pytest fixtures.

Tests that need a database are skipped automatically when ``TEST_DATABASE_URL``
isn't set, so ``pytest`` can be run without any infrastructure for the
fast-feedback unit tests. The full integration suite is exercised in CI where
a Postgres service is available.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import AsyncIterator

import pytest
import pytest_asyncio

# Sensible defaults so the test app can be imported without a real env file.
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("LOG_JSON", "false")
os.environ.setdefault("JWT_SECRET", "test-secret-do-not-use-in-prod")
os.environ.setdefault("USE_AZURE_AD", "false")
os.environ.setdefault("USE_AZURE_BLOB", "false")
os.environ.setdefault(
    "MOCK_DATASETS_DIR", str(Path(__file__).resolve().parent.parent / "mock_datasets")
)

DB_URL = os.environ.get("TEST_DATABASE_URL")

requires_db = pytest.mark.skipif(
    DB_URL is None,
    reason="set TEST_DATABASE_URL to run integration tests",
)


@pytest_asyncio.fixture
async def client() -> AsyncIterator:
    """Async HTTP client bound to the FastAPI app (no real socket)."""
    if DB_URL is None:
        pytest.skip("TEST_DATABASE_URL not set")
    os.environ["DATABASE_URL"] = DB_URL
    os.environ["SEED_ADMIN_EMAIL"] = "admin@test.local"
    os.environ["SEED_ADMIN_PASSWORD"] = "AdminPass!123"

    from app.core.config import get_settings
    get_settings.cache_clear()  # type: ignore[attr-defined]

    from app.db.migrate import main as migrate
    await migrate()

    from httpx import ASGITransport, AsyncClient
    from app.main import create_app

    app = create_app()
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac


@pytest_asyncio.fixture
async def auth_client(client):
    r = await client.post(
        "/auth/login",
        json={"email": "admin@test.local", "password": "AdminPass!123"},
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client
