"""Task 2 (R1): version history and rollback against a real Postgres. Numbers go up; a published copy never changes
when the draft does; end users cannot publish or roll back (403); rollback restores the old agent; chat runs the
published version and a conversation keeps the version it started on; an invalid agent is never published."""

import dataclasses
import os

import pytest
from fastapi.testclient import TestClient

from accounts import Account, agent_graph, fake_embeddings
from pdfgen import REFUND_POLICY, make_pdf

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL


@pytest.fixture(scope="module")
def app():
    from app.main import app as fastapi_app
    with TestClient(fastapi_app):
        yield fastapi_app


@pytest.fixture(autouse=True)
def embeddings(monkeypatch):
    from app.rag import retrieve
    fake_embeddings(monkeypatch)
    monkeypatch.setattr(retrieve, "settings", dataclasses.replace(retrieve.settings, min_similarity=0.0))


@pytest.fixture(scope="module")
def world(app):
    owner, viewer, outsider = Account(app, "ver_owner"), Account(app, "ver_viewer"), Account(app, "ver_out")
    org = owner.post("/orgs", json={"name": "Version Clinic"}).json()["id"]
    token = owner.post(f"/orgs/{org}/invitations", json={"email": viewer.email, "role": "member"}).json()["token"]
    viewer.post("/invitations/accept", json={"token": token})
    owner.post(f"/orgs/{org}/members/{viewer.id}/confirm")
    proj = owner.post("/projects", json={"org_id": org, "name": "Desk"}).json()["id"]
    assert owner.put(f"/projects/{proj}/members/{viewer.id}", json={"role": "viewer"}).status_code == 200
    src = owner.add_pdf(proj, "refund-policy.pdf", make_pdf(REFUND_POLICY)).json()["id"]
    return dict(owner=owner, viewer=viewer, outsider=outsider, proj=proj, src=src)


def new_agent(world, model="gemini"):
    return world["owner"].post("/graphs", json={"project_id": world["proj"], "name": "Refund helper",
                                                "graph": agent_graph({"s1": world["src"]}, model=model)}).json()["id"]


def save(world, gid, model):
    r = world["owner"].put(f"/graphs/{gid}", json={"name": "Refund helper", "graph": agent_graph({"s1": world["src"]}, model=model)})
    assert r.status_code == 200, r.text


def agent_model(graph):
    return next(n for n in graph["nodes"] if n["type"] == "agent")["config"]["model"]


def test_numbers_go_up_and_the_newest_is_published(world):
    o, gid = world["owner"], new_agent(world)
    v1 = o.post(f"/graphs/{gid}/versions", json={"note": "first"})
    assert v1.status_code == 201, v1.text
    v2 = o.post(f"/graphs/{gid}/versions").json()
    assert (v1.json()["number"], v2["number"]) == (1, 2)
    h = o.get(f"/graphs/{gid}/versions").json()
    assert [v["number"] for v in h["versions"]] == [2, 1]
    assert h["published_version_id"] == v2["id"] and h["versions"][0]["published"] and h["versions"][1]["note"] == "first"


def test_a_published_copy_never_changes(world):
    o, gid = world["owner"], new_agent(world, "gemini")
    v1 = o.post(f"/graphs/{gid}/versions").json()
    save(world, gid, "groq")
    assert agent_model(o.get(f"/versions/{v1['id']}").json()["graph"]) == "gemini"
    assert agent_model(o.get(f"/graphs/{gid}").json()) == "groq"          # the draft did change


def test_end_user_cannot_publish_or_roll_back(world):
    gid = new_agent(world)
    v1 = world["owner"].post(f"/graphs/{gid}/versions").json()
    assert world["viewer"].get(f"/graphs/{gid}/versions").status_code == 200
    assert world["viewer"].post(f"/graphs/{gid}/versions").status_code == 403
    assert world["viewer"].post(f"/versions/{v1['id']}/rollback").status_code == 403
    assert world["outsider"].get(f"/graphs/{gid}/versions").status_code == 404
    assert world["outsider"].get(f"/versions/{v1['id']}").status_code == 404


def test_rollback_restores_and_republishes_the_old_agent(world):
    o, gid = world["owner"], new_agent(world, "gemini")
    v1 = o.post(f"/graphs/{gid}/versions").json()
    save(world, gid, "groq")
    v2 = o.post(f"/graphs/{gid}/versions").json()
    r = o.post(f"/versions/{v1['id']}/rollback")
    assert r.status_code == 200, r.text
    assert agent_model(o.get(f"/graphs/{gid}").json()) == "gemini"
    h = o.get(f"/graphs/{gid}/versions").json()
    assert h["published_version_id"] == v1["id"] and len(h["versions"]) == 2      # history is kept
    d = o.get(f"/versions/{v1['id']}/diff/{v2['id']}").json()
    assert d["from"] == 1 and d["to"] == 2 and not d["same"]
    assert {"key": "model", "old": "gemini", "new": "groq"} in d["nodes"]["changed"][0]["changes"]
    assert o.get(f"/versions/{v1['id']}/diff/{v1['id']}").json()["same"] is True


def test_chat_uses_the_published_version_and_keeps_it(world):
    from app import versions
    o, gid = world["owner"], new_agent(world, "gemini")
    v1 = o.post(f"/graphs/{gid}/versions").json()
    first = o.post("/conversations", json={"project_id": world["proj"], "graph_id": gid, "title": "t"}).json()["id"]
    r, _ = o.ask(question="What is the refund for a cancelled lab test?", conversation_id=first)
    assert r.status_code == 200, r.text
    assert versions.conversation_version(first) == v1["id"]
    save(world, gid, "groq")
    v2 = o.post(f"/graphs/{gid}/versions").json()
    o.ask(question="And for a cancelled scan?", conversation_id=first)
    assert versions.conversation_version(first) == v1["id"]                 # the old chat keeps version 1
    second = o.post("/conversations", json={"project_id": world["proj"], "graph_id": gid, "title": "t2"}).json()["id"]
    o.ask(question="What is the refund for a cancelled lab test?", conversation_id=second)
    assert versions.conversation_version(second) == v2["id"]                # a new chat gets version 2
    assert versions.graph_for_run(gid) == (o.get(f"/versions/{v2['id']}").json()["graph"], v2["id"])


def test_an_agent_that_was_never_published_runs_its_draft(world):
    from app import versions
    gid = new_agent(world, "groq")
    graph, vid = versions.graph_for_run(gid)
    assert vid is None and agent_model(graph) == "groq"


def test_an_invalid_agent_is_not_published(world):
    o = world["owner"]
    src = o.add_pdf(world["proj"], "temp.pdf", make_pdf(REFUND_POLICY)).json()["id"]
    gid = o.post("/graphs", json={"project_id": world["proj"], "name": "Temp",
                                  "graph": agent_graph({"s1": src})}).json()["id"]
    assert o.delete(f"/sources/{src}").status_code in (200, 204)           # the agent now points at nothing
    r = o.post(f"/graphs/{gid}/versions")
    assert r.status_code == 422
    assert o.get(f"/graphs/{gid}/versions").json()["versions"] == []


def test_diff_rejects_versions_from_different_agents(world):
    o = world["owner"]
    first = o.post(f"/graphs/{new_agent(world)}/versions").json()
    second = o.post(f"/graphs/{new_agent(world)}/versions").json()
    assert o.get(f"/versions/{first['id']}/diff/{second['id']}").status_code == 400
