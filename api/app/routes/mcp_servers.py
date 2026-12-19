"""MCP servers added to a project from the screen. Everyone in the project sees the list (without tokens); only
workspace owners and admins add or remove one, because every agent of the project can then call it. A server is
checked before it is saved (public address, and it must list its tools); the access token, if any, is stored
encrypted and never shown again. Agents use it as server "project:<id>"; each call waits for approval."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .. import databases
from ..access import not_found, project_access, require_project
from ..auth import User, current_user
from ..db import get_conn
from ..tools import mcp_client

router = APIRouter()
COLUMNS = ["id", "project_id", "name", "url", "tools_cache", "last_error", "checked_at", "created_at"]


class AddRequest(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=60)]
    url: Annotated[str, Field(min_length=8, max_length=500)]
    token: Annotated[str, Field(max_length=2000)] = ""


def _public(row: dict, can_manage: bool) -> dict:
    tools = row.pop("tools_cache") or []
    return {**row, "server": f"project:{row['id']}", "can_manage": can_manage,
            "tools": [{"name": t["name"], "description": (t.get("description") or "").split("\n")[0][:200]} for t in tools]}


def _get(mcp_id: int) -> dict:
    with get_conn() as conn:
        row = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM mcp_servers WHERE id = %s", (mcp_id,)).fetchone()
    if row is None:
        raise not_found("No such MCP server.")
    return dict(zip(COLUMNS, row))


def _tools(url: str, token: str | None) -> list[dict]:
    try:
        tools = mcp_client.list_tools_at(url, token or None)
    except mcp_client.MCPError as exc:
        raise HTTPException(400, f"Could not use this MCP server: {exc}")
    if not tools:
        raise HTTPException(400, "This MCP server lists no tools.")
    return [{"name": t["name"], "description": t["description"]} for t in tools]


@router.get("/projects/{project_id}/mcp-servers")
def list_servers(project_id: int, user: User = Depends(current_user)):
    access = require_project(user, project_id)
    with get_conn() as conn:
        rows = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM mcp_servers WHERE project_id = %s ORDER BY id",
                            (project_id,)).fetchall()
    return [_public(dict(zip(COLUMNS, r)), access.can_manage) for r in rows]


@router.post("/projects/{project_id}/mcp-servers", status_code=201)
def add_server(project_id: int, req: AddRequest, user: User = Depends(current_user)):
    require_project(user, project_id, "manage")
    url = req.url.strip()
    tools = _tools(url, req.token.strip())
    token = databases.encrypt({"token": req.token.strip()}) if req.token.strip() else None
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM mcp_servers WHERE project_id = %s AND lower(name) = lower(%s)",
                        (project_id, req.name.strip())).fetchone():
            raise HTTPException(409, "This project already has an MCP server with that name.")
        mid = conn.execute("INSERT INTO mcp_servers (project_id, name, url, token, tools_cache, checked_at, created_by) "
                           "VALUES (%s, %s, %s, %s, %s, now(), %s) RETURNING id",
                           (project_id, req.name.strip(), url, token, Jsonb(tools), user.id)).fetchone()[0]
    return _public(_get(mid), True)


@router.post("/mcp-servers/{mcp_id}/check")
def check_server(mcp_id: int, user: User = Depends(current_user)):
    row = _get(mcp_id)
    if project_access(user.id, row["project_id"]) is None:
        raise not_found("No such MCP server.")
    access = require_project(user, row["project_id"], "manage")
    rec = mcp_client.load_project_server(mcp_id)
    try:
        tools = _tools(rec["url"], rec["token"])
        error = None
    except HTTPException as exc:
        tools, error = None, exc.detail
    with get_conn() as conn:
        if tools is None:
            conn.execute("UPDATE mcp_servers SET last_error = %s, checked_at = now() WHERE id = %s", (error, mcp_id))
        else:
            conn.execute("UPDATE mcp_servers SET tools_cache = %s, last_error = NULL, checked_at = now() WHERE id = %s",
                         (Jsonb(tools), mcp_id))
    return _public(_get(mcp_id), access.can_manage)


@router.delete("/mcp-servers/{mcp_id}", status_code=204)
def remove_server(mcp_id: int, user: User = Depends(current_user)):
    row = _get(mcp_id)
    if project_access(user.id, row["project_id"]) is None:
        raise not_found("No such MCP server.")
    require_project(user, row["project_id"], "manage")
    with get_conn() as conn:
        conn.execute("DELETE FROM mcp_servers WHERE id = %s", (mcp_id,))
