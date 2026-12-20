"""Task 5 (R4) against a real Postgres.

1. Role matrix (docs/ROLES.md): every main action called as Admin (workspace owner), Builder (project contributor),
   End user (project viewer) and an outsider, and the exact status each must get (403 for a wrong role).
2. Rate limits: 429 with Retry-After past the limit, per session.
3. Safe errors: an unexpected error returns a plain 500 with a reference, never a stack trace.
4. Audit log: critical actions and denied attempts are recorded with user, time and action; only admins read it.
5. Sensitive fields: no password hash, token hash, secret or database password in any response or log."""

import dataclasses
import logging
import os

import pytest
from fastapi.testclient import TestClient

from accounts import PASSWORD, Account, agent_graph, fake_embeddings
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
    fake_embeddings(monkeypatch)


@pytest.fixture(scope="module")
def w(app):
    """A company with an Admin (owner), a Builder and an End user in one project, and an outsider."""
    admin, builder, end_user, outsider = (Account(app, n) for n in ("r4_admin", "r4_builder", "r4_enduser", "r4_out"))
    org = admin.post("/orgs", json={"name": "R4 Clinic"}).json()["id"]
    for person in (builder, end_user):
        token = admin.post(f"/orgs/{org}/invitations", json={"email": person.email, "role": "member"}).json()["token"]
        person.post("/invitations/accept", json={"token": token})
        admin.post(f"/orgs/{org}/members/{person.id}/confirm")
    proj = admin.post("/projects", json={"org_id": org, "name": "Front desk"}).json()["id"]
    assert admin.put(f"/projects/{proj}/members/{builder.id}", json={"role": "contributor"}).status_code == 200
    assert admin.put(f"/projects/{proj}/members/{end_user.id}", json={"role": "viewer"}).status_code == 200
    src = admin.add_pdf(proj, "refund-policy.pdf", make_pdf(REFUND_POLICY)).json()["id"]
    graph = admin.post("/graphs", json={"project_id": proj, "name": "Refund helper",
                                        "graph": agent_graph({"s1": src})}).json()["id"]
    return dict(admin=admin, builder=builder, end_user=end_user, outsider=outsider, org=org, proj=proj, src=src,
                graph=graph)


PDF = make_pdf(REFUND_POLICY)

# action: (what it does, {role: expected status}). The same table is docs/ROLES.md.
MATRIX = {
    "open the project": {"admin": 200, "builder": 200, "end_user": 200, "outsider": 404},
    "ask the agent a question": {"admin": 200, "builder": 200, "end_user": 200, "outsider": 404},
    "upload a document": {"admin": 201, "builder": 201, "end_user": 403, "outsider": 404},
    "create an agent": {"admin": 201, "builder": 201, "end_user": 403, "outsider": 404},
    "edit someone else's agent": {"admin": 200, "builder": 403, "end_user": 403, "outsider": 404},
    "publish a version": {"admin": 201, "builder": 403, "end_user": 403, "outsider": 404},
    "create a share link": {"admin": 201, "builder": 403, "end_user": 403, "outsider": 404},
    "see analytics": {"admin": 200, "builder": 200, "end_user": 403, "outsider": 404},
    "change the spend limit": {"admin": 200, "builder": 403, "end_user": 403, "outsider": 404},
    "connect a database": {"admin": 201, "builder": 403, "end_user": 403, "outsider": 404},
    "invite a member": {"admin": 201, "builder": 403, "end_user": 403, "outsider": 404},
    "read the audit log": {"admin": 200, "builder": 403, "end_user": 403, "outsider": 404},
}


def do(action: str, who: Account, w) -> int:
    p, g, org = w["proj"], w["graph"], w["org"]
    if action == "open the project":
        return who.get(f"/projects/{p}").status_code
    if action == "ask the agent a question":
        return who.post("/pipeline/run?stream=false", json={"question": "What is the refund?", "graph_id": g}).status_code
    if action == "upload a document":
        return who.add_pdf(p, "extra.pdf", PDF).status_code
    if action == "create an agent":
        return who.post("/graphs", json={"project_id": p, "name": "Mine", "graph": agent_graph({"s1": w["src"]})}).status_code
    if action == "edit someone else's agent":
        return who.put(f"/graphs/{g}", json={"name": "Refund helper", "graph": agent_graph({"s1": w["src"]})}).status_code
    if action == "publish a version":
        return who.post(f"/graphs/{g}/versions", json={"note": "test"}).status_code
    if action == "create a share link":
        return who.post(f"/graphs/{g}/share").status_code
    if action == "see analytics":
        return who.get(f"/projects/{p}/analytics").status_code
    if action == "change the spend limit":
        return who.patch(f"/projects/{p}", json={"budget_month_inr": 500}).status_code
    if action == "connect a database":
        return who.post(f"/projects/{p}/databases/demo").status_code
    if action == "invite a member":
        return who.post(f"/orgs/{org}/invitations", json={"email": "new.person@example.test", "role": "member"}).status_code
    if action == "read the audit log":
        return who.get(f"/orgs/{org}/audit").status_code
    raise ValueError(action)


@pytest.mark.parametrize("action", list(MATRIX))
def test_role_matrix(action, w):
    got = {role: do(action, w[role], w) for role in ("outsider", "end_user", "builder", "admin")}
    assert got == MATRIX[action]


def test_roles_doc_matches_the_matrix():
    doc = open(os.path.join(os.path.dirname(__file__), "..", "docs", "ROLES.md"), encoding="utf-8").read()
    for action in MATRIX:
        assert action in doc, action


def test_builder_can_edit_own_agent_but_not_admins(w):
    builder = w["builder"]
    created = builder.post("/graphs", json={"project_id": w["proj"], "name": "Builder agent",
                                            "graph": agent_graph({"s1": w["src"]})})
    assert created.status_code == 201
    own_id = created.json()["id"]
    assert builder.put(f"/graphs/{own_id}", json={"name": "Builder agent v2",
                                                  "graph": agent_graph({"s1": w["src"]})}).status_code == 200
    assert builder.put(f"/graphs/{w['graph']}", json={"name": "Refund helper",
                                                      "graph": agent_graph({"s1": w["src"]})}).status_code == 403


# ---------- rate limits ----------
@pytest.fixture
def low_limits(monkeypatch):
    from app import ratelimit
    monkeypatch.setattr(ratelimit, "settings", dataclasses.replace(ratelimit.settings, rate_write_per_min=3,
                                                                   rate_ask_per_min=2, rate_upload_per_min=1))
    ratelimit.window.reset()
    yield
    ratelimit.window.reset()


def test_writes_past_the_limit_get_429(app, low_limits):
    a = Account(app, "r4_rate")
    codes = [a.post("/conversations", json={"project_id": a.project, "title": f"t{i}"}).status_code for i in range(4)]
    assert codes == [201, 201, 201, 429]
    r = a.post("/conversations", json={"project_id": a.project, "title": "again"})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1 and "Too many changes" in r.json()["detail"]
    assert a.get(f"/projects/{a.project}").status_code == 200           # reading is not limited
    other = Account(app, "r4_rate2")                                    # another person has their own limit
    assert other.post("/conversations", json={"project_id": other.project, "title": "x"}).status_code == 201


def test_questions_and_uploads_have_their_own_limits(app, low_limits):
    a = Account(app, "r4_rate_ask")
    asks = [a.post("/pipeline/run?stream=false", json={"question": "hi", "project_id": a.project}).status_code
            for _ in range(3)]
    assert asks == [200, 200, 429]
    ups = [a.add_pdf(a.project, f"d{i}.pdf", PDF).status_code for i in range(2)]
    assert ups == [201, 429]


# ---------- validation and safe errors ----------
def test_inputs_are_validated(w):
    a = w["admin"]
    assert a.post("/conversations", json={"project_id": w["proj"], "title": "x" * 5000}).status_code == 422
    assert a.post("/pipeline/run?stream=false", json={"question": "q" * 5000, "graph_id": w["graph"]}).status_code == 422
    assert a.post("/projects", json={"org_id": w["org"], "name": "n" * 1000}).status_code == 422
    assert a.get("/projects/not-a-number").status_code == 422


def test_unexpected_errors_are_plain_500s(app, caplog):
    def boom():
        raise RuntimeError("secret internal detail")
    app.add_api_route("/__r4_boom", boom)
    try:
        with caplog.at_level(logging.ERROR):
            r = TestClient(app, raise_server_exceptions=False).get("/__r4_boom")
    finally:
        app.router.routes[:] = [rt for rt in app.router.routes if getattr(rt, "path", "") != "/__r4_boom"]
    assert r.status_code == 500
    body = r.json()
    assert body["detail"] == "Something went wrong. Please try again." and body["request_id"]
    assert "secret internal detail" not in r.text and "Traceback" not in r.text
    assert any(body["request_id"] in rec.getMessage() for rec in caplog.records)  # the details go to the log


# ---------- audit log ----------
def test_critical_actions_are_audited_and_only_admins_read_them(app, w):
    admin, builder = w["admin"], w["builder"]
    src = admin.add_pdf(w["proj"], "to-delete.pdf", PDF).json()["id"]
    assert admin.delete(f"/sources/{src}").status_code in (200, 204)
    assert builder.delete(f"/sources/{w['src']}").status_code == 403          # denied, and recorded as denied
    log = admin.get(f"/orgs/{w['org']}/audit?limit=200").json()
    items = log["items"]
    deleted = next(e for e in items if e["action"] == "document.deleted" and e["outcome"] == "ok")
    assert deleted["target"] == "to-delete.pdf" and deleted["user"]["email"] == admin.email and deleted["at"]
    denied = next(e for e in items if e["action"] == "document.deleted" and e["outcome"] == "denied")
    assert denied["user"]["email"] == builder.email
    actions = {e["action"] for e in items}
    assert {"member.invited", "member.confirmed", "project.member_role_set", "document.uploaded"} <= actions
    docs_only = admin.get(f"/orgs/{w['org']}/audit?action=document.").json()["items"]
    assert docs_only and all(e["action"].startswith("document.") for e in docs_only)
    assert builder.get(f"/orgs/{w['org']}/audit").status_code == 403


def test_sign_ins_and_spend_limits_are_audited(app, w):
    c = TestClient(app)
    assert c.post("/auth/login", json={"email": w["builder"].email, "password": "wrong-password-1"}).status_code == 401
    assert c.post("/auth/login", json={"email": w["builder"].email, "password": PASSWORD}).status_code == 200
    w["admin"].patch(f"/projects/{w['proj']}", json={"budget_month_inr": 750})
    items = w["admin"].get(f"/orgs/{w['org']}/audit?limit=200").json()["items"]
    actions = [(e["action"], e["outcome"]) for e in items]
    assert ("auth.sign_in_failed", "failed") in actions and ("auth.sign_in", "ok") in actions
    limit = next(e for e in items if e["action"] == "spend_limit.changed")
    assert limit["detail"]["budget_month_inr"] == 750
    assert "wrong-password-1" not in str(items) and PASSWORD not in str(items)


# ---------- sensitive fields ----------
FORBIDDEN = ["password_hash", "token_hash", "$argon2", "\"secret\"", "csrf_token"]


def test_no_sensitive_fields_in_responses(w):
    a = w["admin"]
    paths = ["/auth/me", f"/orgs/{w['org']}", f"/orgs/{w['org']}/members", f"/orgs/{w['org']}/invitations",
             f"/projects?org_id={w['org']}", f"/projects/{w['proj']}", f"/projects/{w['proj']}/members",
             f"/projects/{w['proj']}/sources", f"/projects/{w['proj']}/databases", f"/graphs?project_id={w['proj']}",
             f"/graphs/{w['graph']}", f"/graphs/{w['graph']}/share", f"/orgs/{w['org']}/audit",
             f"/projects/{w['proj']}/analytics"]
    db_password = os.getenv("POSTGRES_PASSWORD") or "\x00never"
    for path in paths:
        r = a.get(path)
        assert r.status_code == 200, (path, r.status_code)
        text = r.text
        for word in FORBIDDEN:
            if path == "/auth/me" and word == "csrf_token":
                continue  # the session's own CSRF token is the one allowed exception
            assert word not in text, (path, word)
        assert db_password not in text, path


def test_passwords_never_reach_the_logs(app, caplog):
    with caplog.at_level(logging.DEBUG):
        TestClient(app).post("/auth/login", json={"email": "nobody@example.test", "password": "Hunter2-not-logged"})
    assert "Hunter2-not-logged" not in caplog.text
