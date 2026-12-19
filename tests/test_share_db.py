"""Task 1 (R1, R3): share links against a real Postgres. Who may create, see and revoke a link; what a visitor
without an account can see and ask; the per-link limit (429); revoked links stop at once."""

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
    """Owner with a company project and an agent over a refund PDF; a viewer in the project; an outsider."""
    owner, viewer, outsider = Account(app, "share_owner"), Account(app, "share_viewer"), Account(app, "share_out")
    org = owner.post("/orgs", json={"name": "Share Clinic"}).json()["id"]
    token = owner.post(f"/orgs/{org}/invitations", json={"email": viewer.email, "role": "member"}).json()["token"]
    viewer.post("/invitations/accept", json={"token": token})
    owner.post(f"/orgs/{org}/members/{viewer.id}/confirm")
    proj = owner.post("/projects", json={"org_id": org, "name": "Front desk"}).json()["id"]
    assert owner.put(f"/projects/{proj}/members/{viewer.id}", json={"role": "viewer"}).status_code == 200
    src = owner.add_pdf(proj, "refund-policy.pdf", make_pdf(REFUND_POLICY)).json()["id"]
    graph = owner.post("/graphs", json={"project_id": proj, "name": "Refund helper",
                                        "graph": agent_graph({"s1": src})}).json()["id"]
    return dict(owner=owner, viewer=viewer, outsider=outsider, graph=graph, proj=proj, src=src)


def visitor(app):
    """Someone with no account: no cookie, no CSRF token."""
    return TestClient(app)


def test_builder_creates_one_link_per_agent(world):
    r = world["owner"].post(f"/graphs/{world['graph']}/share")
    assert r.status_code == 201, r.text
    link = r.json()
    assert link["path"] == f"/#/share/{link['slug']}" and link["rate_per_min"] == 30
    again = world["owner"].post(f"/graphs/{world['graph']}/share").json()
    assert again["slug"] == link["slug"]                       # the same active link, not a second one
    assert world["owner"].get(f"/graphs/{world['graph']}/share").json()["slug"] == link["slug"]


def test_end_user_can_see_but_not_create_or_revoke(world):
    link = world["owner"].post(f"/graphs/{world['graph']}/share").json()
    assert world["viewer"].get(f"/graphs/{world['graph']}/share").json()["slug"] == link["slug"]
    assert world["viewer"].post(f"/graphs/{world['graph']}/share").status_code == 403
    assert world["viewer"].delete(f"/share/{link['id']}").status_code == 403
    assert world["outsider"].get(f"/graphs/{world['graph']}/share").status_code == 404
    assert world["outsider"].delete(f"/share/{link['id']}").status_code == 404


def test_visitor_sees_only_the_name_and_gets_a_cited_answer(app, world):
    slug = world["owner"].post(f"/graphs/{world['graph']}/share").json()["slug"]
    v = visitor(app)
    info = v.get(f"/public/share/{slug}").json()
    assert set(info) == {"name", "description"} and info["name"] == "Refund helper"
    r = v.post(f"/public/share/{slug}/ask", json={"question": "What is the refund for a cancelled lab test?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["answer"] and isinstance(body["citations"], list)
    assert "graph" not in body and "tool_calls" not in body and "sources" not in body


def test_questions_are_validated(app, world):
    slug = world["owner"].post(f"/graphs/{world['graph']}/share").json()["slug"]
    v = visitor(app)
    assert v.post(f"/public/share/{slug}/ask", json={"question": ""}).status_code == 422
    assert v.post(f"/public/share/{slug}/ask", json={"question": "x" * 2001}).status_code == 422
    assert v.post(f"/public/share/{slug}/ask", json={"question": "hi", "language": "fr"}).status_code == 422


def test_each_link_is_rate_limited(app, world):
    from app import share
    o = world["owner"]
    gid = o.post("/graphs", json={"project_id": world["proj"], "name": "Limited",
                                  "graph": agent_graph({"s1": world["src"]})}).json()["id"]
    link = o.post(f"/graphs/{gid}/share", json={"rate_per_min": 2}).json()
    share.limiter().forget(link["id"])
    v = visitor(app)
    for _ in range(2):
        assert v.post(f"/public/share/{link['slug']}/ask", json={"question": "refund?"}).status_code == 200
    r = v.post(f"/public/share/{link['slug']}/ask", json={"question": "refund?"})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1


def test_revoked_and_unknown_links_answer_the_same_404(app, world):
    o = world["owner"]
    link = o.post(f"/graphs/{world['graph']}/share").json()
    assert o.delete(f"/share/{link['id']}").status_code == 204
    v = visitor(app)
    gone = v.get(f"/public/share/{link['slug']}")
    unknown = v.get("/public/share/no-such-link-at-all")
    assert gone.status_code == unknown.status_code == 404 and gone.json() == unknown.json()
    assert v.post(f"/public/share/{link['slug']}/ask", json={"question": "refund?"}).status_code == 404
    fresh = o.post(f"/graphs/{world['graph']}/share").json()
    assert fresh["slug"] != link["slug"]                       # a new link, the old one stays dead


def test_share_links_run_the_published_version(world):
    """Task 1 + Task 2: visitors get the published version; editing the draft changes nothing until it is
    published again. An agent that was never published runs its saved draft."""
    from app import share
    o = world["owner"]
    gid = o.post("/graphs", json={"project_id": world["proj"], "name": "Published",
                                  "graph": agent_graph({"s1": world["src"]}, model="gemini")}).json()["id"]
    slug = o.post(f"/graphs/{gid}/share").json()["slug"]
    model = lambda: share.graph_to_run(share.by_slug(slug)).of_type("agent")[0].config["model"]
    assert model() == "gemini"                                                  # never published: the draft
    assert o.post(f"/graphs/{gid}/versions").status_code == 201                 # v1 = gemini
    assert o.put(f"/graphs/{gid}", json={"name": "Published",
                                         "graph": agent_graph({"s1": world["src"]}, model="groq")}).status_code == 200
    assert model() == "gemini"                                                  # draft changed, visitors did not
    o.post(f"/graphs/{gid}/versions")                                           # v2 = groq
    assert model() == "groq"
