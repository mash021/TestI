# Azure CRM — FastAPI + Vue + Raw SQL
<img width="1456" height="825" alt="image" src="https://github.com/user-attachments/assets/aa883998-5cfb-4ed7-b763-209d979a911f" />


A small but production-grade CRM-style application:

- **Backend**: Python **FastAPI** with **`asyncpg`** and **raw SQL** (no ORM).
  Structured JSON logging, request-id propagation, security headers, rate
  limiting, refresh tokens, versioned migrations, retry with exponential
  back-off for Azure, gunicorn + uvicorn workers (multi-worker), multi-stage
  non-root image, GZip compression.
- **Database**: PostgreSQL 16, schema in `api/migrations/*.sql`,
  tracked via `schema_migrations` with sha256 checksums. Includes
  `pg_trgm` + `btree_gin` extensions for sub-15ms substring search on
  millions of JSONB rows.
- **Datasets source**: **Azure Blob Storage** (with a local mock so the whole
  thing runs offline). Each blob (CSV / JSON) is ingested into the `datasets`
  + `records` tables (`records.payload` is `JSONB` so any schema works).
- **Auth**: JWT access + refresh. Either local email + password (bcrypt,
  password complexity, login rate-limit) **or** Azure AD OAuth2 (MSAL).
- **Frontend**: Vue 3 + Vite + Pinia + Vue Router, built as a static SPA and
  served by nginx in production. Toast notifications, transparent token
  refresh, icon-only actions, pipeline-flow dashboard, global free-text
  search **and** a structured advanced-filter builder.
- **Search**:
  - Global `/search?q=` across all datasets + JSONB records with highlighted
    snippets, trigram-accelerated.
  - **Advanced filter** `POST /search/advanced` with structured rules
    (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `contains`, `starts_with`,
    `ends_with`, `in`, `between`, `exists`, `is_null`) — injection-safe and
    index-friendly.
- **Deployment**: separate dev (`docker-compose.yml`) and prod
  (`docker-compose.prod.yml`) stacks. The prod stack adds an nginx reverse
  proxy in front (TLS-ready, request-id, login rate-limit, JSON access log).
- **CI**: GitHub Actions runs ruff lint + format check, full pytest suite
  against Postgres, and a Docker build smoke test.

## Project layout

```
.
├── api/                          # FastAPI backend
│   ├── app/
│   │   ├── core/                 # config, security, logging, middleware, errors, rate_limit, deps
│   │   ├── db/                   # asyncpg pool, versioned migration runner
│   │   ├── routers/              # auth, datasets, records, search, stats, health
│   │   ├── schemas/              # pydantic models (incl. AdvancedSearchRequest)
│   │   ├── services/             # azure_blob (+retry), azure_ad (MSAL), filter_builder
│   │   └── main.py               # FastAPI app factory
│   ├── migrations/               # raw SQL migrations
│   │   ├── 000_meta.sql          # schema_migrations tracker
│   │   ├── 001_init.sql          # base tables + base indexes
│   │   ├── 003_search_indexes.sql# pg_trgm + GIN trigram on payload::text
│   │   └── 004_perf_indexes.sql  # btree_gin composite (dataset_id + trgm)
│   ├── scripts/seed_data.py      # COPY-FROM bulk data generator for load testing
│   ├── mock_datasets/            # sample CSV/JSON used when Azure Blob is disabled
│   ├── tests/                    # pytest unit + integration suite
│   ├── Dockerfile                # multi-stage, non-root, gunicorn+uvicorn
│   ├── pyproject.toml            # ruff config
│   ├── pytest.ini
│   └── requirements.txt
├── ui/                           # Vue 3 frontend
│   ├── src/
│   │   ├── api/                  # axios client with refresh-token retry + toast on 5xx
│   │   ├── stores/               # auth, toast (Pinia)
│   │   ├── router/
│   │   ├── views/                # Login, AzureCallback, AppShell, Datasets, DatasetDetail, Search
│   │   ├── components/           # Icon, RecordModal, ToastContainer, PipelineFlow
│   │   └── assets/styles.css
│   ├── Dockerfile                # multi-stage (vite build -> nginx)
│   ├── nginx.conf                # SPA fallback, caching, security headers
│   └── package.json
├── deploy/
│   └── nginx/nginx.conf          # outer reverse proxy (TLS-ready)
├── docker-compose.yml            # dev (volume-mounted, tuned Postgres, multi-worker)
├── docker-compose.prod.yml       # prod (built images, env file, rate-limit, JSON logs)
├── .env.prod.example
├── .github/workflows/ci.yml      # lint, test, docker build
└── .pre-commit-config.yaml
```

## Development

One command, no host dependencies beyond Docker:

```bash
docker compose up --build
```

- UI:  http://localhost:5173 (Vite dev server with HMR)
- API: http://localhost:8000/docs (interactive Swagger)
- Default dev login: `admin@example.com` / `admin123`

The mock blobs in `api/mock_datasets/` (`customers.csv`, `leads.json`)
appear under *Available sources* on the **Datasets** page. Click **Import**
to ingest, then open the dataset and CRUD individual records, use the
sidebar free-text search, or open **Advanced filters** on the Search page
to build structured queries.

### Running tests locally

```bash
cd api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# unit tests (no infrastructure)
pytest tests/test_unit.py

# integration tests (needs a running Postgres)
docker run --rm -d -p 5432:5432 \
  -e POSTGRES_USER=crm -e POSTGRES_PASSWORD=crm -e POSTGRES_DB=crm \
  --name crm-test-db postgres:16-alpine
TEST_DATABASE_URL=postgresql://crm:crm@localhost:5432/crm pytest
```

### Lint / format

```bash
cd api
ruff check .
ruff format .
```

Set up `pre-commit install` once and the same checks run on every commit.

## Production

The production stack uses built images, no bind mounts, gunicorn workers,
nginx serving the SPA, and an outer nginx reverse proxy.

```bash
cp .env.prod.example .env.prod
$EDITOR .env.prod          # fill in real secrets

docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

Then visit `http://<host>` (or the port you set in `PROXY_PORT`). The
proxy terminates HTTP on port 80; put your TLS terminator (Cloudflare,
AWS ALB, Caddy, …) in front of it, or extend
`deploy/nginx/nginx.conf` with a 443 server block + cert paths.

### Production safety nets

The app **refuses to boot** in `APP_ENV=prod` if any of the following are
true:

- `JWT_SECRET` is empty / default
- `DEBUG=true`
- `CORS_ORIGINS=*`
- `TRUSTED_HOSTS=*`
- Azure AD enabled but credentials missing
- Azure Blob enabled but no connection string

This is the `validate_for_env` model validator in `app/core/config.py`.

### Health checks

- `GET /healthz` — liveness, returns 200 if the process is up
- `GET /readyz` — readiness, pings the DB and returns 503 if it can't

Both are wired into the API container's `HEALTHCHECK` directive and are
suitable for Kubernetes probes as-is.

### Switching to real Azure

Set `USE_AZURE_AD=true` and `USE_AZURE_BLOB=true` plus the corresponding
credentials in `.env.prod`. The retry policy for Blob (`tenacity`,
exponential back-off, up to `AZURE_MAX_RETRIES` attempts) is automatic.

For Azure AD: register an App in **Microsoft Entra ID**, add
`https://<your-host>/auth/callback` as an SPA redirect URI, grant the
`User.Read` delegated permission, and paste the IDs / secret into the env
file.

## API surface

| Method | Path | Purpose |
| --- | --- | --- |
| GET    | `/healthz`                                     | liveness probe |
| GET    | `/readyz`                                      | readiness probe (pings DB) |
| POST   | `/auth/login`                                  | local login (rate-limited) |
| POST   | `/auth/refresh`                                | exchange refresh for new access token |
| GET    | `/auth/me`                                     | current user |
| GET    | `/auth/azure/login-url`                        | Azure AD authorize URL |
| POST   | `/auth/azure/callback`                         | exchange `code` for tokens (rate-limited) |
| GET    | `/datasets/blobs`                              | list blobs in Azure (or mock) |
| GET    | `/datasets`                                    | list imported datasets |
| POST   | `/datasets/import`                             | import one blob |
| GET    | `/datasets/{id}`                               | dataset detail |
| DELETE | `/datasets/{id}`                               | delete dataset (cascades) |
| GET    | `/datasets/{id}/records?page=&search=`         | paginated records |
| POST   | `/datasets/{id}/records`                       | create record |
| GET    | `/datasets/{id}/records/{rid}`                 | get one record |
| PATCH  | `/datasets/{id}/records/{rid}`                 | partial update |
| DELETE | `/datasets/{id}/records/{rid}`                 | delete record |
| GET    | `/search?q=&limit=`                            | cross-dataset free-text search with snippets |
| POST   | `/search/advanced`                             | structured filter API (see below) |
| GET    | `/search/fields?dataset_id=`                   | discover JSON keys + types for UI autocomplete |
| GET    | `/stats`                                       | dashboard counters (TTL-cached, uses pg_class.reltuples) |

Every response carries an `x-request-id` header. Errors follow:

```json
{
  "error": {
    "code": "http_404",
    "message": "Dataset not found",
    "request_id": "ab12cd34…"
  }
}
```

### Advanced filter

`POST /search/advanced` accepts a structured rule set instead of free-text:

```json
{
  "dataset_id": "uuid or null for global",
  "filters": [
    {"field": "stage", "op": "eq", "value": "qualified"},
    {"field": "probability", "op": "gte", "value": 50},
    {"field": "industry", "op": "in", "values": ["Biotech", "Fintech"]}
  ],
  "match": "all",
  "sort": [{"field": "value", "dir": "desc"}],
  "limit": 50,
  "include_total": true
}
```

Supported ops: `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `contains`,
`starts_with`, `ends_with`, `in`, `between`, `exists`, `not_exists`,
`is_null`. The builder folds multiple `eq` rules into a single
`payload @> jsonb` containment so the GIN payload index serves the whole
predicate in one shot.

**Injection-safe by construction**

- Field names are validated against
  `^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$` before reaching SQL.
- Values are *always* bound as positional parameters (`$1, $2, …`).
- Numeric operators cast to `numeric` and validate the input type.

The endpoint echoes back `sql_preview` (without secrets) and `took_ms` so
the UI filter builder can show the resulting query for transparency /
debugging.

## Performance

The stack is tuned for low single-digit-millisecond reads on
**~1.2M records** on a developer laptop. See
[`docs/performance`](#performance-notes) below for the numbers.

### Indexes

| Index | Why |
| --- | --- |
| `idx_records_dataset_id` (btree) | basic filter by dataset |
| `idx_records_dataset_created` (btree, composite, DESC) | matches `ORDER BY created_at DESC, id DESC`, planner skips the Sort |
| `idx_records_payload_gin` (jsonb GIN) | `payload @> jsonb` containment, O(log n) equality |
| `idx_records_payload_text_trgm` (GIN, `pg_trgm`) | fast `ILIKE '%foo%'` on `payload::text` |
| `idx_records_ds_payload_trgm` (GIN, `btree_gin`) | combined `dataset_id` + trigram — one index serves per-dataset substring search |
| `idx_datasets_name_trgm`, `idx_datasets_source_blob_trgm` | trigram for dataset name/blob lookups |

### Postgres tuning (`docker-compose.yml`)

```yaml
postgres
-c shared_buffers=512MB
-c effective_cache_size=2GB
-c work_mem=32MB
-c maintenance_work_mem=256MB
-c random_page_cost=1.1
-c effective_io_concurrency=200
-c max_connections=200
-c jit=off
```

Default `work_mem=4MB` was the single biggest source of disk-spilled sorts
on 100k+ row scans.

### Application

- `WEB_CONCURRENCY=4` gunicorn workers (uvicorn worker class), each with an
  asyncpg pool sized 4–20.
- asyncpg pool with `statement_cache_size=256` so hot prepared statements
  are re-used across requests.
- `asyncio.gather` to run independent queries in parallel (count + select).
- `GZipMiddleware` (≥1KB, level 5) — JSONB record payloads compress 5×.
- `/stats` is TTL-cached for 5s with stampede protection; counts use
  `pg_class.reltuples` (O(1)) instead of `count(*)` (O(n)).
- Per-dataset record count is read from the cached `record_count` column
  on `datasets`, transactionally maintained on insert/delete.

### Benchmarks at 1.2M records

| Endpoint | Latency |
| --- | --- |
| `/stats` | 2 ms |
| `/datasets` | 3 ms |
| records page 1 | 3 ms |
| records page 500 (deep) | 10 ms |
| records page 3000 (very deep) | 35 ms |
| `/search?q=Sarah` | 5 ms |
| `/datasets/{id}/records?search=Sara` | 15 ms |
| `POST /search/advanced` (eq + gte + in) | 20 ms |

Concurrent throughput (`ab`, zero failures):

| Scenario | RPS |
| --- | --- |
| `/stats`, 50 concurrent | 1,952 req/s |
| records page 1, 10 concurrent | 676 req/s |
| `/search?q=Sarah`, 20 concurrent | 429 req/s |
| dataset-scoped search, 10 concurrent | 251 req/s |

### Load testing

```bash
# Generates synthetic customers / leads / events / orders via COPY FROM
# (binary stream, 5-10× faster than INSERT executemany).
docker compose exec api python -m scripts.seed_data \
  --datasets 5 --records 100000 --batch 10000

# Hammer an endpoint with apache-bench
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"admin123"}' | jq -r .access_token)
ab -n 1000 -c 50 -H "Authorization: Bearer $TOKEN" http://localhost:8000/stats
```

## Why "no ORM"?

The entire database layer (`app/db/database.py`) is a thin wrapper around
an `asyncpg.Pool`. Each route writes its own parametrised SQL
(`$1, $2, …`), transactions are managed explicitly with
`async with db.transaction()`, JSONB is the dynamic column for record
payloads, and migrations are plain `.sql` files tracked by a checksum
table. This makes both behaviour and performance characteristics very
explicit — useful both for interview discussions and for production
debugging.

## Next bottlenecks (beyond ~10M rows)

The current setup scales comfortably to single-millions of records on
modest hardware. Past that point the next levers are:

- **PgBouncer** in front of Postgres for connection multiplexing
- **Redis** cache for hot reads (datasets list, schemas, /stats)
- **Table partitioning** on `records` by `dataset_id` (or month)
- **Materialised views** for dashboard aggregates, refreshed on a schedule
- **Read replicas** + read/write split at the app layer
- **tsvector + GIN** for proper full-text ranking (currently trigram only)
- Background ingest via Celery / Arq for very large Azure blobs
