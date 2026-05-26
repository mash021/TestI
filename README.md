# Azure CRM — FastAPI + Vue + Raw SQL

A small but realistic CRM-style application built for an interview / demo:

- **Backend**: Python **FastAPI** with **`asyncpg`** and **raw SQL** (no ORM).
- **Database**: PostgreSQL 16, schema in `api/migrations/001_init.sql`.
- **Datasets source**: **Azure Blob Storage** (with a local *mock mode* so the
  whole thing runs offline). Each blob (CSV / JSON) is ingested into the
  `datasets` + `records` tables.
- **Auth**: JWT-based login. Either local email + password **or** **Azure AD
  OAuth2** (authorization code flow via MSAL).
- **Frontend**: **Vue 3** + Vite + Pinia + Vue Router (modern UI with sidebar,
  datasets list, records table, search, pagination, CRUD modal).
- **Docker compose** to start everything with one command.

## Project layout

```
.
├── api/                       # FastAPI backend
│   ├── app/
│   │   ├── core/              # config, security, deps
│   │   ├── db/                # asyncpg pool, migration runner
│   │   ├── routers/           # auth, datasets, records
│   │   ├── schemas/           # pydantic models
│   │   ├── services/          # Azure Blob + Azure AD
│   │   └── main.py            # FastAPI app factory
│   ├── migrations/            # raw SQL migrations
│   ├── mock_datasets/         # sample CSV/JSON used when Azure is disabled
│   ├── Dockerfile
│   └── requirements.txt
├── ui/                        # Vue 3 frontend
│   ├── src/
│   │   ├── api/               # axios client + interceptors
│   │   ├── stores/            # Pinia stores (auth)
│   │   ├── router/
│   │   ├── views/             # Login, AzureCallback, Datasets, DatasetDetail
│   │   ├── components/        # RecordModal
│   │   └── assets/styles.css
│   ├── Dockerfile
│   └── package.json
└── docker-compose.yml
```

## Quick start (Docker)

```bash
docker compose up --build
```

Then open:

- UI:  http://localhost:5173
- API: http://localhost:8000/docs

**Default dev login**: `admin@example.com` / `admin123`

The mock datasets in `api/mock_datasets/` (`customers.csv`, `leads.json`)
will appear as "Available blobs" on the Datasets page. Click **Import** to
ingest them, then click the dataset name to CRUD individual records.

## Quick start (without Docker)

### Backend

```bash
cd api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# start Postgres somewhere; point DATABASE_URL at it, then:
python -m app.db.migrate

uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd ui
npm install
cp .env.example .env       # optional - points the dev proxy at the API
npm run dev
```

## Switching to real Azure

Set the following env vars on the **api** service (or in `api/.env`):

```bash
# Use real Azure AD instead of email/password
USE_AZURE_AD=true
AZURE_TENANT_ID=<tenant-id>
AZURE_CLIENT_ID=<app-registration-client-id>
AZURE_CLIENT_SECRET=<app-registration-secret>
AZURE_REDIRECT_URI=http://localhost:5173/auth/callback

# Use real Azure Blob Storage instead of local mock files
USE_AZURE_BLOB=true
AZURE_STORAGE_CONNECTION_STRING="DefaultEndpointsProtocol=https;AccountName=..."
AZURE_BLOB_CONTAINER=datasets
```

For Azure AD, register an App in *Microsoft Entra ID*, add the redirect URI
above as a **single-page application** redirect, grant the `User.Read`
delegated permission, and copy the IDs / secret into the env vars.

## How it works

### Ingestion flow

1. Frontend calls `GET /datasets/blobs`, the backend lists files in the
   configured Azure container (or the mock directory).
2. User clicks **Import**; frontend calls `POST /datasets/import` with the
   blob name.
3. Backend downloads the blob, parses it (CSV or JSON array), opens a single
   transaction and:
   - inserts a row in `datasets` (status `imported`, `record_count`),
   - inserts one row per parsed object into `records` (as `JSONB`).
4. From then on the user can CRUD records through
   `/datasets/{id}/records[...]` — every query is plain parametrised SQL in
   `app/routers/records.py`.

### Why "no ORM"?

Everything in `app/db/database.py` is a thin wrapper around an
`asyncpg.Pool`. Each route writes its own SQL with positional `$1, $2 …`
parameters, transactions are managed explicitly with `db.transaction()`. This
is intentional — it's a frequent interview talking point ("show me you can
write SQL without a framework holding your hand").

### Auth

- `POST /auth/login` — local email + password, returns a JWT.
- `GET /auth/azure/login-url` — returns the Microsoft authorize URL.
- `POST /auth/azure/callback` — exchanges the `code` for tokens via MSAL,
  upserts the user into `users` keyed by `azure_oid`, returns a JWT.
- `GET /auth/me` — current user (requires `Authorization: Bearer <jwt>`).

All protected endpoints depend on `current_user`
(`app/core/deps.py`) which validates the JWT and loads the user from
Postgres.

## API surface

| Method | Path | Purpose |
| --- | --- | --- |
| POST   | `/auth/login`                              | local login |
| GET    | `/auth/me`                                 | current user |
| GET    | `/auth/azure/login-url`                    | Azure AD authorize URL |
| POST   | `/auth/azure/callback`                     | exchange `code` for JWT |
| GET    | `/datasets/blobs`                          | list blobs in Azure (or mock) |
| GET    | `/datasets`                                | list imported datasets |
| POST   | `/datasets/import`                         | import one blob |
| GET    | `/datasets/{id}`                           | dataset detail |
| DELETE | `/datasets/{id}`                           | delete dataset + records |
| GET    | `/datasets/{id}/records?page=&search=`     | paginated records |
| POST   | `/datasets/{id}/records`                   | create record |
| GET    | `/datasets/{id}/records/{rid}`             | get one record |
| PATCH  | `/datasets/{id}/records/{rid}`             | partial update |
| DELETE | `/datasets/{id}/records/{rid}`             | delete record |

Interactive docs at <http://localhost:8000/docs>.
