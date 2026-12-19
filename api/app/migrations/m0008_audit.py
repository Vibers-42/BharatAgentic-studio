"""Task 5 (R4): the audit log. One row per critical action (sign-in, members, documents, databases, share links,
versions, approvals, spend limits...): who, when, what, on which target, and whether it was allowed or denied.
Never holds passwords, tokens or document text."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id          BIGSERIAL PRIMARY KEY,
            org_id      INTEGER REFERENCES organizations(id) ON DELETE CASCADE,
            project_id  INTEGER REFERENCES projects(id) ON DELETE SET NULL,
            user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
            action      TEXT NOT NULL,
            outcome     TEXT NOT NULL DEFAULT 'ok' CHECK (outcome IN ('ok', 'denied', 'failed')),
            target      TEXT,
            detail      JSONB NOT NULL DEFAULT '{}',
            ip          TEXT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    conn.execute("CREATE INDEX IF NOT EXISTS audit_org_idx ON audit_log (org_id, created_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS audit_user_idx ON audit_log (user_id, created_at DESC)")
