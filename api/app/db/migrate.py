"""Tiny migration runner.

Applies every ``.sql`` file in ``api/migrations`` in lexical order and then
seeds a default admin user (so we can log in without any prerequisite setup).

Usage:
    python -m app.db.migrate
"""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.database import get_database

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s :: %(message)s")
logger = logging.getLogger("migrate")

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent.parent / "migrations"


async def _apply_sql_files(db) -> None:
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        logger.warning("No migration files found in %s", MIGRATIONS_DIR)
        return
    for f in files:
        logger.info("Applying migration %s", f.name)
        sql = f.read_text(encoding="utf-8")
        async with db.transaction() as conn:
            await conn.execute(sql)


async def _seed_admin(db) -> None:
    email = os.getenv("SEED_ADMIN_EMAIL", "admin@example.com")
    password = os.getenv("SEED_ADMIN_PASSWORD", "admin123")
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
        "Local Admin",
        hash_password(password),
    )
    logger.info("Seeded admin user: %s / %s", email, password)


async def main() -> None:
    settings = get_settings()
    logger.info("Running migrations against %s", settings.database_url)
    db = get_database()
    await db.connect()
    try:
        await _apply_sql_files(db)
        await _seed_admin(db)
        logger.info("Migrations complete")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
