-- Faster substring search on the JSONB payload.
--
-- pg_trgm makes `payload::text ILIKE '%foo%'` use an index instead of a
-- sequential scan. Without this the global /search endpoint scans every row
-- of every dataset.
--
-- We also add a GIN index on `lower(name)` for case-insensitive dataset lookups.

CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Trigram index for ILIKE / similarity search over the JSONB-as-text payload.
CREATE INDEX IF NOT EXISTS idx_records_payload_text_trgm
    ON records USING GIN ((payload::text) gin_trgm_ops);

-- Trigram index for dataset name / description / blob lookups.
CREATE INDEX IF NOT EXISTS idx_datasets_name_trgm
    ON datasets USING GIN (name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_datasets_source_blob_trgm
    ON datasets USING GIN (source_blob gin_trgm_ops);

-- Composite index that matches the pagination query exactly:
--   WHERE dataset_id = ? ORDER BY created_at DESC, id DESC
-- This lets Postgres satisfy both the filter and the ORDER BY without sorting.
CREATE INDEX IF NOT EXISTS idx_records_dataset_created
    ON records (dataset_id, created_at DESC, id DESC);

ANALYZE records;
ANALYZE datasets;
