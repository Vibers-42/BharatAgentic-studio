"""Archiving agents: an archived agent is hidden from lists, cannot be run from chat and its share links stop
answering, but nothing is deleted and it can be restored."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("ALTER TABLE graphs ADD COLUMN IF NOT EXISTS archived_at TIMESTAMPTZ")
