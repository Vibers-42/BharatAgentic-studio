"""Memory for long chats: a short running summary of the messages that have dropped out of the recent window."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS summary TEXT NOT NULL DEFAULT ''")
    conn.execute("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS summary_upto BIGINT NOT NULL DEFAULT 0")
