"""MCP servers added from the screen, against a real Postgres (the outside server itself is faked): who may add,
see and remove one; the address and tool check before saving; the token stored encrypted and never returned; every
outside tool offered but treated as one that changes data (so it needs approval); and a server usable only by agents
of its own project."""

import os

import pytest
from fastapi.testclient import TestClient

from accounts import Account
from app.tools import mcp_client as _mcp

REAL_CLIENT = (_mcp.list_tools, _mcp.call_tool)  # conftest replaces these with a fake orders server for every test

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL

TOOLS = [{"name": "search_docs", "description": "Search the wiki.\nMore text", "input_schema": {"properties": {"q": {"type": "string"}}},
          "read_only": True}]


@pytest.fixture(scope="module")
def app():
    from app.main import app as fastapi_app
    with TestClient(fastapi_app):
        yield fastapi_app


@pytest.fixture
def outside(monkeypatch):
    """A fake outside MCP server: records the address and headers the api used."""
    from app.tools import mcp_client
    seen = {"list": [], "call": []}
    monkeypatch.setattr(mcp_client, "list_tools", REAL_CLIENT[0])
    monkeypatch.setattr(mcp_client, "call_tool", REAL_CLIENT[1])

    async def fake_list(url, headers=None):
        seen["list"].append((url, dict(headers or {})))
        return [dict(t) for t in TOOLS]

    async def fake_call(url, tool, args, headers=None):
        seen["call"].append((url, tool, args, dict(headers or {})))
        return f"{tool} found 2 pages for {args.get('q')}"
    monkeypatch.setattr(mcp_client, "_list", fake_list)
    monkeypatch.setattr(mcp_client, "_call", fake_call)
    monkeypatch.setattr(mcp_client, "check_address", lambda url: None if url.startswith("https://public.") else
                        (_ for _ in ()).throw(mcp_client.MCPError(f"'{url}' points to a private or internal address")))
    return seen


def add(person, project, **body):
    return person.post(f"/projects/{project}/mcp-servers", json={"name": "Wiki", "url": "https://public.example/mcp", **body})


def test_admin_adds_a_server_and_the_token_is_never_shown(app, outside):
    from app.db import get_conn
    owner = Account(app, "mcp_owner")
    r = add(owner, owner.project, token="secret-token-123")
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["server"] == f"project:{s['id']}" and s["tools"] == [{"name": "search_docs", "description": "Search the wiki."}]
    assert "secret-token-123" not in r.text and "token" not in s
    assert outside["list"][-1] == ("https://public.example/mcp", {"Authorization": "Bearer secret-token-123"})
    listed = owner.get(f"/projects/{owner.project}/mcp-servers")
    assert listed.status_code == 200 and "secret-token" not in listed.text and listed.json()[0]["name"] == "Wiki"
    with get_conn() as conn:
        stored = bytes(conn.execute("SELECT token FROM mcp_servers WHERE id = %s", (s["id"],)).fetchone()[0])
    assert b"secret-token-123" not in stored
    assert add(owner, owner.project).status_code == 409  # same name twice


def test_unsafe_or_broken_servers_are_not_saved(app, outside, monkeypatch):
    from app.tools import mcp_client
    owner = Account(app, "mcp_unsafe")
    r = owner.post(f"/projects/{owner.project}/mcp-servers", json={"name": "x", "url": "http://10.0.0.5/mcp"})
    assert r.status_code == 400 and "private or internal" in r.json()["detail"]

    async def no_tools(url, headers=None):
        return []
    monkeypatch.setattr(mcp_client, "_list", no_tools)
    r = add(owner, owner.project, name="Empty")
    assert r.status_code == 400 and "no tools" in r.json()["detail"]
    assert owner.get(f"/projects/{owner.project}/mcp-servers").json() == []


def test_only_admins_add_or_remove_and_outsiders_see_nothing(app, outside):
    owner, stranger = Account(app, "mcp_admin"), Account(app, "mcp_stranger")
    sid = add(owner, owner.project).json()["id"]
    assert add(stranger, owner.project).status_code in (403, 404)
    assert stranger.get(f"/projects/{owner.project}/mcp-servers").status_code in (403, 404)
    assert stranger.delete(f"/mcp-servers/{sid}").status_code == 404
    assert owner.delete(f"/mcp-servers/{sid}").status_code == 204
    assert owner.get(f"/projects/{owner.project}/mcp-servers").json() == []


def test_outside_tools_are_offered_but_every_call_needs_approval(app, outside):
    from app.pipeline.graph import Node
    from app.tools import mcp_client, runner
    owner = Account(app, "mcp_runner")
    sid = add(owner, owner.project, token="tok").json()["id"]
    node = Node(id="t1", type="tool_mcp", config={"server": f"project:{sid}", "mode": "read_only", "name": "Wiki"})
    offered = runner.describe([node], owner.project)
    assert [(t["tool"], t["read_only"]) for t in offered] == [("search_docs", False)]  # the server said read-only
    r = runner.run(runner.ToolCall("t1", "search_docs", {"q": "leave policy"}), {"t1": node}, owner.project)
    assert r["ok"] and r["output"] == "search_docs found 2 pages for leave policy"
    assert outside["call"][-1][3] == {"Authorization": "Bearer tok"}
    assert runner.label(node, "search_docs") == "Wiki.search_docs"


def test_a_server_works_only_for_its_own_project(app, outside):
    from app.pipeline.graph import Node
    from app.tools import runner
    a, b = Account(app, "mcp_a"), Account(app, "mcp_b")
    sid = add(a, a.project).json()["id"]
    node = Node(id="t1", type="tool_mcp", config={"server": f"project:{sid}", "mode": "read_only"})
    for project in (b.project, None):  # another project's agent, or a run that names no project
        out = runner.describe([node], project)
        assert out[0]["tool"] is None and "another project" in out[0]["error"]
        r = runner.run(runner.ToolCall("t1", "search_docs", {"q": "x"}), {"t1": node}, project)
        assert not r["ok"] and "another project" in r["error"]


def test_graphs_may_name_a_project_server():
    from app.pipeline.graph import Graph
    from app.pipeline.validate import validate_graph
    nodes = [{"id": f"n{i}", "type": t, "config": {}} for i, t in enumerate(["input", "guardrails", "router", "agent", "output"], 1)]
    edges = [{"from": f"n{i}", "to": f"n{i + 1}"} for i in range(1, 5)]
    for server, ok in (("project:12", True), ("project:x", False), ("http://evil/mcp", False)):
        g = Graph.model_validate({"nodes": nodes + [{"id": "t1", "type": "tool_mcp", "config": {"server": server, "mode": "read_only"}}],
                                  "edges": edges + [{"from": "t1", "to": "n4"}]})
        assert (not [e for e in validate_graph(g) if e["code"] == "unknown_mcp_server"]) is ok, server


def test_fixed_rules_send_questions_to_an_added_server_when_it_is_the_only_knowledge():
    from app.pipeline.context import RunContext
    from app.pipeline.graph import Graph
    from app.pipeline.stages import router
    nodes = [{"id": f"n{i}", "type": t, "config": {}} for i, t in enumerate(["input", "guardrails", "router", "agent", "output"], 1)]
    edges = [{"from": f"n{i}", "to": f"n{i + 1}"} for i in range(1, 5)]
    for server, extra, route in (("project:3", [], "tool"), ("orders-db", [], "direct"),
                                 ("project:3", [{"id": "s1", "type": "source_doc", "config": {}}], "search")):
        g = Graph.model_validate({"nodes": nodes + extra + [{"id": "t1", "type": "tool_mcp", "config": {"server": server}}],
                                  "edges": edges + [{"from": n["id"], "to": "n4"} for n in extra] + [{"from": "t1", "to": "n4"}]})
        out = router.run(RunContext(question="How does routing work in this repo?"), g.of_type("router")[0], g, g.of_type("agent")[0])
        assert out["route"] == route, (server, out["why"])
