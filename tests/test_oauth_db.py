"""Sign in with GitHub / Google and "connect GitHub for private repositories", against a real Postgres. GitHub and
Google are replaced by an httpx.MockTransport, so nothing leaves the test. Checks: the one-time state, new and
linked accounts, unverified emails, private-repository tokens (stored encrypted, never returned), disconnecting,
and that a GitHub token is never sent to another host on a redirect."""

import dataclasses
import os
import socket
import uuid
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from accounts import PASSWORD, Account

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL


@pytest.fixture(scope="module")
def app():
    from app.main import app as fastapi_app
    with TestClient(fastapi_app):
        yield fastapi_app


class FakeProviders:
    """Plays GitHub and Google. `people` maps an authorization code to the profile that code signs in as."""

    def __init__(self):
        self.people = {}
        self.seen = []

    def add(self, code, **profile):
        self.people[code] = profile

    def __call__(self, request: httpx.Request):
        self.seen.append((request.method, str(request.url), request.headers.get("authorization")))
        url = str(request.url)
        if url in ("https://github.com/login/oauth/access_token", "https://oauth2.googleapis.com/token"):
            code = parse_qs(request.content.decode())["code"][0]
            p = self.people.get(code)
            if not p:
                return httpx.Response(200, json={"error": "bad_verification_code"})
            return httpx.Response(200, json={"access_token": f"tok-{code}", "scope": p.get("scope", "")})
        token = (request.headers.get("authorization") or "").removeprefix("Bearer tok-")
        p = self.people.get(token)
        if not p:
            return httpx.Response(401, json={})
        if url == "https://api.github.com/user":
            return httpx.Response(200, json={"id": p["id"], "login": p["login"], "name": p.get("name")})
        if url == "https://api.github.com/user/emails":
            return httpx.Response(200, json=[{"email": p["email"], "primary": True, "verified": p.get("verified", True)}])
        if url == "https://openidconnect.googleapis.com/v1/userinfo":
            return httpx.Response(200, json={"sub": p["id"], "email": p["email"], "name": p.get("name"),
                                             "email_verified": p.get("verified", True)})
        return httpx.Response(404)


@pytest.fixture
def fake(monkeypatch):
    from app import oauth
    f = FakeProviders()
    monkeypatch.setattr(oauth, "transport", httpx.MockTransport(f))
    monkeypatch.setattr(oauth, "settings", dataclasses.replace(
        oauth.settings, github_client_id="gh-id", github_client_secret="gh-secret",
        google_client_id="go-id", google_client_secret="go-secret"))
    return f


def uid():
    return str(uuid.uuid4().int)[:12]


def go(client, provider, code, purpose="signin", state=None):
    """Start a sign-in, then come back from the provider with `code`. Returns the final redirect location."""
    r = client.get(f"/auth/oauth/{provider}/start?purpose={purpose}", follow_redirects=False)
    assert r.status_code == 302, r.text
    sent = parse_qs(urlparse(r.headers["location"]).query)
    r = client.get(f"/auth/oauth/{provider}/callback?code={code}&state={state or sent['state'][0]}", follow_redirects=False)
    assert r.status_code == 302
    return r.headers["location"], sent


def error_of(location):
    return parse_qs(urlparse(location).query).get("oauth_error", [None])[0]


def test_buttons_appear_only_when_a_provider_is_configured(app, fake, monkeypatch):
    c = TestClient(app)
    assert c.get("/auth/oauth/providers").json() == {"github": True, "google": True}
    from app import oauth
    monkeypatch.setattr(oauth, "settings", dataclasses.replace(oauth.settings, google_client_secret=""))
    assert c.get("/auth/oauth/providers").json() == {"github": True, "google": False}
    r = c.get("/auth/oauth/google/start", follow_redirects=False)
    assert error_of(r.headers["location"]) == "not_configured"


def test_new_github_user_gets_an_account_and_a_session(app, fake):
    email = f"gh-{uid()}@example.test"
    fake.add("c1", id=uid(), login="octo", name="Octo Cat", email=email)
    c = TestClient(app)
    location, sent = go(c, "github", "c1")
    assert sent["scope"] == ["read:user user:email"]  # sign-in never asks for repository access
    assert sent["redirect_uri"] == ["http://localhost:3000/api/auth/oauth/github/callback"]
    assert error_of(location) is None and location.endswith("#/app/overview")
    me = c.get("/auth/me").json()
    assert me["user"]["email"] == email and me["user"]["full_name"] == "Octo Cat"
    assert any(w["kind"] == "personal" for w in me["workspaces"])
    info = c.get("/auth/oauth/accounts").json()
    assert info["has_password"] is False
    assert info["accounts"][0]["provider"] == "github" and info["accounts"][0]["private_repos"] is False
    # signing in again with the same GitHub user finds the same account, even if its email changed
    fake.add("c1b", id=fake.people["c1"]["id"], login="octo", email=f"new-{uid()}@example.test")
    c2 = TestClient(app)
    go(c2, "github", "c1b")
    assert c2.get("/auth/me").json()["user"]["id"] == me["user"]["id"]


def test_state_must_match_and_is_used_once(app, fake):
    fake.add("c2", id=uid(), login="x", email=f"s-{uid()}@example.test")
    c = TestClient(app)
    location, _ = go(c, "github", "c2", state="forged")
    assert error_of(location) == "state"
    r = c.get("/auth/oauth/github/start", follow_redirects=False)
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    other = TestClient(app)  # a different browser (no state cookie) cannot finish this sign-in
    r = other.get(f"/auth/oauth/github/callback?code=c2&state={state}", follow_redirects=False)
    assert error_of(r.headers["location"]) == "state"
    r = c.get(f"/auth/oauth/github/callback?code=c2&state={state}", follow_redirects=False)
    assert error_of(r.headers["location"]) is None
    r = c.get(f"/auth/oauth/github/callback?code=c2&state={state}", follow_redirects=False)
    assert error_of(r.headers["location"]) == "state"  # a replay is refused


def test_cancel_at_the_provider_is_reported(app, fake):
    c = TestClient(app)
    r = c.get("/auth/oauth/google/start", follow_redirects=False)
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    r = c.get(f"/auth/oauth/google/callback?error=access_denied&state={state}", follow_redirects=False)
    assert error_of(r.headers["location"]) == "denied" and r.headers["location"].endswith("#/login")
    assert c.get("/auth/me").status_code == 401


def test_existing_account_is_linked_only_by_a_verified_email(app, fake):
    person = Account(app, "linker")
    fake.add("g-unverified", id=uid(), email=person.email, verified=False)
    c = TestClient(app)
    location, _ = go(c, "google", "g-unverified")
    assert error_of(location) == "no_email"  # never take over an account through an unverified email
    assert c.get("/auth/me").status_code == 401

    fake.add("g-ok", id=uid(), email=person.email.upper(), name="Someone Else")
    location, _ = go(c, "google", "g-ok")
    assert error_of(location) is None
    assert c.get("/auth/me").json()["user"]["id"] == person.id
    info = c.get("/auth/oauth/accounts").json()
    assert info["has_password"] is True and [a["provider"] for a in info["accounts"]] == ["google"]


def test_connect_github_keeps_an_encrypted_token_for_private_repos(app, fake):
    from app import oauth
    from app.db import get_conn
    person = Account(app, "repo_owner")
    fake.add("r1", id=uid(), login="private-dev", email=person.email, scope="repo,read:user,user:email")
    location, sent = go(person.c, "github", "r1", purpose="connect")
    assert sent["scope"] == ["repo read:user user:email"]
    assert error_of(location) is None and location.endswith("#/app/settings")
    r = person.get("/auth/oauth/accounts")
    assert r.json()["accounts"][0]["private_repos"] is True and "tok-r1" not in r.text
    assert oauth.github_token(person.id) == "tok-r1"
    with get_conn() as conn:
        stored = bytes(conn.execute("SELECT token FROM oauth_accounts WHERE user_id = %s", (person.id,)).fetchone()[0])
    assert b"tok-r1" not in stored  # encrypted at rest
    with get_conn() as conn:
        audit = conn.execute("SELECT action, target, detail::text FROM audit_log WHERE user_id = %s "
                             "ORDER BY id DESC LIMIT 1", (person.id,)).fetchone()
    assert audit[0] == "auth.github_connected" and audit[1] == "private-dev" and "tok-" not in audit[2]


def test_connect_needs_a_session_and_an_unused_github_user(app, fake):
    signed_out = TestClient(app)
    r = signed_out.get("/auth/oauth/github/start?purpose=connect", follow_redirects=False)
    assert error_of(r.headers["location"]) == "signed_out"
    a, b = Account(app, "first"), Account(app, "second")
    gh = uid()
    fake.add("t1", id=gh, login="shared", email=a.email, scope="repo")
    go(a.c, "github", "t1", purpose="connect")
    fake.add("t2", id=gh, login="shared", email=a.email, scope="repo")
    location, _ = go(b.c, "github", "t2", purpose="connect")
    assert error_of(location) == "taken"  # that GitHub user already belongs to someone else here
    assert b.get("/auth/oauth/accounts").json()["accounts"] == []


def test_the_only_way_to_sign_in_cannot_be_disconnected(app, fake):
    fake.add("d1", id=uid(), login="solo", email=f"solo-{uid()}@example.test")
    c = TestClient(app)
    go(c, "github", "d1")
    c.headers["X-CSRF-Token"] = c.get("/auth/me").json()["csrf_token"]
    assert c.delete("/auth/oauth/github").status_code == 409
    # an account made through GitHub may set a first password without a current one
    r = c.post("/auth/password", json={"new_password": PASSWORD, "confirm_password": PASSWORD})
    assert r.status_code == 200, r.text
    c.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    assert c.delete("/auth/oauth/github").status_code == 200
    assert c.get("/auth/oauth/accounts").json() == {"accounts": [], "has_password": True,
                                                   "providers": {"github": True, "google": True}}


def test_a_github_token_is_not_sent_to_another_host_on_redirect(monkeypatch):
    from app.rag import fetch
    monkeypatch.delenv("ALLOW_PRIVATE_URLS", raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(None, None, None, None, ("140.82.112.6", 443))])
    seen = []

    def handler(request):
        seen.append((request.url.host, request.headers.get("authorization")))
        if request.url.host == "api.github.com":
            return httpx.Response(302, headers={"location": "https://codeload.github.com/o/r/zip?token=one-time"})
        return httpx.Response(200, content=b"zip")
    fetch.fetch("https://api.github.com/repos/o/r/zipball", 1000, {"Authorization": "Bearer secret"},
                transport=httpx.MockTransport(handler))
    assert seen == [("api.github.com", "Bearer secret"), ("codeload.github.com", None)]


def test_repo_download_uses_the_persons_token(monkeypatch):
    from app.rag import repo
    got = {}

    def fake_fetch(url, max_bytes, headers):
        got.update(headers)
        raise repo.FetchError("HTTP 404")
    monkeypatch.setattr(repo, "fetch", fake_fetch)
    with pytest.raises(repo.RepoError, match="connected GitHub account"):
        repo.download("https://github.com/o/private-repo", "tok-mine")
    assert got["Authorization"] == "Bearer tok-mine"
    monkeypatch.setattr(repo, "settings", dataclasses.replace(repo.settings, github_token=""))
    got.clear()
    with pytest.raises(repo.RepoError, match="connect GitHub in Settings"):
        repo.download("https://github.com/o/private-repo")
    assert "Authorization" not in got
