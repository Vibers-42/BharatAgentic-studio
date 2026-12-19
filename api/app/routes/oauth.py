"""Sign in with GitHub or Google, and connect GitHub for private repositories. The browser is sent to the provider
and back; every outcome ends in a redirect to the web app, with a short reason code (?oauth_error=...) when it failed.
See app/oauth.py for the safety rules."""

import logging
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from .. import audit, oauth
from ..auth import COOKIE, User, create_session, current_user, revoke_session, session_user, set_session_cookie, user_from_token
from ..config import settings
from ..db import get_conn
from .auth import create_account

router = APIRouter(prefix="/auth/oauth")
log = logging.getLogger(__name__)


def _back(hash_path: str, error: str | None = None) -> RedirectResponse:
    query = f"?oauth_error={quote(error)}" if error else ""
    r = RedirectResponse(f"{settings.public_url}/{query}#/{hash_path}", status_code=302)
    r.delete_cookie(oauth.STATE_COOKIE, path="/", httponly=True, samesite="lax", secure=settings.cookie_secure)
    return r


@router.get("/providers")
def providers():
    """Which sign-in buttons to show (a provider appears only when its client id and secret are set)."""
    return oauth.enabled_providers()


@router.get("/{name}/start")
def start(name: str, request: Request, purpose: str = "signin"):
    if purpose not in ("signin", "connect"):
        raise HTTPException(422, "purpose must be signin or connect.")
    user = user_from_token(request.cookies.get(COOKIE))
    if purpose == "connect" and not user:
        return _back("login", "signed_out")
    try:
        url, state = oauth.start(name, purpose, user.id if purpose == "connect" else None)
    except oauth.OAuthError as exc:
        return _back("app/settings" if purpose == "connect" else "login", exc.code)
    r = RedirectResponse(url, status_code=302)
    r.set_cookie(oauth.STATE_COOKIE, state, max_age=oauth.STATE_MINUTES * 60, httponly=True, samesite="lax",
                 secure=settings.cookie_secure, path="/")
    return r


@router.get("/{name}/callback")
def callback(name: str, request: Request, code: str = "", state: str = "", error: str = ""):
    ip = request.client.host if request.client else None
    purpose = "signin"
    try:
        st = oauth.take_state(name, state, request.cookies.get(oauth.STATE_COOKIE))
        purpose = st["purpose"]
        if error:  # the person pressed Cancel at GitHub/Google
            raise oauth.OAuthError("denied")
        profile = oauth.exchange(name, code)
        current = user_from_token(request.cookies.get(COOKIE))

        if purpose == "connect":
            if not current or current.id != st["user_id"]:
                raise oauth.OAuthError("signed_out")
            oauth.connect(current.id, profile)
            audit.record("auth.github_connected", current.id, target=profile.login, ip=ip,
                         detail={"private_repos": "repo" in profile.scopes.split()})
            return _back("app/settings")

        def make(full_name: str, email: str) -> int:
            return create_account(full_name, email)

        uid, how = oauth.sign_in(profile, make)
        with get_conn() as conn:
            email = conn.execute("SELECT email FROM users WHERE id = %s", (uid,)).fetchone()[0]
        audit.record("auth.sign_in", uid, target=email, ip=ip, detail={"via": name, "account": how})
        if current:  # signing in again replaces the old session instead of keeping both
            revoke_session(current.session_id)
        token, _ = create_session(uid, request.headers.get("user-agent"))
        r = _back("app/overview")
        set_session_cookie(r, token)
        return r
    except oauth.OAuthError as exc:
        log.info("OAuth %s %s failed: %s (%s)", name, purpose, exc.code, exc)
        audit.record("auth.sign_in_failed" if purpose == "signin" else "auth.github_connect_failed", None,
                     target=name, outcome="failed", ip=ip, detail={"reason": exc.code})
        return _back("app/settings" if purpose == "connect" else "login", exc.code)
    except HTTPException as exc:  # create_account: the email was taken a moment ago
        return _back("login", "exists" if exc.status_code == 409 else "failed")


@router.get("/accounts")
def accounts(user: User = Depends(current_user)):
    """The GitHub/Google accounts linked to me, and whether I also have a password."""
    with get_conn() as conn:
        has_pw = conn.execute("SELECT password_hash IS NOT NULL FROM users WHERE id = %s", (user.id,)).fetchone()[0]
    return {"accounts": oauth.accounts(user.id), "has_password": has_pw, "providers": oauth.enabled_providers()}


@router.delete("/{name}")
def disconnect(name: str, user: User = Depends(session_user)):
    if name not in oauth.PROVIDERS:
        raise HTTPException(404, "Unknown provider.")
    with get_conn() as conn:
        has_pw = conn.execute("SELECT password_hash IS NOT NULL FROM users WHERE id = %s", (user.id,)).fetchone()[0]
    try:
        oauth.disconnect(user.id, name, has_pw)
    except oauth.OAuthError:
        raise HTTPException(409, "This is the only way you can sign in. Set a password first, then disconnect.") from None
    return {"ok": True}
