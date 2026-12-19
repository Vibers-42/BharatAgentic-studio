"""Share links (Phase 2, R1 and R3): a saved agent can be shared as a public link (and embedded on a website).
Anyone with the link can ask the agent questions without signing in; nothing else about the agent is shown.
Each link has its own rate limit (requests per minute). A revoked link stops working at once."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS share_links (
            id            SERIAL PRIMARY KEY,
            graph_id      INTEGER NOT NULL REFERENCES graphs(id) ON DELETE CASCADE,
            slug          TEXT NOT NULL UNIQUE,
            rate_per_min  INTEGER NOT NULL DEFAULT 30 CHECK (rate_per_min BETWEEN 1 AND 300),
            created_by    INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            revoked_at    TIMESTAMPTZ
        )""")
    # At most one active link per agent; revoked links stay for the record.
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS share_links_one_active_idx ON share_links (graph_id) "
                 "WHERE revoked_at IS NULL")
