"""HTML files and pasted text as sources, against a real Postgres with fake embeddings."""

import os

import pytest

from accounts import Account, fake_embeddings

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL

PAGE = b"""<!doctype html><html><head><title>Clinic FAQ</title><style>p{color:red}</style></head>
<body><nav>Home | About</nav><h1>Timings</h1><p>The clinic is open from 8 AM to 8 PM on weekdays.</p>
<script>alert('x')</script></body></html>"""


@pytest.fixture(scope="module")
def user():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app):
        yield Account(app, "types_user")


@pytest.fixture(autouse=True)
def embeddings(monkeypatch):
    fake_embeddings(monkeypatch)


def chunk_text(source_id):
    from app.db import get_conn
    with get_conn() as conn:
        return " ".join(r[0] for r in conn.execute("SELECT content FROM chunks WHERE source_ref = %s", (source_id,)))


def test_html_file_is_read_as_text(user):
    r = user.post(f"/projects/{user.project}/sources/file", files={"file": ("faq.html", PAGE, "text/html")})
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["kind"] == "html" and s["status"] == "ready" and s["chunk_count"] >= 1
    text = chunk_text(s["id"])
    assert "Clinic FAQ" in text and "8 AM to 8 PM" in text and "alert(" not in text and "color:red" not in text


def test_pasted_text_becomes_a_txt_source(user):
    r = user.post(f"/projects/{user.project}/sources/text",
                  json={"title": "Holiday notice / Dec", "text": "The clinic is closed on 25 December."})
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["kind"] == "text" and s["title"].endswith(".txt") and "/" not in s["title"] and s["status"] == "ready"
    assert "closed on 25 December" in chunk_text(s["id"])
    assert user.get(f"/sources/{s['id']}/file").content == b"The clinic is closed on 25 December."


@pytest.mark.parametrize("body", [{"title": "x", "text": ""}, {"title": "", "text": "hello"}, {"title": "x", "text": "   "}])
def test_empty_pasted_text_is_refused(user, body):
    assert user.post(f"/projects/{user.project}/sources/text", json=body).status_code in (400, 422)
