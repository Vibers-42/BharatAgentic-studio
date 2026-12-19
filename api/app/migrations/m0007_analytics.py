"""Task 4 (R3): one row per question asked in chat or on a share link, for the Analytics page. The question is
stored with personal data already masked. outcome: answered, refused (the documents do not cover it), blocked
(guardrails), direct (answered without the documents) or error. Builder test runs on the canvas are not logged."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS question_log (
            id           BIGSERIAL PRIMARY KEY,
            project_id   INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            graph_id     INTEGER REFERENCES graphs(id) ON DELETE SET NULL,
            channel      TEXT NOT NULL CHECK (channel IN ('chat', 'share')),
            question     TEXT NOT NULL,
            language     TEXT,
            outcome      TEXT NOT NULL CHECK (outcome IN ('answered', 'refused', 'blocked', 'direct', 'error')),
            block_rule   TEXT,
            masked       TEXT[] NOT NULL DEFAULT '{}',
            model        TEXT,
            response_ms  INTEGER,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    conn.execute("CREATE INDEX IF NOT EXISTS question_log_project_idx ON question_log (project_id, created_at)")
