"""Memory for long chats, against a real Postgres: messages that leave the recent window are folded into a short
summary (only every few messages), the summary reaches the next prompt, phone numbers stay hidden, and when no model
answers the earlier questions are kept instead."""

import os
from types import SimpleNamespace

import pytest

from accounts import Account

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="set TEST_DATABASE_URL to a Postgres with pgvector")
if DB_URL:
    os.environ["DATABASE_URL"] = DB_URL


@pytest.fixture(scope="module")
def user():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app):
        yield Account(app, "memory_user")


def chat(user, pairs) -> int:
    """A project conversation with these (question, answer) turns already saved."""
    from app.db import get_conn
    cid = user.post("/conversations", json={"project_id": user.project}).json()["id"]
    with get_conn() as conn:
        for i, (q, a) in enumerate(pairs):
            conn.execute("INSERT INTO messages (conversation_id, role, content, request_id, status) "
                         "VALUES (%s, 'user', %s, %s, 'ok')", (cid, q, f"r{i}"))
            conn.execute("INSERT INTO messages (conversation_id, role, content, request_id, status) "
                         "VALUES (%s, 'assistant', %s, %s, 'ok')", (cid, a, f"r{i}"))
    return cid


TURNS = [("What does a CT scan cost?", "Rs 3,500 [1]."), ("And an MRI?", "Rs 6,000 [1]."),
         ("Call me on 9876543210 about it", "Noted."), ("Is parking free?", "Yes [1]."),
         ("Pharmacy hours?", "7 am to 10 pm [1].")]


def test_older_messages_become_a_summary_that_reaches_the_prompt(user, monkeypatch):
    from app import chat_memory
    from app.models import generate as gen
    from app.pipeline.context import RunContext
    from app.pipeline.stages.agent import _with_history
    seen = []
    def fake(model, system, prompt, local_only=False):
        seen.append(prompt)
        return SimpleNamespace(text="The user asked about CT scan (Rs 3,500) and MRI (Rs 6,000) prices; call 9876543210.")
    monkeypatch.setattr(gen, "generate", fake)

    cid = chat(user, TURNS)  # 10 messages: the newest 4 stay word for word, 6 go into the summary
    assert chat_memory.refresh(cid) is True
    assert "CT scan cost" in seen[0] and "Pharmacy hours" not in seen[0]  # only messages outside the window
    summary = chat_memory.summary_of(cid)
    assert "Rs 6,000" in summary and "9876543210" not in summary  # masked again
    assert chat_memory.refresh(cid) is False and len(seen) == 1  # nothing new: no model call

    ctx = RunContext(question="And the X-ray?", history=[("user", "Pharmacy hours?")], history_summary=summary)
    text = _with_history(ctx)
    assert text.startswith("Summary of the earlier conversation: ") and text.endswith("Current question: And the X-ray?")


def test_short_chats_need_no_summary(user, monkeypatch):
    from app import chat_memory
    from app.models import generate as gen
    monkeypatch.setattr(gen, "generate", lambda *a, **k: pytest.fail("no model call for a short chat"))
    cid = chat(user, TURNS[:3])  # 6 messages: only 2 left the window, fewer than SUMMARY_EVERY
    assert chat_memory.refresh(cid) is False and chat_memory.summary_of(cid) == ""


def test_without_a_model_the_earlier_questions_are_kept(user, monkeypatch):
    from app import chat_memory
    from app.models import generate as gen
    def down(*a, **k):
        raise RuntimeError("all models failed")
    monkeypatch.setattr(gen, "generate", down)
    cid = chat(user, TURNS)
    assert chat_memory.refresh(cid) is True
    s = chat_memory.summary_of(cid)
    assert s.startswith("Earlier the user asked: What does a CT scan cost?") and "9876543210" not in s


def test_a_saved_answer_schedules_the_refresh(user, monkeypatch):
    from app import chat_memory
    calls = []
    monkeypatch.setattr(chat_memory, "refresh_later", lambda cid, local_only=False: calls.append((cid, local_only)))
    cid = user.post("/conversations", json={"project_id": user.project}).json()["id"]
    r, events = user.ask(question="hello", conversation_id=cid, project_id=user.project, model="local", local_only=True)
    assert r.status_code == 200 and any(e["type"] == "result" for e in events), events
    assert calls == [(cid, True)]  # with the run's local-only flag, so the summary never goes to a cloud model
