"""Duplicating and archiving agents, against a real Postgres: a copy is a new draft owned by the copier (no versions
or share links copied); viewers cannot copy, only editors archive; an archived agent is hidden from lists, cannot be
chatted with and its share links stop answering, and restoring brings everything back."""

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
    owner, viewer = Account(app, "arch_owner"), Account(app, "arch_viewer")
    org = owner.post("/orgs", json={"name": "Archive Clinic"}).json()["id"]
    token = owner.post(f"/orgs/{org}/invitations", json={"email": viewer.email, "role": "member"}).json()["token"]
    viewer.post("/invitations/accept", json={"token": token})
    owner.post(f"/orgs/{org}/members/{viewer.id}/confirm")
    proj = owner.post("/projects", json={"org_id": org, "name": "Desk"}).json()["id"]
    owner.put(f"/projects/{proj}/members/{viewer.id}", json={"role": "viewer"})
    src = owner.add_pdf(proj, "refund-policy.pdf", make_pdf(REFUND_POLICY)).json()["id"]
    graph = owner.post("/graphs", json={"project_id": proj, "name": "Refund helper", "graph": agent_graph({"s1": src})}).json()["id"]
    return dict(owner=owner, viewer=viewer, proj=proj, graph=graph)


def names(person, proj, archived=False):
    return [g["name"] for g in person.get(f"/graphs?project_id={proj}" + ("&archived=true" if archived else "")).json()]


def test_duplicate_makes_a_new_draft_for_the_copier(world):
    owner, viewer = world["owner"], world["viewer"]
    owner.post(f"/graphs/{world['graph']}/versions", json={"note": "v1"})
    r = owner.post(f"/graphs/{world['graph']}/duplicate")
    assert r.status_code == 201 and r.json()["name"] == "Refund helper (copy)"
    copy = r.json()["id"]
    got = owner.get(f"/graphs/{copy}").json()
    assert got["meta"]["created_by"] == owner.id and [n["type"] for n in got["nodes"]] == \
        [n["type"] for n in owner.get(f"/graphs/{world['graph']}").json()["nodes"]]
    assert owner.get(f"/graphs/{copy}/versions").json().get("versions", []) == []
    assert viewer.post(f"/graphs/{world['graph']}/duplicate").status_code == 403


def test_archive_hides_stops_and_restores(world, app):
    owner, viewer, proj, gid = world["owner"], world["viewer"], world["proj"], world["graph"]
    slug = owner.post(f"/graphs/{gid}/share").json()["slug"]
    public = TestClient(app)
    assert public.get(f"/public/share/{slug}").status_code == 200

    assert viewer.post(f"/graphs/{gid}/archive", json={"archived": True}).status_code == 403
    assert owner.post(f"/graphs/{gid}/archive", json={"archived": True}).json()["archived"] is True
    assert "Refund helper" not in names(owner, proj)
    listed = {g["name"]: g["archived"] for g in owner.get(f"/graphs?project_id={proj}&archived=true").json()}
    assert listed["Refund helper"] is True
    assert public.get(f"/public/share/{slug}").status_code == 404
    r, _ = owner.ask(question="Refund for a lab test?", graph_id=gid, project_id=proj)
    assert r.status_code == 409 and "archived" in r.json()["detail"]
    assert owner.post("/conversations", json={"project_id": proj, "graph_id": gid}).status_code == 409

    assert owner.post(f"/graphs/{gid}/archive", json={"archived": False}).json()["archived"] is False
    assert "Refund helper" in names(owner, proj)
    assert public.get(f"/public/share/{slug}").status_code == 200
    r, _ = owner.ask(question="Refund for a lab test?", graph_id=gid, project_id=proj)
    assert r.status_code == 200
