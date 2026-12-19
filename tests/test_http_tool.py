"""The HTTP API block: paths must stay under the base address; GET returns status and body; POST only when switched
on and always treated as a change (approval); unsafe addresses and cross-host redirects are refused."""

import json
import socket

import httpx
import pytest

from app.pipeline.graph import Node
from app.tools import open_tools as ot
from app.tools import runner

BASE = "https://api.example.org/v1/"


@pytest.fixture
def public_dns(monkeypatch):
    table = {"api.example.org": "93.184.216.34", "other.example.net": "93.184.216.35", "inside.example.org": "10.0.0.7"}
    monkeypatch.delenv("ALLOW_PRIVATE_URLS", raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(None, None, None, None, (table[host], 443))])


@pytest.mark.parametrize("path, query, expected", [
    ("orders/1002", None, "https://api.example.org/v1/orders/1002"),
    ("/status", {"lang": "te"}, "https://api.example.org/v1/status?lang=te"),
    ("orders?id=7", {"x": "1 2"}, "https://api.example.org/v1/orders?id=7&x=1+2"),
    ("forecast", {"current": True, "lat": 16.99}, "https://api.example.org/v1/forecast?current=true&lat=16.99"),
])
def test_paths_under_the_base(path, query, expected):
    assert ot.http_target(BASE, path, query) == expected


@pytest.mark.parametrize("path", ["https://evil.example/x", "//evil.example/x", "../admin", "../../x", "a\\..\\b"])
def test_paths_that_leave_the_base_are_refused(path):
    with pytest.raises(ot.OpenToolError):
        ot.http_target(BASE, path)


def test_get_returns_status_and_pretty_json(public_dns):
    seen = []

    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(200, headers={"content-type": "application/json"}, json={"id": 1002, "status": "shipped"})
    out = ot.run_http("http_get", {"path": "orders/1002"}, {"base_url": BASE}, transport=httpx.MockTransport(handler))
    assert out.startswith("HTTP 200 from https://api.example.org/v1/orders/1002") and '"status": "shipped"' in out
    assert seen == ["https://api.example.org/v1/orders/1002"]


def test_unsafe_base_and_cross_host_redirects_are_refused(public_dns):
    with pytest.raises(ot.OpenToolError, match="private or internal"):
        ot.run_http("http_get", {"path": "x"}, {"base_url": "https://inside.example.org/"},
                    transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"secret")))
    hop = httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "https://other.example.net/x"})
                              if r.url.host == "api.example.org" else httpx.Response(200, content=b"elsewhere"))
    with pytest.raises(ot.OpenToolError, match="another host"):
        ot.run_http("http_get", {"path": "x"}, {"base_url": BASE}, transport=hop)


def test_post_needs_the_switch_and_is_marked_as_a_change(public_dns):
    off = Node(id="h1", type="tool_http", config={"base_url": BASE, "name": "Orders API"})
    on = Node(id="h2", type="tool_http", config={"base_url": BASE, "allow_post": True, "name": "Orders API"})
    assert [t["tool"] for t in runner.describe([off])] == ["http_get"]
    offered = {t["tool"]: t["read_only"] for t in runner.describe([on])}
    assert offered == {"http_get": True, "http_post": False}  # POST waits for approval
    assert runner.label(on, "http_post") == "Orders API.http_post"
    with pytest.raises(ot.OpenToolError, match="not switched on"):
        ot.run_http("http_post", {"path": "orders", "json": {"a": 1}}, off.config)
    sent = []

    def handler(req):
        sent.append((req.method, str(req.url), json.loads(req.content)))
        return httpx.Response(201, json={"ok": True})
    out = ot.run_http("http_post", {"path": "orders/1002/cancel", "json": {"reason": "duplicate"}}, on.config,
                      transport=httpx.MockTransport(handler))
    assert out.startswith("HTTP 201") and sent == [("POST", "https://api.example.org/v1/orders/1002/cancel", {"reason": "duplicate"})]


def test_a_block_without_a_base_address_is_reported():
    out = runner.describe([Node(id="h1", type="tool_http", config={})])
    assert out[0]["tool"] is None and "base address" in out[0]["error"]


def test_an_api_error_is_passed_on_with_its_message(public_dns):
    t = httpx.MockTransport(lambda r: httpx.Response(403, json={"message": "API rate limit exceeded"}))
    out = ot.run_http("http_get", {"path": "fastapi/fastapi"}, {"base_url": BASE}, transport=t)
    assert out.startswith("HTTP 403") and "rate limit exceeded" in out
