"""Thin async wrapper around asyncpg.

We deliberately avoid an ORM. All queries are raw SQL with positional
parameters ($1, $2, ...). The :class:`Database` exposes a small surface
similar to what people usually expect from a tiny query helper.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Sequence

import asyncpg

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class Database:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def connect(self, *, min_size: int = 2, max_size: int = 20) -> None:
        if self._pool is None:
            logger.info("Connecting to PostgreSQL pool (min=%s, max=%s)", min_size, max_size)
            self._pool = await asyncpg.create_pool(
                dsn=self._dsn,
                min_size=min_size,
                max_size=max_size,
                command_timeout=30,
                max_inactive_connection_lifetime=300,
                statement_cache_size=256,
                max_cached_statement_lifetime=600,
            )

    async def ping(self) -> bool:
        try:
            async with self.connection() as conn:
                return (await conn.fetchval("SELECT 1")) == 1
        except Exception:
            return False

    async def disconnect(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @property
    def pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("Database pool is not initialised. Call connect() first.")
        return self._pool

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[asyncpg.Connection]:
        async with self.pool.acquire() as conn:
            yield conn

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[asyncpg.Connection]:
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                yield conn

    async def fetch_all(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        async with self.connection() as conn:
            rows = await conn.fetch(sql, *args)
            return [dict(r) for r in rows]

    async def fetch_one(self, sql: str, *args: Any) -> dict[str, Any] | None:
        async with self.connection() as conn:
            row = await conn.fetchrow(sql, *args)
            return dict(row) if row else None

    async def fetch_val(self, sql: str, *args: Any) -> Any:
        async with self.connection() as conn:
            return await conn.fetchval(sql, *args)

    async def execute(self, sql: str, *args: Any) -> str:
        async with self.connection() as conn:
            return await conn.execute(sql, *args)

    async def execute_many(self, sql: str, args_seq: Sequence[Sequence[Any]]) -> None:
        async with self.connection() as conn:
            await conn.executemany(sql, args_seq)


_db: Database | None = None


def get_database() -> Database:
    global _db
    if _db is None:
        _db = Database(get_settings().database_url)
    return _db
