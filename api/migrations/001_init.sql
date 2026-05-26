-- Initial schema for the CRM. Pure SQL, no ORM.
-- Run with `python -m app.db.migrate` or via the Docker entrypoint.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ---------------------------------------------------------------------------
-- Users
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT NOT NULL UNIQUE,
    full_name       TEXT,
    hashed_password TEXT,           -- null when user comes from Azure AD
    azure_oid       TEXT UNIQUE,    -- Azure object id when SSO is used
    is_active       BOOLEAN NOT NULL DEFAULT true,
    is_admin        BOOLEAN NOT NULL DEFAULT false,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Datasets: a logical dataset that originated from Azure Blob Storage
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS datasets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    source_blob     TEXT NOT NULL,           -- blob name in the container
    source_uri      TEXT,                    -- full URI (for traceability)
    description     TEXT,
    record_count    INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'pending', -- pending|imported|failed
    imported_by     UUID REFERENCES users(id) ON DELETE SET NULL,
    imported_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_blob)
);

CREATE INDEX IF NOT EXISTS idx_datasets_status ON datasets(status);

-- ---------------------------------------------------------------------------
-- Records: rows ingested from a dataset (flexible JSON payload)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS records (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id      UUID NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    external_id     TEXT,                  -- id of the row inside the source dataset (if any)
    payload         JSONB NOT NULL,        -- the actual columns of the row
    notes           TEXT,
    created_by      UUID REFERENCES users(id) ON DELETE SET NULL,
    updated_by      UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_records_dataset_id ON records(dataset_id);
CREATE INDEX IF NOT EXISTS idx_records_payload_gin ON records USING GIN (payload);

-- ---------------------------------------------------------------------------
-- updated_at trigger
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_users_updated_at') THEN
        CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON users
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_datasets_updated_at') THEN
        CREATE TRIGGER trg_datasets_updated_at BEFORE UPDATE ON datasets
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_records_updated_at') THEN
        CREATE TRIGGER trg_records_updated_at BEFORE UPDATE ON records
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    END IF;
END $$;
