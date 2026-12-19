"""MongoDB connections: the engine list of db_connections gains 'mongodb'."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("ALTER TABLE db_connections DROP CONSTRAINT IF EXISTS db_connections_engine_check")
    conn.execute("ALTER TABLE db_connections ADD CONSTRAINT db_connections_engine_check "
                 "CHECK (engine IN ('sqlite', 'postgres', 'mysql', 'mongodb'))")
