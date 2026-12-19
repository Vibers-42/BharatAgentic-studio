"""Chat without an agent (the project chat): Groq by default, so answers come in a few seconds (NFR: under 5 s);
a local-only project's chat still stays on this computer."""

import os

import pytest
from fastapi.testclient import TestClient

from accounts import Account

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL


@pytest.fixture(scope="module")
def app():
    from app.main import app as fastapi_app
    with TestClient(fastapi_app):
        yield fastapi_app


def result(events):
    found = [e for e in events if e["type"] == "result"]
    assert found, [e for e in events if e["type"] in ("error", "fallback")]
    return found[0]


def test_project_chat_uses_groq_by_default(app):
    from app.routes.pipeline import project_chat_graph
    o = Account(app, "pchat_cloud")
    org = o.post("/orgs", json={"name": "Chat Clinic"}).json()["id"]
    proj = o.post("/projects", json={"org_id": org, "name": "Desk"}).json()["id"]
    assert project_chat_graph(proj).node("n4").config["model"] == "groq"
    r, events = o.ask(question="hello", project_id=proj)
    assert r.status_code == 200, r.text
    assert result(events)["model"].startswith("groq")


def test_local_only_project_chat_stays_local(app):
    o = Account(app, "pchat_local")
    org = o.post("/orgs", json={"name": "Private Clinic"}).json()["id"]
    proj = o.post("/projects", json={"org_id": org, "name": "Private desk", "local_only": True}).json()["id"]
    r, events = o.ask(question="hello", project_id=proj)
    assert r.status_code == 200, r.text                       # no "cloud models cannot be used" error
    assert result(events)["model"].startswith("local")
