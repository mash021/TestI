-- Performance round 2: combined dataset + trigram index.
--
-- The plain trigram index (003) speeds up GLOBAL search ("find Sara across
-- every dataset") but for a SCOPED search ("find Sara inside dataset X") the
-- planner has to choose either:
--   * the trigram index → scan thousands of matches, recheck dataset_id (slow)
--   * the dataset_id btree → scan 100k rows, filter by ILIKE (slow)
--
-- btree_gin lets us put a btree column (dataset_id) into the same GIN index as
-- the trigram. The planner can now use both predicates from a single index
-- scan — typically 5-10× faster on per-dataset searches.

CREATE EXTENSION IF NOT EXISTS btree_gin;

CREATE INDEX IF NOT EXISTS idx_records_ds_payload_trgm
    ON records USING GIN (dataset_id, (payload::text) gin_trgm_ops);

ANALYZE records;
