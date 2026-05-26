"""Versioned migration runner.

Each ``.sql`` file in ``api/migrations`` is applied exactly once. The version
and a sha256 checksum are recorded in ``schema_migrations``. If a previously
applied migration file is edited the runner aborts and refuses to continue
(force-edits to history are intentionally hard).

Usage:
    python -m app.db.migrate
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
from pathlib import Path

import asyncpg

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.db.database import get_database

logger = logging.getLogger("migrate")

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent.parent / "migrations"


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def _apply_pending(dsn: str) -> None:
    """Apply pending migrations on a dedicated connection (no client timeout).

    Index builds on tables with millions of rows can take minutes; the pooled
    connections used by the request path are aggressively timed out, so for
    migrations we use a fresh dedicated connection.
    """
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        logger.warning("No migration files found in %s", MIGRATIONS_DIR)
        return

    meta = files[0]
    if meta.name != "000_meta.sql":
        raise RuntimeError("First migration must be 000_meta.sql")

    conn = await asyncpg.connect(dsn=dsn, command_timeout=None)
    try:
        async with conn.transaction():
            await conn.execute(meta.read_text(encoding="utf-8"))

        applied = {
            row["version"]: row["checksum"]
            for row in await conn.fetch("SELECT version, checksum FROM schema_migrations")
        }

        for f in files[1:]:
            version = f.stem
            sql = f.read_text(encoding="utf-8")
            cs = _checksum(sql)
            if version in applied:
                if applied[version] != cs:
                    raise RuntimeError(
                        f"Migration {f.name} has been modified after being applied "
                        f"(checksum mismatch). Create a new migration instead."
                    )
                continue
            logger.info("Applying migration %s", f.name)
            async with conn.transaction():
                await conn.execute(sql)
                await conn.execute(
                    "INSERT INTO schema_migrations(version, checksum) VALUES ($1, $2)",
                    version,
                    cs,
                )
    finally:
        await conn.close()


async def _seed_admin(db) -> None:
    email = os.getenv("SEED_ADMIN_EMAIL")
    password = os.getenv("SEED_ADMIN_PASSWORD")
    if not email or not password:
        logger.info("SEED_ADMIN_EMAIL/SEED_ADMIN_PASSWORD not set - skipping seed")
        return
    existing = await db.fetch_one("SELECT id FROM users WHERE email = $1", email)
    if existing:
        logger.info("Admin user %s already exists - skipping seed", email)
        return
    await db.execute(
        """
        INSERT INTO users (email, full_name, hashed_password, is_admin)
        VALUES ($1, $2, $3, true)
        """,
        email,
        "Admin",
        hash_password(password),
    )
    logger.info("Seeded admin user: %s", email)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json_output=settings.log_json)
    logger.info("Running migrations against %s", settings.database_url)
    await _apply_pending(settings.database_url)
    db = get_database()
    await db.connect()
    try:
        await _seed_admin(db)
        logger.info("Migrations complete")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
