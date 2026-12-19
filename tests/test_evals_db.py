"""Task 3 (R2): a whole evaluation run against a real Postgres, with fake model replies: the test set is generated
from the agent's own passages, every case is answered and stored, the scores are computed, and only the agent's
editors (builder / admin) can run or read evaluations (403 for an end user)."""

import dataclasses
import os
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from accounts import Account, agent_graph, fake_embeddings
from pdfgen import REFUND_POLICY, make_pdf

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL


REAL_ASK = None


@pytest.fixture(scope="module")
def app():
    global REAL_ASK
    from app import evals
    from app.main import app as fastapi_app
    REAL_ASK = evals._ask
    with TestClient(fastapi_app):
        yield fastapi_app


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    from app import evals
    from app.rag import retrieve
    fake_embeddings(monkeypatch)
    monkeypatch.setattr(retrieve, "settings", dataclasses.replace(retrieve.settings, min_similarity=0.0))
    monkeypatch.setattr(evals, "PAUSE", 0)
    monkeypatch.setattr(evals, "QUOTA_WAIT", 0)
    monkeypatch.setattr(evals, "MIN_PASSAGE", 10)

    asked = {"n": 0}

    def fake_ask(model, system, prompt, local_only):
        if "Translate" in prompt:
            return SimpleNamespace(text='{"telugu": ["రిఫండ్ ఎంత?", "ల్యాబ్ టెస్ట్ రద్దు?"]}', model=model)
        if "Do these passages answer" in prompt:   # the check that "not covered" questions really are not covered
            return SimpleNamespace(text='{"answered": %s}' % ("true" if "park" in prompt.split("Passages")[0] else "false"),
                                   model=model)
        if "do NOT cover" in prompt:
            return SimpleNamespace(text='{"questions": ["Where can I park?", "Who is the head doctor?", "Is there a canteen?"]}', model=model)
        if "Reference answer" in prompt:      # the judge: the preferred judge "fails", groq answers instead
            return SimpleNamespace(text='```json\n{"correct": true, "reason": "matches"}\n```', model="groq")
        asked["n"] += 1   # a different question for every passage (duplicates are dropped)
        return SimpleNamespace(text='{"question": "How much refund for a cancelled lab test, case %d?", '
                                    '"answer": "80 percent"}' % asked["n"], model=model)
    monkeypatch.setattr(evals, "_ask", fake_ask)


@pytest.fixture(scope="module")
def world(app):
    owner, viewer = Account(app, "eval_owner"), Account(app, "eval_viewer")
    org = owner.post("/orgs", json={"name": "Eval Clinic"}).json()["id"]
    token = owner.post(f"/orgs/{org}/invitations", json={"email": viewer.email, "role": "member"}).json()["token"]
    viewer.post("/invitations/accept", json={"token": token})
    owner.post(f"/orgs/{org}/members/{viewer.id}/confirm")
    proj = owner.post("/projects", json={"org_id": org, "name": "Desk"}).json()["id"]
    assert owner.put(f"/projects/{proj}/members/{viewer.id}", json={"role": "viewer"}).status_code == 200
    src = owner.add_pdf(proj, "refund-policy.pdf", make_pdf(REFUND_POLICY)).json()["id"]
    gid = owner.post("/graphs", json={"project_id": proj, "name": "Refund helper",
                                      "graph": agent_graph({"s1": src}, model="groq")}).json()["id"]
    return dict(owner=owner, viewer=viewer, gid=gid, proj=proj)


def wait(o, run_id, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        run = o.get(f"/eval-runs/{run_id}").json()
        if run["status"] in ("done", "failed"):
            return run
        time.sleep(0.2)
    raise AssertionError(f"run {run_id} did not finish: {run}")


def test_a_run_generates_answers_and_scores(world):
    o, gid = world["owner"], world["gid"]
    r = o.post(f"/graphs/{gid}/evals")
    assert r.status_code == 202, r.text
    run = wait(o, r.json()["run_id"])
    assert run["status"] == "done", run["error"]
    kinds = [x["kind"] for x in run["results"]]
    assert kinds.count("uncovered") == 2 and kinds.count("telugu") == 2 and kinds.count("covered") >= 1
    assert run["done"] == run["total"] == len(run["results"])
    covered = [x for x in run["results"] if x["kind"] == "covered"]
    assert all("answer" in x and "ms" in x for x in covered)
    m = run["metrics"]
    for key in ("accuracy", "faithfulness", "refusal_rate", "telugu_hits", "telugu_total", "ms_p50", "passed"):
        assert key in m
    assert m["telugu_total"] == 2 and m["targets"] == {"accuracy": 0.8, "faithfulness": 0.85}
    assert run["model"] == "groq"
    history = o.get(f"/graphs/{gid}/evals").json()
    assert history["runs"][0]["id"] == run["id"] and history["runs"][0]["metrics"] == m


def test_the_same_set_can_be_run_again(world):
    o, gid = world["owner"], world["gid"]
    first = wait(o, o.post(f"/graphs/{gid}/evals").json()["run_id"])
    again = o.post(f"/graphs/{gid}/evals", json={"set_id": first["set_id"]})
    assert again.status_code == 202, again.text
    second = wait(o, again.json()["run_id"])
    assert second["set_id"] == first["set_id"] and [x["question"] for x in second["results"]] == [
        x["question"] for x in first["results"]]
    assert o.post(f"/graphs/{gid}/evals", json={"set_id": 999999}).status_code == 404


def test_end_user_cannot_run_or_read_evaluations(world):
    o, v, gid = world["owner"], world["viewer"], world["gid"]
    run_id = o.get(f"/graphs/{gid}/evals").json()["runs"][0]["id"]
    assert v.post(f"/graphs/{gid}/evals").status_code == 403
    assert v.get(f"/graphs/{gid}/evals").status_code == 403
    assert v.get(f"/eval-runs/{run_id}").status_code == 403


def test_an_agent_without_documents_cannot_be_evaluated(world):
    o = world["owner"]
    gid = o.post("/graphs", json={"project_id": world["proj"], "name": "No docs",
                                  "graph": agent_graph({}, model="groq")}).json()["id"]
    assert o.post(f"/graphs/{gid}/evals").status_code == 400


def test_quota_fallback_to_the_local_model_stops_the_run_clearly(world, monkeypatch):
    from app import evals
    monkeypatch.setattr(evals, "generate", lambda m, s, p, lo=False: SimpleNamespace(text="{}", model="local_small"))
    monkeypatch.setattr(evals, "_ask", REAL_ASK)      # the real one: it sees the local fallback and retries
    o = world["owner"]
    run = wait(o, o.post(f"/graphs/{world['gid']}/evals").json()["run_id"])
    assert run["status"] == "failed" and "free Groq and Gemini limits" in run["error"]
