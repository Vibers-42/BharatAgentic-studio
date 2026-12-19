"""Sign in with GitHub or Google (OAuth 2.0 authorization code flow), and "connect GitHub" for private repositories.

Safety rules:
- A random one-time `state` ties the provider's answer to the browser that started it: its hash is kept in
  oauth_states for 10 minutes and the value itself in an HttpOnly cookie; both must match, and it is used once.
- An existing account is only linked when the provider says the email is verified.
- Sign-in asks GitHub only for the profile and email. Private-repository access ("repo" scope) is asked for
  separately, by a signed-in person, and that token is stored encrypted (the same key as saved database passwords).
- Tokens never appear in responses, logs or the audit log.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from . import databases
from .config import settings
from .db import get_conn

STATE_COOKIE = "ba_oauth_state"
STATE_MINUTES = 10
TIMEOUT_S = 15

# Tests replace this with an httpx.MockTransport, so no test talks to GitHub or Google.
transport: httpx.BaseTransport | None = None


class OAuthError(Exception):
    """`code` is a short reason the sign-in page can show in the person's language."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


@dataclass(frozen=True)
class Provider:
    name: str
    authorize_url: str
    token_url: str
    signin_scope: str
    connect_scope: str = ""

    @property
    def client_id(self) -> str:
        return getattr(settings, f"{self.name}_client_id")

    @property
    def client_secret(self) -> str:
        return getattr(settings, f"{self.name}_client_secret")

    @property
    def enabled(self) -> bool:
        return bool(self.client_id and self.client_secret)

    @property
    def redirect_uri(self) -> str:
        return f"{settings.public_url}/api/auth/oauth/{self.name}/callback"


PROVIDERS = {
    "github": Provider("github", "https://github.com/login/oauth/authorize", "https://github.com/login/oauth/access_token",
                       signin_scope="read:user user:email", connect_scope="repo read:user user:email"),
    "google": Provider("google", "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
                       signin_scope="openid email profile"),
}


@dataclass(frozen=True)
class Profile:
    provider: str
    subject: str        # the provider's permanent user id (never the email, which can change)
    email: str | None   # only set when the provider says it is verified
    name: str
    login: str | None
    token: str
    scopes: str


def provider(name: str) -> Provider:
    p = PROVIDERS.get(name)
    if not p:
        raise OAuthError("unknown_provider")
    if not p.enabled:
        raise OAuthError("not_configured")
    return p


def enabled_providers() -> dict:
    return {name: p.enabled for name, p in PROVIDERS.items()}


def _hash(state: str) -> str:
    return hashlib.sha256(state.encode()).hexdigest()


# ---------- step 1: send the person to the provider ----------

def start(name: str, purpose: str, user_id: int | None) -> tuple[str, str]:
    """Return (provider URL to redirect to, state for the cookie)."""
    p = provider(name)
    if purpose == "connect" and not p.connect_scope:
        raise OAuthError("unknown_provider")
    state = secrets.token_urlsafe(32)
    with get_conn() as conn:
        conn.execute("DELETE FROM oauth_states WHERE created_at < now() - make_interval(mins => %s)", (STATE_MINUTES,))
        conn.execute("INSERT INTO oauth_states (state_hash, provider, purpose, user_id) VALUES (%s, %s, %s, %s)",
                     (_hash(state), name, purpose, user_id))
    params = {"client_id": p.client_id, "redirect_uri": p.redirect_uri, "state": state, "response_type": "code",
              "scope": p.connect_scope if purpose == "connect" else p.signin_scope}
    if name == "github":
        params["allow_signup"] = "true"
    else:
        params["prompt"] = "select_account"
    return f"{p.authorize_url}?{urlencode(params)}", state


def take_state(name: str, state: str | None, cookie: str | None) -> dict:
    """Check the returned state against the cookie and the stored hash, and use it up. Returns purpose and user_id."""
    if not state or not cookie or not hmac.compare_digest(state, cookie):
        raise OAuthError("state")
    with get_conn() as conn:
        row = conn.execute(
            "DELETE FROM oauth_states WHERE state_hash = %s AND provider = %s "
            "AND created_at > now() - make_interval(mins => %s) RETURNING purpose, user_id",
            (_hash(state), name, STATE_MINUTES)).fetchone()
    if not row:
        raise OAuthError("state")
    return {"purpose": row[0], "user_id": row[1]}


# ---------- step 2: the provider sends the person back with a code ----------

def _client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_S, transport=transport, follow_redirects=False,
                        headers={"User-Agent": "BharatAgent-Studio"})


def exchange(name: str, code: str) -> Profile:
    p = provider(name)
    if not code:
        raise OAuthError("denied")
    try:
        with _client() as c:
            r = c.post(p.token_url, headers={"Accept": "application/json"},
                       data={"client_id": p.client_id, "client_secret": p.client_secret, "code": code,
                             "redirect_uri": p.redirect_uri, "grant_type": "authorization_code"})
            data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            token = data.get("access_token")
            if r.status_code != 200 or not token:
                raise OAuthError("exchange", f"token endpoint said {r.status_code} {data.get('error', '')}")
            return _github_profile(c, token, data) if name == "github" else _google_profile(c, token, data)
    except httpx.HTTPError as exc:
        raise OAuthError("network", type(exc).__name__) from exc


def _github_profile(c: httpx.Client, token: str, data: dict) -> Profile:
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    u = c.get("https://api.github.com/user", headers=h)
    if u.status_code != 200:
        raise OAuthError("profile", f"github /user {u.status_code}")
    user = u.json()
    email = None
    e = c.get("https://api.github.com/user/emails", headers=h)
    if e.status_code == 200:
        verified = [x for x in e.json() if x.get("verified") and x.get("email")]
        primary = [x for x in verified if x.get("primary")]
        email = (primary or verified or [{}])[0].get("email")
    return Profile("github", str(user["id"]), email, (user.get("name") or user.get("login") or "").strip(),
                   user.get("login"), token, data.get("scope", "").replace(",", " "))


def _google_profile(c: httpx.Client, token: str, data: dict) -> Profile:
    u = c.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {token}"})
    if u.status_code != 200:
        raise OAuthError("profile", f"google userinfo {u.status_code}")
    info = u.json()
    verified = info.get("email_verified") in (True, "true")
    return Profile("google", str(info["sub"]), info.get("email") if verified else None,
                   (info.get("name") or "").strip(), None, token, data.get("scope", ""))


# ---------- step 3: find, link or create the account ----------

def _keep_token(profile: Profile) -> bytes | None:
    """Only a GitHub token that can read private repositories is worth keeping; nothing else is stored."""
    if profile.provider == "github" and "repo" in profile.scopes.split():
        return databases.encrypt({"token": profile.token})
    return None


def _save_identity(conn, user_id: int, profile: Profile, replace_token: bool) -> None:
    token = _keep_token(profile)
    conn.execute(
        """INSERT INTO oauth_accounts (user_id, provider, subject, login, email, scopes, token)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (provider, subject) DO UPDATE SET login = EXCLUDED.login, email = EXCLUDED.email,
               scopes = CASE WHEN %s THEN EXCLUDED.scopes ELSE oauth_accounts.scopes END,
               token = CASE WHEN %s THEN EXCLUDED.token ELSE oauth_accounts.token END, updated_at = now()""",
        (user_id, profile.provider, profile.subject, profile.login, profile.email, profile.scopes, token,
         replace_token or token is not None, replace_token or token is not None))


def sign_in(profile: Profile, create_account) -> tuple[int, str]:
    """Return (user id, how): how is "existing", "linked" or "created". create_account(name, email) makes a new
    account with its personal workspace (the same as registering) and returns its id."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT u.id, u.status FROM oauth_accounts a JOIN users u ON u.id = a.user_id "
            "WHERE a.provider = %s AND a.subject = %s", (profile.provider, profile.subject)).fetchone()
        if row:
            if row[1] != "active":
                raise OAuthError("disabled")
            _save_identity(conn, row[0], profile, replace_token=False)
            return row[0], "existing"
        if not profile.email:
            raise OAuthError("no_email")
        row = conn.execute("SELECT id, status FROM users WHERE lower(email) = lower(%s)", (profile.email,)).fetchone()
        if row:
            if row[1] != "active":
                raise OAuthError("disabled")
            if conn.execute("SELECT 1 FROM oauth_accounts WHERE user_id = %s AND provider = %s",
                            (row[0], profile.provider)).fetchone():
                raise OAuthError("other_account")  # this account is already linked to a different GitHub/Google user
            _save_identity(conn, row[0], profile, replace_token=False)
            return row[0], "linked"
    uid = create_account(profile.name or profile.email.split("@")[0], profile.email)
    with get_conn() as conn:
        _save_identity(conn, uid, profile, replace_token=False)
    return uid, "created"


def connect(user_id: int, profile: Profile) -> None:
    """A signed-in person allowed private-repository access: link this GitHub user to them and keep the token."""
    with get_conn() as conn:
        owner = conn.execute("SELECT user_id FROM oauth_accounts WHERE provider = %s AND subject = %s",
                             (profile.provider, profile.subject)).fetchone()
        if owner and owner[0] != user_id:
            raise OAuthError("taken")  # this GitHub user signs in to a different account here
        mine = conn.execute("SELECT subject FROM oauth_accounts WHERE user_id = %s AND provider = %s",
                            (user_id, profile.provider)).fetchone()
        if mine and mine[0] != profile.subject:
            raise OAuthError("other_account")
        _save_identity(conn, user_id, profile, replace_token=True)


# ---------- what the rest of the app uses ----------

def accounts(user_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT provider, login, email, scopes, token IS NOT NULL, created_at FROM oauth_accounts "
                            "WHERE user_id = %s ORDER BY provider", (user_id,)).fetchall()
    return [{"provider": r[0], "login": r[1], "email": r[2], "private_repos": bool(r[4] and "repo" in r[3].split()),
             "connected_at": r[5].isoformat()} for r in rows]


def github_token(user_id: int | None) -> str | None:
    """This person's GitHub token with private-repository access, or None."""
    if not user_id:
        return None
    with get_conn() as conn:
        row = conn.execute("SELECT token FROM oauth_accounts WHERE user_id = %s AND provider = 'github' "
                           "AND token IS NOT NULL", (user_id,)).fetchone()
    if not row:
        return None
    try:
        return databases.decrypt(row[0]).get("token")
    except Exception:  # the encryption key changed: act as if not connected
        return None


def disconnect(user_id: int, name: str, has_password: bool) -> None:
    with get_conn() as conn:
        others = conn.execute("SELECT count(*) FROM oauth_accounts WHERE user_id = %s AND provider <> %s",
                              (user_id, name)).fetchone()[0]
        if not has_password and others == 0:
            raise OAuthError("last_login")  # it is the only way this person can sign in
        conn.execute("DELETE FROM oauth_accounts WHERE user_id = %s AND provider = %s", (user_id, name))
