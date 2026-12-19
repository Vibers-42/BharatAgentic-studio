"""Sign in with GitHub and Google. An account may now have no password (it signs in through a provider), so the
"active accounts need a password" rule becomes "active accounts need an email". oauth_accounts links a provider
identity to a user; a GitHub token (only kept when the person allows private-repository access) is stored
encrypted. oauth_states holds the one-time state of a sign-in that is in progress (hash only, 10 minutes)."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_active_has_login")
    conn.execute("ALTER TABLE users ADD CONSTRAINT users_active_has_login CHECK (status <> 'active' OR email IS NOT NULL)")
    conn.execute("""CREATE TABLE IF NOT EXISTS oauth_accounts (
        id          SERIAL PRIMARY KEY,
        user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        provider    TEXT NOT NULL CHECK (provider IN ('github', 'google')),
        subject     TEXT NOT NULL,
        login       TEXT,
        email       TEXT,
        scopes      TEXT NOT NULL DEFAULT '',
        token       BYTEA,
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE (provider, subject),
        UNIQUE (user_id, provider))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS oauth_states (
        state_hash  TEXT PRIMARY KEY,
        provider    TEXT NOT NULL,
        purpose     TEXT NOT NULL CHECK (purpose IN ('signin', 'connect')),
        user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now())""")
