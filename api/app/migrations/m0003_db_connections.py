"""Database connections (PRD FR-11, FR-25 to FR-29): a project can connect a SQLite file or a PostgreSQL database
that its agents query through the Database tool. Credentials are stored encrypted (secret); summary is the safe,
password-free description shown in the app. Writes are off unless allow_write is set, and even then every write
waits for a person to approve it."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS db_connections (
            id             SERIAL PRIMARY KEY,
            project_id     INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            name           TEXT NOT NULL,
            engine         TEXT NOT NULL CHECK (engine IN ('sqlite', 'postgres')),
            secret         BYTEA NOT NULL,
            summary        TEXT NOT NULL,
            allow_write    BOOLEAN NOT NULL DEFAULT false,
            allowed_tables TEXT[],
            row_limit      INTEGER NOT NULL DEFAULT 50 CHECK (row_limit BETWEEN 1 AND 500),
            schema_cache   JSONB,
            last_error     TEXT,
            last_tested_at TIMESTAMPTZ,
            created_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    conn.execute("CREATE INDEX IF NOT EXISTS db_connections_project_idx ON db_connections (project_id)")
