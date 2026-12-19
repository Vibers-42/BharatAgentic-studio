"""MCP servers added from the screen: each belongs to one project. The optional access token is stored encrypted
(the same key as database passwords). tools_cache keeps the tool list from the last successful check."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS mcp_servers (
        id          SERIAL PRIMARY KEY,
        project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        name        TEXT NOT NULL,
        url         TEXT NOT NULL,
        token       BYTEA,
        tools_cache JSONB NOT NULL DEFAULT '[]'::jsonb,
        last_error  TEXT,
        checked_at  TIMESTAMPTZ,
        created_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE (project_id, name))""")
