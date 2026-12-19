"""Hybrid search: a full-text index on chunk text next to the vector index. The 'simple' configuration (no stemming,
no stop words) works for any language and keeps codes and numbers like ORD-1002 or 450 as they are."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("ALTER TABLE chunks ADD COLUMN IF NOT EXISTS tsv tsvector "
                 "GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED")
    conn.execute("CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING GIN (tsv)")
