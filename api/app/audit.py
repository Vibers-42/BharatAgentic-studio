"""Task 5 (R4): the audit log of critical actions.

record() writes one row and never raises (an audit failure must not break the action). AuditMiddleware records the
critical write endpoints in one place: it matches the request against ACTIONS before the handler runs (so a deleted document can still
be named), lets the handler run, then records "ok" for a success or "denied" for a 403. Sign-in, approvals and
spend-limit changes are recorded by their handlers, which know more (the email tried, the decision, the values).
Only ids, names and the action are stored: never passwords, tokens, keys or document text."""

import logging
import re

from psycopg.types.json import Jsonb
from starlette.middleware.base import BaseHTTPMiddleware

from .db import get_conn

log = logging.getLogger(__name__)

# (method, route path) -> action. Anything not listed is not audited by the middleware.
ACTIONS = {
    ("PATCH", "/orgs/{org_id}"): "workspace.updated",
    ("POST", "/orgs/{org_id}/invitations"): "member.invited",
    ("POST", "/invitations/{invitation_id}/revoke"): "member.invitation_revoked",
    ("PATCH", "/orgs/{org_id}/members/{member_id}"): "member.role_changed",
    ("POST", "/orgs/{org_id}/members/{member_id}/confirm"): "member.confirmed",
    ("DELETE", "/orgs/{org_id}/members/{member_id}"): "member.removed",
    ("DELETE", "/projects/{project_id}"): "project.deleted",
    ("PUT", "/projects/{project_id}/members/{member_id}"): "project.member_role_set",
    ("DELETE", "/projects/{project_id}/members/{member_id}"): "project.member_removed",
    ("POST", "/projects/{project_id}/sources/file"): "document.uploaded",
    ("POST", "/projects/{project_id}/sources/url"): "document.added",
    ("POST", "/projects/{project_id}/sources/text"): "document.added",
    ("POST", "/projects/{project_id}/sources/repo"): "document.added",
    ("POST", "/sources/{source_id}/file"): "document.replaced",
    ("DELETE", "/sources/{source_id}"): "document.deleted",
    ("POST", "/projects/{project_id}/databases/postgres"): "database.added",
    ("POST", "/projects/{project_id}/databases/sqlite"): "database.added",
    ("POST", "/projects/{project_id}/databases/mysql"): "database.added",
    ("POST", "/projects/{project_id}/databases/mongodb"): "database.added",
    ("POST", "/projects/{project_id}/databases/demo"): "database.added",
    ("PATCH", "/databases/{connection_id}"): "database.changed",
    ("DELETE", "/databases/{connection_id}"): "database.removed",
    ("POST", "/projects/{project_id}/mcp-servers"): "mcp_server.added",
    ("DELETE", "/mcp-servers/{mcp_id}"): "mcp_server.removed",
    ("DELETE", "/graphs/{graph_id}"): "agent.deleted",
    ("POST", "/graphs/{graph_id}/share"): "share.created",
    ("POST", "/graphs/{graph_id}/duplicate"): "agent.duplicated",
    ("POST", "/graphs/{graph_id}/archive"): "agent.archived",
    ("DELETE", "/share/{link_id}"): "share.revoked",
    ("POST", "/graphs/{graph_id}/versions"): "version.published",
    ("POST", "/versions/{version_id}/rollback"): "version.rolled_back",
    ("POST", "/graphs/{graph_id}/evals"): "evaluation.started",
    ("POST", "/auth/password"): "auth.password_changed",
    ("DELETE", "/auth/oauth/{provider}"): "auth.provider_disconnected",
    ("POST", "/auth/tokens"): "auth.api_token_created",
    ("DELETE", "/auth/tokens/{token_id}"): "auth.api_token_revoked",
}


def record(action: str, user_id: int | None = None, org_id: int | None = None, project_id: int | None = None,
           target: str | None = None, detail: dict | None = None, ip: str | None = None,
           outcome: str = "ok") -> None:
    try:
        with get_conn() as conn:
            conn.execute(
                """INSERT INTO audit_log (org_id, project_id, user_id, action, outcome, target, detail, ip)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (org_id, project_id, user_id, action, outcome, (target or "")[:300] or None, Jsonb(detail or {}), ip))
    except Exception:
        log.exception("Could not write the audit log entry %s", action)


def resolve(params: dict) -> tuple[int | None, int | None, str | None]:
    """(org_id, project_id, target label) for a route's path ids, looked up before the action runs."""
    org_id = project_id = None
    target = None
    one = lambda conn, sql, v: conn.execute(sql, (v,)).fetchone()  # noqa: E731
    with get_conn() as conn:
        if "invitation_id" in params:
            r = one(conn, "SELECT org_id, email FROM invitations WHERE id = %s", int(params["invitation_id"]))
            if r:
                org_id, target = r[0], r[1]
        if "link_id" in params:
            r = one(conn, "SELECT g.project_id, g.name FROM share_links s JOIN graphs g ON g.id = s.graph_id "
                          "WHERE s.id = %s", int(params["link_id"]))
            if r:
                project_id, target = r[0], f"share link of {r[1]}"
        if "version_id" in params:
            r = one(conn, "SELECT g.project_id, g.name, v.number FROM graph_versions v JOIN graphs g ON g.id = v.graph_id "
                          "WHERE v.id = %s", int(params["version_id"]))
            if r:
                project_id, target = r[0], f"{r[1]} v{r[2]}"
        if "mcp_id" in params:
            r = one(conn, "SELECT project_id, name FROM mcp_servers WHERE id = %s", int(params["mcp_id"]))
            if r:
                project_id, target = r
        if "connection_id" in params:
            r = one(conn, "SELECT project_id, name FROM db_connections WHERE id = %s", int(params["connection_id"]))
            if r:
                project_id, target = r
        if "source_id" in params:
            r = one(conn, "SELECT project_id, title FROM sources WHERE id = %s", int(params["source_id"]))
            if r:
                project_id, target = r
        if "graph_id" in params:
            r = one(conn, "SELECT project_id, name FROM graphs WHERE id = %s", int(params["graph_id"]))
            if r:
                project_id, target = r
        if "project_id" in params:
            project_id = int(params["project_id"])
        if project_id is not None:
            r = one(conn, "SELECT org_id, name FROM projects WHERE id = %s", project_id)
            if r:
                org_id = r[0]
                target = target or r[1]
        if "member_id" in params:
            r = one(conn, "SELECT email FROM users WHERE id = %s", int(params["member_id"]))
            if r:
                target = r[0]
        if "org_id" in params:
            org_id = int(params["org_id"])
            if target is None:
                r = one(conn, "SELECT name FROM organizations WHERE id = %s", org_id)
                target = r[0] if r else None
    return org_id, project_id, target


_PATTERNS = [(method, re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", path) + "$"), action)
             for (method, path), action in ACTIONS.items()]


def match(method: str, path: str) -> tuple[str | None, dict]:
    """(action, path ids) when this request is a critical action, else (None, {})."""
    for m, rx, action in _PATTERNS:
        if m == method:
            found = rx.match(path)
            if found:
                return action, found.groupdict()
    return None, {}


def client_ip(request) -> str | None:
    return request.client.host if request.client else None


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
            return await call_next(request)
        action, params = match(request.method, request.url.path)
        if action is None:
            return await call_next(request)
        from .auth import request_user
        try:
            user = request_user(request)
            org_id, project_id, target = resolve(params)
        except Exception:
            log.exception("Could not prepare the audit entry for %s", action)
            return await call_next(request)
        response = await call_next(request)
        if response.status_code < 400 or response.status_code == 403:
            record(action, user.id if user else None, org_id, project_id, target,
                   {k: v for k, v in params.items()}, client_ip(request),
                   "ok" if response.status_code < 400 else "denied")
        return response


def entries(org_id: int, action: str | None, user_id: int | None, limit: int, offset: int) -> dict:
    """The org's audit log, newest first: its own rows plus personal rows (sign-ins, approvals) of its members."""
    where = ["(a.org_id = %s OR (a.org_id IS NULL AND a.user_id IN "
             "(SELECT user_id FROM org_members WHERE org_id = %s AND status = 'active')))"]
    args: list = [org_id, org_id]
    if action:
        where.append("a.action LIKE %s")
        args.append(action.rstrip(".") + "%")
    if user_id:
        where.append("a.user_id = %s")
        args.append(user_id)
    sql_where = " AND ".join(where)
    with get_conn() as conn:
        total = conn.execute(f"SELECT count(*) FROM audit_log a WHERE {sql_where}", args).fetchone()[0]
        rows = conn.execute(
            f"""SELECT a.id, a.created_at, a.user_id, u.full_name, u.email, a.action, a.outcome, a.target,
                       p.name, a.detail, a.ip
                FROM audit_log a LEFT JOIN users u ON u.id = a.user_id LEFT JOIN projects p ON p.id = a.project_id
                WHERE {sql_where} ORDER BY a.id DESC LIMIT %s OFFSET %s""", [*args, limit, offset]).fetchall()
        actions = [r[0] for r in conn.execute(
            f"SELECT DISTINCT a.action FROM audit_log a WHERE {where[0]} ORDER BY 1", [org_id, org_id]).fetchall()]
    return {
        "total": total,
        "actions": actions,
        "items": [{"id": r[0], "at": r[1].isoformat(), "user": {"id": r[2], "name": r[3], "email": r[4]} if r[2] else None,
                   "action": r[5], "outcome": r[6], "target": r[7], "project": r[8], "detail": r[9], "ip": r[10]}
                  for r in rows],
    }
