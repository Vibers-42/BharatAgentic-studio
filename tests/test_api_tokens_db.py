"""Personal API tokens, against a real Postgres: shown once and stored only as a digest; a token acts as its owner
(same roles, no CSRF needed) and is refused once revoked or expired; it cannot manage tokens, change the password,
sign out or unlink accounts; another person cannot revoke it; the limit of active tokens; and the audit log entry."""

import os

import pytest
from fastapi.testclient import TestClient

from accounts import Account

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL


@pytest.fixture(scope="module")
def app():
    from app.main import app as fastapi_app
    with TestClient(fastapi_app):
        yield fastapi_app


def program(app, token):
    """A client with no cookie and no CSRF token, only the Authorization header."""
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {token}"
    return c


def test_token_is_shown_once_and_acts_as_its_owner(app):
    from app.db import get_conn
    owner = Account(app, "tok_owner")
    r = owner.post("/auth/tokens", json={"name": "reports", "days": 30})
    assert r.status_code == 201, r.text
    token = r.json()["token"]
    assert token.startswith("ba_") and r.json()["hint"].startswith("ba_")
    listed = owner.get("/auth/tokens")
    assert listed.status_code == 200 and token not in listed.text and listed.json()[0]["name"] == "reports"
    with get_conn() as conn:
        assert not conn.execute("SELECT 1 FROM api_tokens WHERE token_hash = %s OR hint = %s", (token, token)).fetchone()

    bot = program(app, token)
    me = bot.get("/auth/me")
    assert me.status_code == 200 and me.json()["user"]["email"] == owner.email
    assert bot.get(f"/projects/{owner.project}/sources").status_code == 200
    # A change without any CSRF token works with a token (a browser never attaches it on its own) ...
    made = bot.post("/projects", json={"org_id": owner.personal, "name": "Made by a program"})
    assert made.status_code in (200, 201), made.text
    # ... but not with a session cookie alone.
    cookie_only = TestClient(app)
    cookie_only.cookies.update(owner.c.cookies)
    assert cookie_only.post("/projects", json={"org_id": owner.personal, "name": "x"}).status_code == 403
    assert owner.get("/auth/tokens").json()[0]["last_used_at"] is not None


def test_token_cannot_manage_the_account(app):
    owner = Account(app, "tok_limits")
    bot = program(app, owner.post("/auth/tokens", json={"name": "ci"}).json()["token"])
    for method, path, body in (("get", "/auth/tokens", None), ("post", "/auth/tokens", {"name": "more"}),
                               ("delete", "/auth/tokens/1", None), ("post", "/auth/logout", None),
                               ("post", "/auth/password", {"current_password": "x", "new_password": "Newpassword1",
                                                            "confirm_password": "Newpassword1"}),
                               ("delete", "/auth/oauth/github", None)):
        r = getattr(bot, method)(path, **({"json": body} if body else {}))
        assert r.status_code == 403, (path, r.status_code)


def test_revoked_wrong_or_expired_tokens_are_refused(app):
    from app.db import get_conn
    owner, other = Account(app, "tok_rev"), Account(app, "tok_other")
    created = owner.post("/auth/tokens", json={"name": "old", "days": None}).json()
    assert created["expires_at"] is None
    assert other.delete(f"/auth/tokens/{created['id']}").status_code == 404  # not theirs
    assert program(app, created["token"]).get("/auth/me").status_code == 200
    assert owner.delete(f"/auth/tokens/{created['id']}").status_code == 204
    r = program(app, created["token"]).get("/auth/me")
    assert r.status_code == 401 and "not valid" in r.json()["detail"]
    assert program(app, "ba_made_up").get("/auth/me").status_code == 401
    assert program(app, "not-a-token").get("/auth/me").status_code == 401

    second = owner.post("/auth/tokens", json={"name": "short"}).json()
    with get_conn() as conn:
        conn.execute("UPDATE api_tokens SET expires_at = now() - interval '1 minute' WHERE id = %s", (second["id"],))
    assert program(app, second["token"]).get("/auth/me").status_code == 401
    assert all(t["id"] != second["id"] for t in owner.get("/auth/tokens").json())


def test_active_token_limit_and_audit(app):
    from app.db import get_conn
    owner = Account(app, "tok_many")
    ids = [owner.post("/auth/tokens", json={"name": f"t{i}"}).json()["id"] for i in range(10)]
    r = owner.post("/auth/tokens", json={"name": "eleventh"})
    assert r.status_code == 409
    owner.delete(f"/auth/tokens/{ids[0]}")
    assert owner.post("/auth/tokens", json={"name": "eleventh"}).status_code == 201
    with get_conn() as conn:
        actions = [r[0] for r in conn.execute("SELECT action FROM audit_log WHERE user_id = %s", (owner.me["user"]["id"],))]
    assert "auth.api_token_created" in actions and "auth.api_token_revoked" in actions
