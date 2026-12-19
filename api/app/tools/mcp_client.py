"""Talks to MCP tool servers with the official MCP Python SDK (streamable HTTP). A graph can only name a server,
never a URL: either a built-in one ("orders-db") or "project:<id>", an MCP server an admin added to the project
(table mcp_servers). The pipeline is synchronous, so each call runs the SDK's async client in a short-lived loop.

Servers added from the screen are outside this app, so nothing they say about themselves is trusted: their address
must be public (the same check as docs links), redirects are not followed, and every one of their tools is treated
as one that may change data, so each call waits for a person's approval. They are only usable by agents of the
project they were added to."""

import asyncio
import json
import re

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from ..config import settings

TIMEOUT_SECONDS = 15


class MCPError(RuntimeError):
    pass


PROJECT_SERVER = re.compile(r"^project:(\d+)$")


def is_project_server(name: str) -> bool:
    return bool(PROJECT_SERVER.match(name or ""))


def check_address(url: str) -> None:
    """A server added from the screen must be an http(s) address on the public internet."""
    from ..rag.fetch import FetchError, check_url
    try:
        check_url(url)
    except FetchError as exc:
        raise MCPError(str(exc)) from exc


def load_project_server(server_id: int) -> dict:
    from ..databases import decrypt
    from ..db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT id, project_id, name, url, token FROM mcp_servers WHERE id = %s", (server_id,)).fetchone()
    if row is None:
        raise MCPError("This MCP server was removed from the project.")
    token = decrypt(row[4]).get("token") if row[4] else None
    return {"id": row[0], "project_id": row[1], "name": row[2], "url": row[3], "token": token}


def _target(server: str, project_id: int | None = None) -> tuple[str, dict, bool]:
    """(url, headers, external) for a server name. A project's server needs the id of the project whose agent is
    running (passed explicitly by the agent stage, never taken from the graph), and must belong to it."""
    m = PROJECT_SERVER.match(server or "")
    if not m:
        return server_url(server), {}, False
    rec = load_project_server(int(m.group(1)))
    if project_id is None or rec["project_id"] != project_id:
        raise MCPError("This MCP server belongs to another project.")
    check_address(rec["url"])
    return rec["url"], ({"Authorization": f"Bearer {rec['token']}"} if rec["token"] else {}), True


def servers() -> dict[str, str]:
    """Allowed server names -> URLs. "orders-db" is the read-only server in the mcp-runner container."""
    return {"orders-db": settings.mcp_url}


def server_url(name: str) -> str:
    if name not in servers():
        raise MCPError(f"Unknown MCP server '{name}'. Allowed: {', '.join(servers())}.")
    return servers()[name]


async def _list(url: str, headers: dict | None = None) -> list[dict]:
    async with (httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False, headers=headers or {}) as http,
                streamable_http_client(url, http_client=http) as (read, write, _)):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
    return [{"name": t.name, "description": t.description or "", "input_schema": t.inputSchema,
             "read_only": bool(t.annotations and t.annotations.readOnlyHint)} for t in tools]


async def _call(url: str, tool: str, args: dict, headers: dict | None = None) -> str:
    async with (httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False, headers=headers or {}) as http,
                streamable_http_client(url, http_client=http) as (read, write, _)):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool, args)
    if result.isError:
        raise MCPError("; ".join(c.text for c in result.content if hasattr(c, "text")) or "tool error")
    if result.structuredContent is not None:
        return json.dumps(result.structuredContent, ensure_ascii=False)
    return "\n".join(c.text for c in result.content if hasattr(c, "text"))


def _run(coro):
    try:
        return asyncio.run(asyncio.wait_for(coro, TIMEOUT_SECONDS + 5))
    except MCPError:
        raise
    except Exception as exc:  # connection refused, timeout, protocol errors (often wrapped in a group)
        raise MCPError(f"MCP server unavailable: {type(exc).__name__}: {exc}") from exc


def list_tools(server: str, project_id: int | None = None) -> list[dict]:
    url, headers, external = _target(server, project_id)
    tools = _run(_list(url, headers))
    if external:  # an outside server's "read-only" label is not trusted: every call waits for approval
        tools = [{**t, "read_only": False, "external": True} for t in tools]
    return tools


def list_tools_at(url: str, token: str | None = None) -> list[dict]:
    """Check a server before it is saved: its address must be public, and it must list its tools."""
    check_address(url)
    return _run(_list(url, {"Authorization": f"Bearer {token}"} if token else {}))


def call_tool(server: str, tool: str, args: dict, project_id: int | None = None) -> str:
    url, headers, _ = _target(server, project_id)
    return _run(_call(url, tool, args, headers))
