"""Task 5 (R4): rate limits for the main endpoints, per signed-in session (or per address when signed out).

  asking   POST /pipeline/run, /pipeline/design          settings.rate_ask_per_min    (20)
  uploads  POST .../sources/...                          settings.rate_upload_per_min (10)
  writes   any other POST / PUT / PATCH / DELETE         settings.rate_write_per_min  (60)

Past the limit the api answers 429 with a Retry-After header and a plain message. Reads, /health, sign-in (it has
its own failed-attempt limit) and public share links (limited per link) are not counted here. Sliding window in
memory: right for one api process, which is how the app runs."""

import hashlib
import threading
import time
from collections import deque

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings

WINDOW = 60.0
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
SKIP = ("/health", "/public/share/", "/auth/login", "/auth/register")
WHAT = {"ask": "questions", "upload": "uploads", "write": "changes"}


def bucket(method: str, path: str) -> str | None:
    """Which limit a request counts against, or None if it is not limited here."""
    if method not in UNSAFE or path.startswith(SKIP):
        return None
    if path in ("/pipeline/run", "/pipeline/design"):
        return "ask"
    if "/sources" in path:
        return "upload"
    return "write"


def limit_of(name: str) -> int:
    return {"ask": settings.rate_ask_per_min, "upload": settings.rate_upload_per_min,
            "write": settings.rate_write_per_min}[name]


class SlidingWindow:
    def __init__(self):
        self.hits: dict[tuple, deque] = {}
        self.lock = threading.Lock()

    def allow(self, key: tuple, limit: int, now: float | None = None) -> tuple[bool, int]:
        """(allowed, seconds to wait). Counts the request only when it is allowed."""
        now = time.monotonic() if now is None else now
        with self.lock:
            q = self.hits.setdefault(key, deque())
            while q and now - q[0] >= WINDOW:
                q.popleft()
            if len(q) >= limit:
                return False, max(1, int(WINDOW - (now - q[0])) + 1)
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self.lock:
            self.hits.clear()


window = SlidingWindow()


def who(request) -> str:
    """The API token or session (hashed, never stored as is) or, when signed out, the client address."""
    from .auth import COOKIE, bearer
    api_token = bearer(request)
    if api_token:
        return "t:" + hashlib.sha256(api_token.encode()).hexdigest()[:24]
    token = request.cookies.get(COOKIE)
    if token:
        return "s:" + hashlib.sha256(token.encode()).hexdigest()[:24]
    return "ip:" + (request.client.host if request.client else "unknown")


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        name = bucket(request.method, request.url.path)
        if name:
            allowed, wait = window.allow((who(request), name), limit_of(name))
            if not allowed:
                return JSONResponse(
                    {"detail": f"Too many {WHAT[name]} in a minute (limit {limit_of(name)}). "
                               f"Please wait {wait} seconds and try again."},
                    status_code=429, headers={"Retry-After": str(wait)})
        return await call_next(request)
