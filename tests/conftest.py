"""Shared test helpers: puts api/ and samples/ on the import path, loads the example graphs, and
replaces retrieval and Gemini with offline fakes so pipeline tests never need Ollama or a key."""

import copy
import json
import os
import sys
from pathlib import Path

import pytest

# Task 5: the suites make many requests per account in seconds; the rate-limit tests lower these themselves.
for _name in ("RATE_ASK_PER_MIN", "RATE_UPLOAD_PER_MIN", "RATE_WRITE_PER_MIN"):
    os.environ.setdefault(_name, "100000")

ROOT = Path(__file__).resolve().parent.parent
API_DIR = ROOT / "api"
sys.path.insert(0, str(API_DIR))
sys.path.insert(0, str(ROOT / "samples"))
sys.path.insert(0, str(ROOT / "tests"))

EXAMPLES = API_DIR / "app" / "pipeline" / "examples"


def _load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


@pytest.fixture
def default_graph() -> dict:
    return copy.deepcopy(_load("default.json"))


@pytest.fixture
def full_graph() -> dict:
    return copy.deepcopy(_load("full.json"))


def fake_stream(system: str, prompt: str, **kwargs):
    yield {"text": "Hello "}
    yield {"text": "there."}
    yield {"usage": {"input_tokens": 10, "output_tokens": 2}}


FAKE_MCP_TOOLS = [
    {"name": "get_order", "description": "Look up one order", "input_schema": {"properties": {"order_id": {"type": "string"}}},
     "read_only": True},
    {"name": "cancel_order", "description": "Cancel an order", "input_schema": {"properties": {"order_id": {"type": "string"}}},
     "read_only": False},
]


def pytest_configure(config):
    config.addinivalue_line("markers", "real_models: use the real retrieve() and provider stream() functions")
    config.addinivalue_line("markers", "real_usage: resolve the user and log usage in the database")


@pytest.fixture(autouse=True)
def offline_models(monkeypatch, request):
    """By default: no chunks are found, every model answers 'Hello there.', retry waits are skipped,
    and usage is not logged. Tests can override any of these."""
    from app.models import gemini, generate, groq, ollama
    from app.pipeline.stages import agent


    monkeypatch.setattr(generate, "sleep", lambda seconds: None)
    if "real_models" in request.keywords:
        return
    monkeypatch.setattr(agent, "retrieve", lambda question, source_ids, scope="inline", broad=False: ([], []))
    from app.rag import claims
    monkeypatch.setattr(claims, "verify", lambda answer, chunks: {"answer": answer, "claims": [], "removed": 0})
    # No real MCP server in offline tests: the orders-db tools are listed, and calls answer from a stub.
    from app.tools import mcp_client
    monkeypatch.setattr(mcp_client, "list_tools", lambda server: FAKE_MCP_TOOLS)
    monkeypatch.setattr(mcp_client, "call_tool", lambda server, tool, args: '{"found": true, "order_id": "ORD-1002", "refund": 960}')
    for provider in (gemini, groq, ollama):
        monkeypatch.setattr(provider, "stream", fake_stream)
