"""New sources indexed in the background (background=true), against a real Postgres with fake embeddings: the api
answers 202 at once with status "processing", the source becomes ready with its chunks, and failures (a broken file,
an internal address) end as "failed" with the reason, exactly like the synchronous path."""

import os
import time

import pytest

from accounts import Account, fake_embeddings
from pdfgen import REFUND_POLICY, make_pdf

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL


@pytest.fixture(scope="module")
def user():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app):
        yield Account(app, "bg_user")


@pytest.fixture(autouse=True)
def embeddings(monkeypatch):
    fake_embeddings(monkeypatch)


def settle(user, source_id, seconds=30):
    for _ in range(seconds * 10):
        s = user.get(f"/sources/{source_id}").json()
        if s["status"] not in ("processing", "pending"):
            return s
        time.sleep(0.1)
    raise AssertionError(f"source {source_id} still {s['status']}")


def test_upload_returns_at_once_and_becomes_ready(user):
    r = user.post(f"/projects/{user.project}/sources/file?background=true",
                  files={"file": ("refunds.pdf", make_pdf(REFUND_POLICY), "application/pdf")})
    assert r.status_code == 202, r.text
    assert r.json()["status"] in ("processing", "ready")
    s = settle(user, r.json()["id"])
    assert s["status"] == "ready" and s["chunk_count"] > 0 and s["error"] is None
    assert s["storage_path"].endswith("refunds.pdf")


def test_failures_are_recorded_on_the_source(user):
    r = user.post(f"/projects/{user.project}/sources/file?background=true",
                  files={"file": ("broken.pdf", b"%PDF-1.4 not really a pdf", "application/pdf")})
    assert r.status_code == 202
    s = settle(user, r.json()["id"])
    assert s["status"] == "failed" and s["error"] and s["chunk_count"] == 0

    r = user.post(f"/projects/{user.project}/sources/url?background=true", json={"url": "http://127.0.0.1:9/page"})
    assert r.status_code == 202
    s = settle(user, r.json()["id"])
    assert s["status"] == "failed" and "private or internal" in s["error"]


def test_without_background_the_request_still_waits(user):
    r = user.post(f"/projects/{user.project}/sources/file",
                  files={"file": ("again.pdf", make_pdf(REFUND_POLICY), "application/pdf")})
    assert r.status_code == 201 and r.json()["status"] == "ready"
