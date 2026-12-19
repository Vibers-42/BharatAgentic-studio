"""Open tools: the Date & time block (India time, no network) and the Web block (Wikipedia search and reading one
public page, through the safe fetch). The network is faked: no test reaches Wikipedia or any website."""

import socket
from datetime import datetime

import httpx
import pytest

from app.pipeline.graph import Graph
from app.pipeline.stages import router
from app.pipeline.validate import validate_graph
from app.tools import open_tools as ot
from app.tools import runner


@pytest.fixture
def fixed_now(monkeypatch):
    monkeypatch.setattr(ot, "_now", lambda: datetime(2026, 12, 19, 21, 30, tzinfo=ot.IST))


def test_today_and_date_arithmetic(fixed_now):
    assert ot.run_datetime("today", {}) == "Today is 2026-12-19 (Saturday, 19 December 2026). The time in India is 21:30 IST."
    assert "is 6 days" in ot.run_datetime("days_between", {"start": "today", "end": "2026-12-25"})
    assert "is -1 day." in ot.run_datetime("days_between", {"start": "2026-12-20", "end": "19/12/2026"})
    assert ot.run_datetime("add_days", {"date": "today", "days": 30}).endswith("is 2027-01-18 (Monday, 18 January 2027).")
    assert "2026-12-12" in ot.run_datetime("add_days", {"date": "2026-12-19", "days": "-7"})


@pytest.mark.parametrize("tool, args, why", [
    ("days_between", {"start": "next blue moon", "end": "today"}, "is not a date"),
    ("add_days", {"date": "today", "days": "a week"}, "whole number"),
    ("add_days", {"date": "today", "days": 10**7}, "100 years"),
    ("teleport", {}, "no tool"),
])
def test_bad_date_input_is_explained(fixed_now, tool, args, why):
    with pytest.raises(ot.OpenToolError, match=why):
        ot.run_datetime(tool, args)


@pytest.fixture
def public_dns(monkeypatch):
    table = {"te.wikipedia.org": "185.15.59.224", "en.wikipedia.org": "185.15.59.224", "example.org": "93.184.215.14",
             "intranet.local": "10.0.0.5"}
    monkeypatch.delenv("ALLOW_PRIVATE_URLS", raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(None, None, None, None, (table[host], 443))])


def test_wikipedia_search_in_telugu(public_dns):
    seen = []

    def handler(request):
        seen.append(request.url)
        return httpx.Response(200, json={"query": {"pages": [
            {"index": 2, "title": "కాకినాడ పోర్టు", "extract": "ఒక ఓడరేవు."},
            {"index": 1, "title": "కాకినాడ", "extract": "కాకినాడ  ఆంధ్రప్రదేశ్ లోని ఒక నగరం."}]}})
    out = ot.web_search("కాకినాడ", "te", transport=httpx.MockTransport(handler))
    assert seen[0].host == "te.wikipedia.org" and seen[0].params["gsrsearch"] == "కాకినాడ"
    lines = out.splitlines()
    assert lines[1].startswith("1. కాకినాడ (https://te.wikipedia.org/wiki/") and lines[1].endswith("): కాకినాడ ఆంధ్రప్రదేశ్ లోని ఒక నగరం.")
    assert lines[2].startswith("2. కాకినాడ పోర్టు")  # in search order


def test_unknown_language_searches_english_and_empty_results_say_so(public_dns):
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        return httpx.Response(200, json={"batchcomplete": True})
    assert "no results" in ot.web_search("zzzz", "fr", transport=httpx.MockTransport(handler))
    assert hosts == ["en.wikipedia.org"]


def test_read_page_returns_its_text(public_dns):
    html = b"<html><head><title>Fees 2027</title><script>alert(1)</script></head><body><p>Hostel fee is Rs 4,500.</p></body></html>"
    out = ot.read_page("https://example.org/fees",
                       transport=httpx.MockTransport(lambda r: httpx.Response(200, headers={"content-type": "text/html"}, content=html)))
    assert out == "Page: https://example.org/fees\nTitle: Fees 2027\nHostel fee is Rs 4,500."


@pytest.mark.parametrize("url, why", [
    ("file:///etc/passwd", "http or https"), ("example.org", "http or https"),
    ("http://intranet.local/admin", "private or internal"),
])
def test_read_page_refuses_unsafe_addresses(public_dns, url, why):
    with pytest.raises(ot.OpenToolError, match=why):
        ot.read_page(url, transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"secret")))


def test_read_page_keeps_the_main_content_and_entities_are_decoded(public_dns):
    html = (b"<html><head><title>Kakinada</title></head><body><div>Jump to content</div>"
            b"<main id='content'><h1>Kakinada</h1><p>A city in Andhra Pradesh.</p></main><div>52 languages</div></body></html>")
    out = ot.read_page("https://example.org/k", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, headers={"content-type": "text/html"}, content=html)))
    assert out == "Page: https://example.org/k\nTitle: Kakinada\nKakinada A city in Andhra Pradesh."
    long = "word " * 400
    t = httpx.MockTransport(lambda r: httpx.Response(200, json={"query": {"pages": [{"index": 1, "title": "X", "extract": long}]}}))
    out = ot.web_search("x", "en", transport=t)
    assert out.endswith(" …") and len(out) < ot.EXTRACT_CHARS + 120  # long intros are cut


def test_read_page_refuses_files_that_are_not_pages(public_dns):
    t = httpx.MockTransport(lambda r: httpx.Response(200, headers={"content-type": "application/zip"}, content=b"PK"))
    with pytest.raises(ot.OpenToolError, match="not a web page"):
        ot.read_page("https://example.org/x.zip", transport=t)


def graph(*tools):
    nodes = [{"id": f"n{i}", "type": t, "config": {}} for i, t in
             enumerate(["input", "guardrails", "router", "agent", "output"], 1)]
    edges = [{"from": f"n{i}", "to": f"n{i + 1}"} for i in range(1, 5)]
    for i, t in enumerate(tools, 1):
        nodes.append({"id": f"t{i}", "type": t, "config": {}})
        edges.append({"from": f"t{i}", "to": "n4"})
    return Graph.model_validate({"nodes": nodes, "edges": edges})


def test_graphs_with_the_new_blocks_are_valid():
    assert validate_graph(graph("tool_datetime", "tool_web")) == []


def test_runner_offers_and_runs_the_tools(fixed_now, monkeypatch):
    g = graph("tool_datetime", "tool_web")
    tools = runner.describe(g.connected_to("n4"))
    assert {(t["node_id"], t["tool"]) for t in tools} == {
        ("t1", "today"), ("t1", "days_between"), ("t1", "add_days"), ("t2", "web_search"), ("t2", "read_page")}
    assert all(t["read_only"] for t in tools)
    connected = {n.id: n for n in g.connected_to("n4")}
    r = runner.run(runner.ToolCall("t1", "days_between", {"start": "today", "end": "2027-01-01"}), connected)
    assert r["ok"] and "is 13 days" in r["output"]
    r = runner.run(runner.ToolCall("t1", "read_page", {"url": "https://example.org"}), connected)
    assert not r["ok"] and "no tool 'read_page'" in r["error"]  # each block runs only its own tools
    monkeypatch.setattr(ot, "web_search", lambda q, lang, transport=None: f"results for {q} in {lang}")
    r = runner.run(runner.ToolCall("t2", "web_search", {"query": "Godavari", "language": "te"}), connected)
    assert r["ok"] and r["output"] == "results for Godavari in te"
    assert runner.label(connected["t2"], "web_search") == "web_search"


@pytest.mark.parametrize("question, tools, route", [
    ("What is today's date?", ("tool_datetime",), "tool"),
    ("How many days until the fee deadline on 2027-01-15?", ("tool_datetime",), "tool"),
    ("fee kattadaniki enni rojulu undi?", ("tool_datetime",), "tool"),
    ("परीक्षा में कितने दिन बचे हैं?", ("tool_datetime",), "tool"),
    ("Read https://example.org/fees and tell me the hostel fee", ("tool_web",), "tool"),
    ("Search Wikipedia for Kakinada", ("tool_web",), "tool"),
    ("What is today's date?", ("tool_web",), "direct"),      # no date block connected
    ("Tell me about the refund policy", ("tool_datetime", "tool_web"), "direct"),
])
def test_router_rules(question, tools, route):
    from app.pipeline.context import RunContext
    g = graph(*tools)
    ctx = RunContext(question=question)
    out = router.run(ctx, g.of_type("router")[0], g, g.of_type("agent")[0])
    assert out["route"] == route, out["why"]


def test_the_agent_generator_can_choose_the_new_tools():
    from app.pipeline import designer
    assert designer.TOOLS["dates"][0] == "tool_datetime" and designer.TOOLS["web"][0] == "tool_web"
