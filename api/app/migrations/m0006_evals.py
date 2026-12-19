"""Task 3 (R2): evaluation of an agent with a test set generated from its own documents. eval_sets keeps the
generated questions (so a run can be repeated on the same set); eval_runs keeps one run's progress, every answer
with its verdict, and the final scores (accuracy, faithfulness, refusal rate, Telugu retrieval, answer time)."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS eval_sets (
            id          SERIAL PRIMARY KEY,
            graph_id    INTEGER NOT NULL REFERENCES graphs(id) ON DELETE CASCADE,
            project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            created_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            cases       JSONB NOT NULL
        )""")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS eval_runs (
            id          SERIAL PRIMARY KEY,
            graph_id    INTEGER NOT NULL REFERENCES graphs(id) ON DELETE CASCADE,
            set_id      INTEGER REFERENCES eval_sets(id) ON DELETE CASCADE,
            created_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
            status      TEXT NOT NULL CHECK (status IN ('generating', 'running', 'done', 'failed')),
            done        INTEGER NOT NULL DEFAULT 0,
            total       INTEGER NOT NULL DEFAULT 0,
            model       TEXT,
            judge       TEXT,
            metrics     JSONB,
            results     JSONB NOT NULL DEFAULT '[]',
            error       TEXT,
            started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            finished_at TIMESTAMPTZ
        )""")
    conn.execute("CREATE INDEX IF NOT EXISTS eval_runs_graph_idx ON eval_runs (graph_id, started_at DESC)")
