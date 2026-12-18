"""The Database tool: the SQL guard, the SQLite runner's table checks, credentials encryption, the demo database,
the graph rules and the router. No PostgreSQL server or model is needed."""

import sqlite3

import pytest

from app import databases as d
from app import demo_clinic_db
from app.pipeline.graph import Graph
from app.pipeline.stages import router
from app.pipeline.validate import validate_graph
from app.tools import planner, runner


@pytest.fixture
def clinic(tmp_path, monkeypatch):
    path = demo_clinic_db.build(tmp_path / "clinic.sqlite")
    schema = d.read_schema("sqlite", {"path": str(path)})
    monkeypatch.setattr(d, "cached_schema", lambda _id: schema)
    return d.Connection(1, 1, "Clinic", "sqlite", {"path": str(path)}), schema


# ---------------------------------------------------------------- guard

@pytest.mark.parametrize("sql", [
    "SELECT * FROM patients", "select count(*) from appointments;", "WITH x AS (SELECT 1) SELECT * FROM x",
    "SELECT * FROM appointments WHERE updated_status = 'x'",  # 'update' inside a word is fine
    "SELECT copy, lock FROM documents",  # words that only start other statements are fine as names
])
def test_guard_accepts_reads(sql):
    assert d.check_sql(sql, allow_write=False)[0] == "read"


@pytest.mark.parametrize("sql, why", [
    ("", "empty"), ("SELECT 1; DROP TABLE patients", "one statement"), ("SELECT * FROM patients -- hi", "Comments"),
    ("/* x */ SELECT 1", "Comments"), ("PRAGMA table_info(patients)", "PRAGMA"), ("ATTACH 'x.db' AS y", "ATTACH"),
    ("SELECT * FROM sqlite_master", "sqlite_master"), ("SELECT * FROM information_schema.tables", "information_schema"),
    ("SELECT pg_sleep(10)", "pg_sleep"), ("DELETE FROM patients", "read-only"), ("DROP TABLE patients", "DROP"),
    ("WITH x AS (DELETE FROM patients RETURNING *) SELECT * FROM x", "cannot change"),
    ("SELECT * INTO backup FROM patients", "cannot change"), ("VALUES (1)", "Only SELECT"),
])
def test_guard_refuses(sql, why):
    with pytest.raises(d.DatabaseError) as err:
        d.check_sql(sql, allow_write=False)
    assert why.lower() in str(err.value).lower()


def test_guard_writes_only_when_allowed():
    assert d.check_sql("UPDATE appointments SET status = 'cancelled' WHERE id = 3", allow_write=True)[0] == "write"
    with pytest.raises(d.DatabaseError):
        d.check_sql("UPDATE appointments SET status = 'cancelled' WHERE id = 3", allow_write=False)
    with pytest.raises(d.DatabaseError):
        d.check_sql("DROP TABLE appointments", allow_write=True)


def test_cte_names():
    assert d.cte_names("WITH RECURSIVE c(x) AS (SELECT 1), other AS (SELECT 2) SELECT * FROM c") == {"c", "other"}


# ---------------------------------------------------------------- SQLite runner

def test_query_returns_rows_and_text(clinic):
    rec, _ = clinic
    out = d.run_query(rec, "SELECT status, count(*) AS n FROM appointments GROUP BY status ORDER BY status")
    assert out["columns"] == ["status", "n"] and out["rows"]
    text = d.as_text(out)
    assert text.startswith("SQL: SELECT status") and "row(s)" in text


def test_row_limit_and_truncation(clinic):
    rec, _ = clinic
    rec.row_limit = 5
    out = d.run_query(rec, "SELECT * FROM appointments")
    assert len(out["rows"]) == 5 and out["truncated"] is True


def test_allowed_tables_are_enforced_by_sqlite(clinic):
    rec, _ = clinic
    rec.allowed_tables = ["appointments"]
    for sql in ["SELECT * FROM patients",
                "SELECT a.id FROM appointments a, patients p WHERE p.id = a.patient_id",  # comma join
                "SELECT (SELECT name FROM patients LIMIT 1) FROM appointments"]:           # subquery
        with pytest.raises(d.DatabaseError, match="patients"):
            d.run_query(rec, sql)
    assert d.run_query(rec, "SELECT count(*) FROM appointments")["rows"][0][0] > 0


def test_reads_never_write_even_when_connection_allows(clinic):
    rec, _ = clinic
    rec.allow_write = True
    with pytest.raises(d.DatabaseError):
        d.run_query(rec, "DELETE FROM appointments", write=False)


def test_approved_write_changes_rows(clinic):
    rec, _ = clinic
    rec.allow_write = True
    out = d.run_query(rec, "UPDATE appointments SET status = 'cancelled' WHERE id = 1", write=True)
    assert out["kind"] == "write" and out["changed"] == 1
    assert d.as_text(out).endswith("Rows changed: 1")


def test_runaway_query_is_stopped(clinic, monkeypatch):
    rec, _ = clinic
    monkeypatch.setattr(d, "TIMEOUT_S", 0.3)
    with pytest.raises(d.DatabaseError, match="longer than"):
        d.run_query(rec, "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT count(*) FROM c")


def test_sqlite_file_is_opened_read_only(clinic):
    rec, _ = clinic
    conn = d._sqlite_connect(rec.secret["path"], write=False)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("DELETE FROM patients")
    conn.close()


# ---------------------------------------------------------------- credentials and hosts

def test_secrets_round_trip_encrypted(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_SECRET_KEY", "a plain passphrase works too")
    token = d.encrypt({"password": "s3cret!"})
    assert b"s3cret" not in token
    assert d.decrypt(token) == {"password": "s3cret!"}


@pytest.mark.parametrize("host", ["db", "localhost", "127.0.0.1", "mcp-runner", "", "169.254.169.254"])
def test_internal_hosts_are_refused(host):
    with pytest.raises(d.DatabaseError):
        d.check_host(host)


# ---------------------------------------------------------------- demo data, schema text

def test_demo_database_has_records_around_today(clinic):
    rec, schema = clinic
    assert d.table_names(schema) == {"patients", "appointments", "lab_tests"}
    assert "appointments(id INTEGER" in d.schema_text(schema)
    assert d.schema_text(schema, ["patients"]).startswith("patients(")
    upcoming = d.run_query(rec, "SELECT count(*) FROM appointments WHERE status = 'scheduled'")["rows"][0][0]
    assert upcoming > 0


# ---------------------------------------------------------------- graph rules, router, planner

def _graph(tool_config):
    main = ["input", "guardrails", "router", "agent", "output"]
    nodes = [{"id": f"n{i}", "type": t, "config": {}} for i, t in enumerate(main, 1)]
    nodes.append({"id": "db", "type": "tool_sql", "config": tool_config})
    edges = [{"from": f"n{i}", "to": f"n{i + 1}"} for i in range(1, 5)] + [{"from": "db", "to": "n4"}]
    return Graph.model_validate({"nodes": nodes, "edges": edges})


def test_database_block_needs_a_connection():
    assert [e["code"] for e in validate_graph(_graph({}))] == ["sql_no_connection"]
    assert validate_graph(_graph({"connection_ref": 3})) == []


def test_router_sends_data_questions_to_the_database():
    assert router.wants_data("How many appointments are tomorrow?", set())
    assert router.wants_data("repu enni appointments unnayi?", set())
    assert router.wants_data("show me the lab tests", {"lab_tests", "lab tests"})
    assert not router.wants_data("What is the refund policy for cancelled tests?", set())


def test_sql_tools_offered_and_labelled(clinic, monkeypatch):
    rec, _ = clinic
    monkeypatch.setattr(d, "load", lambda _id: rec)
    node = _graph({"connection_ref": 1}).node("db")
    offered = runner.describe([node])
    assert [t["tool"] for t in offered] == ["sql_query"]  # no write tool unless both switches are on
    assert "appointments(" in offered[0]["description"]
    assert runner.label(node, "sql_query") == "Clinic.sql_query"
    rec.allow_write = True
    node.config["allow_write"] = True
    assert [t["tool"] for t in runner.describe([node])] == ["sql_query", "sql_execute"]
    assert runner.describe([node])[1]["read_only"] is False   # the agent stage asks for approval
    prompt = planner.plan_prompt("How many appointments tomorrow?", offered, [])
    assert "tomorrow is" in prompt and "repu = tomorrow" in prompt


def test_runner_runs_sql_and_refuses_unapproved_writes(clinic, monkeypatch):
    rec, _ = clinic
    monkeypatch.setattr(d, "load", lambda _id: rec)
    node = _graph({"connection_ref": 1}).node("db")
    ok = runner.run(runner.ToolCall("db", "sql_query", {"sql": "SELECT count(*) AS n FROM patients"}), {"db": node})
    assert ok["ok"] and ok["table"]["rows"] == [[12]] and "SQL:" in ok["output"]
    bad = runner.run(runner.ToolCall("db", "sql_execute", {"sql": "DELETE FROM patients"}), {"db": node})
    assert not bad["ok"] and "not switched on" in bad["error"]
