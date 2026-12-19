"""HTML files as sources: the kind list of sources gains 'html'."""


def upgrade(conn, upload_dir: str) -> None:
    row = conn.execute("SELECT conname FROM pg_constraint WHERE conrelid = 'sources'::regclass AND contype = 'c' "
                       "AND pg_get_constraintdef(oid) LIKE '%kind%'").fetchone()
    if row:
        conn.execute(f'ALTER TABLE sources DROP CONSTRAINT "{row[0]}"')
    conn.execute("ALTER TABLE sources ADD CONSTRAINT sources_kind_check CHECK "
                 "(kind IN ('pdf', 'url', 'repo', 'text', 'markdown', 'docx', 'csv', 'xlsx', 'html'))")
