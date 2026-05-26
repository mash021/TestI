"""Generate a lot of fake datasets + records to load-test the pipeline.

Run from inside the api container:

    docker compose exec api python -m scripts.seed_data \
        --datasets 6 --records 50000 --batch 5000

The script bypasses the HTTP layer and inserts straight into Postgres via
asyncpg ``executemany``. Each dataset shows up in the UI exactly like an
imported pipeline. Use ``--reset`` to drop the previously seeded data.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import random
import string
import time
import uuid
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.database import get_database

logger = logging.getLogger("seed")

FIRST_NAMES = [
    "Sarah", "John", "Maria", "Ali", "Lin", "Sofia", "Hiroshi", "Anna", "Diego",
    "Yuki", "Omar", "Elena", "Marco", "Aisha", "Kenji", "Lucia", "Mehdi", "Priya",
    "Olivia", "Noah", "Mia", "Liam", "Ava", "Ethan", "Isabella", "Lucas", "Zoe",
]
LAST_NAMES = [
    "Connor", "Doe", "Schmidt", "Rahimi", "Wei", "Romero", "Tanaka", "Kowalski",
    "Garcia", "Sato", "Hassan", "Bianchi", "Rossi", "Khan", "Yamamoto", "Müller",
    "Silva", "Patel", "Brown", "Jones", "Smith", "Lopez", "Kim", "Nguyen",
]
COMPANIES = [
    "Cyberdyne", "Acme", "Bauhaus", "ParsWeb", "Dragonfly", "Aurora", "Kumo",
    "Warsaw Co", "Northwind", "Helio", "Brightline", "Bluefin", "Verdant", "Apex",
    "Quantum", "Stellar", "Nimbus", "Vortex", "Lumen", "Beacon",
]
COUNTRIES = ["US", "UK", "DE", "IR", "CN", "ES", "JP", "PL", "FR", "IT", "BR", "IN", "CA", "AU"]
STAGES = ["new", "contacted", "qualified", "proposal", "won", "lost"]
INDUSTRIES = ["SaaS", "Energy", "Robotics", "Logistics", "Biotech", "Fintech", "Retail", "Health"]
EVENT_TYPES = ["page_view", "signup", "login", "purchase", "click", "form_submit", "logout"]


def _rand_string(n: int) -> str:
    return "".join(random.choices(string.ascii_lowercase, k=n))


def _customer_row(i: int) -> dict:
    fn = random.choice(FIRST_NAMES)
    ln = random.choice(LAST_NAMES)
    return {
        "id": str(i),
        "name": f"{fn} {ln}",
        "email": f"{fn.lower()}.{ln.lower()}{i}@{_rand_string(6)}.io",
        "company": random.choice(COMPANIES),
        "country": random.choice(COUNTRIES),
        "monthly_spend": round(random.uniform(50, 9999), 2),
        "tier": random.choice(["free", "starter", "pro", "enterprise"]),
        "signup_year": random.randint(2020, 2026),
    }


def _lead_row(i: int) -> dict:
    return {
        "id": f"L-{1000 + i}",
        "name": f"{random.choice(COMPANIES)} {_rand_string(4).title()}",
        "owner": f"{random.choice(FIRST_NAMES).lower()}@crm.io",
        "stage": random.choice(STAGES),
        "value": random.randint(500, 200_000),
        "industry": random.choice(INDUSTRIES),
        "probability": random.randint(5, 95),
    }


def _event_row(i: int) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "user_id": random.randint(1, 10_000),
        "event_type": random.choice(EVENT_TYPES),
        "session": _rand_string(12),
        "value": round(random.uniform(0, 500), 2),
        "country": random.choice(COUNTRIES),
    }


def _order_row(i: int) -> dict:
    return {
        "id": f"O-{i:08d}",
        "customer_id": random.randint(1, 10_000),
        "total": round(random.uniform(10, 5000), 2),
        "items": random.randint(1, 25),
        "currency": random.choice(["USD", "EUR", "GBP", "IRR", "JPY"]),
        "status": random.choice(["pending", "paid", "shipped", "refunded", "cancelled"]),
    }


DATASET_TEMPLATES = {
    "customers": _customer_row,
    "leads":     _lead_row,
    "events":    _event_row,
    "orders":    _order_row,
}


async def _reset(db) -> None:
    logger.info("Dropping previously seeded datasets ...")
    n = await db.fetch_val(
        "SELECT count(*) FROM datasets WHERE source_blob LIKE 'seed/%'"
    )
    await db.execute("DELETE FROM datasets WHERE source_blob LIKE 'seed/%'")
    logger.info("Removed %s seeded datasets (records cascaded)", n)


async def _admin_id(db) -> str | None:
    row = await db.fetch_one("SELECT id FROM users WHERE is_admin LIMIT 1")
    return str(row["id"]) if row else None


async def seed_one(db, *, kind: str, total_records: int, batch: int) -> None:
    """Insert ``total_records`` synthetic rows using ``COPY FROM STDIN``.

    asyncpg's ``copy_records_to_table`` streams binary-encoded rows over the
    Postgres wire protocol — usually 5-10x faster than ``executemany`` because
    it skips per-row parsing, planning and round-trips.
    """
    builder = DATASET_TEMPLATES[kind]
    blob = f"seed/{kind}_{int(time.time() * 1000) % 1_000_000_000}.csv"
    user_id = await _admin_id(db)
    user_uuid = uuid.UUID(user_id) if user_id else None

    t0 = time.perf_counter()
    async with db.transaction() as conn:
        ds = await conn.fetchrow(
            """
            INSERT INTO datasets
                (name, source_blob, source_uri, status, imported_by, imported_at,
                 record_count, description)
            VALUES ($1, $2, $3, 'imported', $4::uuid, now(), $5, $6)
            RETURNING id
            """,
            f"{kind}.csv",
            blob,
            f"seed://{blob}",
            user_id,
            total_records,
            f"Synthetic {kind} data generated by seed_data.py",
        )
        dataset_id = ds["id"]

        sent = 0
        while sent < total_records:
            n = min(batch, total_records - sent)
            rows = []
            for i in range(n):
                row = builder(sent + i)
                rows.append(
                    (
                        dataset_id,
                        str(row.get("id")),
                        json.dumps(row, default=str),
                        user_uuid,
                    )
                )
            await conn.copy_records_to_table(
                "records",
                records=rows,
                columns=("dataset_id", "external_id", "payload", "created_by"),
            )
            sent += n
            if sent % (batch * 4) == 0 or sent == total_records:
                logger.info("  %s: %s / %s rows inserted", kind, sent, total_records)

    elapsed = time.perf_counter() - t0
    rate = total_records / elapsed if elapsed else 0
    logger.info(
        "\u2713 %s done in %.1fs (%.0f rows/sec)", kind, elapsed, rate
    )


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", type=int, default=4,
                    help="how many datasets to create (rotates through templates)")
    ap.add_argument("--records", type=int, default=25_000,
                    help="rows per dataset")
    ap.add_argument("--batch", type=int, default=5_000,
                    help="executemany batch size")
    ap.add_argument("--reset", action="store_true",
                    help="drop previously seeded data before inserting")
    args = ap.parse_args()

    settings = get_settings()
    configure_logging(settings.log_level, json_output=False)
    logger.info("seed_data starting (db=%s)", settings.database_url)

    db = get_database()
    await db.connect(min_size=2, max_size=10)
    try:
        if args.reset:
            await _reset(db)

        kinds = list(DATASET_TEMPLATES.keys())
        total_rows = 0
        wall_start = time.perf_counter()

        for i in range(args.datasets):
            kind = kinds[i % len(kinds)]
            await seed_one(db, kind=kind, total_records=args.records, batch=args.batch)
            total_rows += args.records

        wall = time.perf_counter() - wall_start
        logger.info("=" * 60)
        logger.info(
            "Seeded %s datasets · %s rows total in %.1fs (%.0f rows/sec overall)",
            args.datasets, total_rows, wall, total_rows / wall if wall else 0,
        )

        size = await db.fetch_one(
            """
            SELECT pg_size_pretty(pg_total_relation_size('records')) AS records_size,
                   pg_size_pretty(pg_database_size(current_database())) AS db_size,
                   (SELECT count(*) FROM records) AS n_records,
                   (SELECT count(*) FROM datasets) AS n_datasets
            """
        )
        logger.info("DB now: %s records across %s datasets · records table %s · db total %s",
                    size["n_records"], size["n_datasets"],
                    size["records_size"], size["db_size"])
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
