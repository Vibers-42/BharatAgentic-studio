"""Share links: a saved agent answers questions from a public link or an embedded widget, without sign-in.

What a visitor can do: ask a question and read the answer with its citations. What they cannot do: see the
agent's settings, sources or other agents, approve tool calls (so tools that change data are refused), or ask
more than the link's limit per minute. Every question still goes through the agent's full pipeline, so
guardrails, citations, the claim check, spend limits and usage tracking all apply."""

import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass

from .db import get_conn
from .pipeline.graph import Graph

SLUG_BYTES = 16          # 22 url-safe characters: cannot be guessed
WINDOW_SECONDS = 60.0    # the rate limit counts requests in the last minute


@dataclass
class Link:
    id: int
    graph_id: int
    slug: str
    rate_per_min: int
    created_by: int | None
    project_id: int
    org_id: int
    agent_name: str
    agent_description: str
    graph: dict
    local_only: bool       # the project is local-only


def new_slug() -> str:
    return secrets.token_urlsafe(SLUG_BYTES)


_LINK_SQL = """
    SELECT s.id, s.graph_id, s.slug, s.rate_per_min, s.created_by, g.project_id, p.org_id, g.name, g.description,
           g.graph, p.local_only
    FROM share_links s JOIN graphs g ON g.id = s.graph_id JOIN projects p ON p.id = g.project_id
    WHERE s.revoked_at IS NULL AND p.archived_at IS NULL AND g.archived_at IS NULL AND {where}"""


def by_slug(slug: str) -> Link | None:
    """The active link with this slug, or None (unknown, revoked, or its project archived)."""
    if not slug or len(slug) > 64:
        return None
    with get_conn() as conn:
        row = conn.execute(_LINK_SQL.format(where="s.slug = %s"), (slug,)).fetchone()
    return Link(*row) if row else None


def active_for_graph(graph_id: int) -> Link | None:
    with get_conn() as conn:
        row = conn.execute(_LINK_SQL.format(where="s.graph_id = %s"), (graph_id,)).fetchone()
    return Link(*row) if row else None


def create(graph_id: int, user_id: int, rate_per_min: int = 30) -> Link:
    """Create the agent's link, or return the active one (one active link per agent)."""
    existing = active_for_graph(graph_id)
    if existing:
        return existing
    with get_conn() as conn:
        conn.execute("INSERT INTO share_links (graph_id, slug, rate_per_min, created_by) VALUES (%s, %s, %s, %s) "
                     "ON CONFLICT DO NOTHING", (graph_id, new_slug(), rate_per_min, user_id))
    return active_for_graph(graph_id)


def revoke(link_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute("UPDATE share_links SET revoked_at = now() WHERE id = %s AND revoked_at IS NULL "
                           "RETURNING id", (link_id,)).fetchone()
    _limiter.forget(link_id)
    return row is not None


def graph_id_of_link(link_id: int) -> int | None:
    with get_conn() as conn:
        row = conn.execute("SELECT graph_id FROM share_links WHERE id = %s AND revoked_at IS NULL", (link_id,)).fetchone()
    return row[0] if row else None


def graph_to_run(link: Link) -> Graph:
    """The agent a visitor talks to: the published version (Task 2), so editing the draft never changes what
    visitors get until it is published; an agent that was never published runs its saved draft."""
    from . import versions  # imported here: versions is a sibling module with no dependency on share
    return Graph.model_validate(versions.graph_for_run(link.graph_id)[0])


class RateLimiter:
    """Counts requests per link in a sliding one-minute window, in memory (one api process).
    allow() returns (True, 0) or (False, seconds until the oldest request leaves the window)."""

    def __init__(self, window: float = WINDOW_SECONDS, clock=time.monotonic):
        self.window = window
        self.clock = clock
        self._hits: dict[int, deque] = {}
        self._lock = threading.Lock()

    def allow(self, key: int, limit: int) -> tuple[bool, int]:
        now = self.clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= limit:
                return False, max(1, int(self.window - (now - hits[0])) + 1)
            hits.append(now)
            return True, 0

    def forget(self, key: int) -> None:
        with self._lock:
            self._hits.pop(key, None)


_limiter = RateLimiter()


def limiter() -> RateLimiter:
    return _limiter
