"""Personal API tokens: a program calls the api with "Authorization: Bearer ba_..." and acts as the token's owner,
with the owner's roles. Only a SHA-256 digest of the token is stored; it is shown once, when it is created."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS api_tokens (
        id           SERIAL PRIMARY KEY,
        user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name         TEXT NOT NULL,
        token_hash   TEXT NOT NULL UNIQUE,
        hint         TEXT NOT NULL,
        created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
        expires_at   TIMESTAMPTZ,
        last_used_at TIMESTAMPTZ,
        revoked_at   TIMESTAMPTZ)""")
    conn.execute("CREATE INDEX IF NOT EXISTS api_tokens_user_idx ON api_tokens (user_id)")
