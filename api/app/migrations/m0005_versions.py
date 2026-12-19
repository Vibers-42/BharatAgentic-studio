"""Task 2 (R1): agent version history. Publishing an agent stores a fixed copy (graph_versions, numbered 1, 2, 3…
per agent); graphs.published_version_id says which copy Chat and share links run, so editing the draft never
changes what users get until it is published again. A conversation remembers the version it started on
(conversations.version_id), so an old chat keeps answering the same way. Rolling back publishes an older copy
again and puts it back into the editable draft."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS graph_versions (
            id          SERIAL PRIMARY KEY,
            graph_id    INTEGER NOT NULL REFERENCES graphs(id) ON DELETE CASCADE,
            number      INTEGER NOT NULL,
            graph       JSONB NOT NULL,
            note        TEXT NOT NULL DEFAULT '',
            created_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (graph_id, number)
        )""")
    conn.execute("ALTER TABLE graphs ADD COLUMN IF NOT EXISTS published_version_id INTEGER "
                 "REFERENCES graph_versions(id) ON DELETE SET NULL")
    conn.execute("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS version_id INTEGER "
                 "REFERENCES graph_versions(id) ON DELETE SET NULL")
