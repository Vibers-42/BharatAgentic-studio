"""MySQL connections: the MySQL-only guard (no server needed), then the real thing against a MySQL server when
TEST_MYSQL_HOST is set (root password in TEST_MYSQL_ROOT_PASSWORD). Checks: schema reading, read-only reads, the
table allow-list, other databases on the same server, WITH blocks, aliases, time limit, approved writes,
and the add-connection route."""

import os
import uuid

import pytest

from app import databases as d


# ---------------------------------------------------------------- no server

@pytest.mark.parametrize("sql", [
    "SELECT SLEEP(5)", "SELECT benchmark(1000000, md5('x'))", "SELECT LOAD_FILE('/etc/passwd')",
    "SELECT * FROM orders INTO OUTFILE '/tmp/x'", "SELECT * FROM mysql.user", "SELECT * FROM `mysql`.user",
    "SELECT * FROM performance_schema.threads", "SELECT get_lock('x', 10)", "SELECT * FROM sys.session",
])
def test_mysql_only_tricks_are_refused(sql):
    assert d.MYSQL_FORBIDDEN.search(sql)


@pytest.mark.parametrize("sql", [
    "SELECT * FROM orders", "SELECT sleep_hours FROM patients", "SELECT handler_name FROM shifts",
    "SELECT o.id, c.name FROM orders o JOIN customers c ON c.id = o.customer_id",
])
def test_ordinary_queries_pass_the_mysql_check(sql):
    assert not d.MYSQL_FORBIDDEN.search(sql)


def test_tables_are_read_from_mysqls_rewritten_statement():
    rewritten = ("/* select#1 */ select `shop`.`o`.`id` AS `id` from `shop`.`orders` `o` join `shop`.`customers` `c` "
                 "where ((`shop`.`c`.`id` = `shop`.`o`.`customer_id`) and `shop`.`o`.`id` in (select `x`.`id` from `w` `x`))")
    dbs = {"shop", "hr", "od`d"}
    assert d._my_tables(rewritten, dbs) == {("shop", "orders"), ("shop", "customers")}  # `x`.`id` is a column
    assert d._my_tables("update `shop`.`orders` `o` set `shop`.`o`.`status` = 'x'", dbs) == {("shop", "orders")}
    assert d._my_tables("select 1 from `od``d`.`t` join `hr`.`salaries`", dbs) == {("od`d", "t"), ("hr", "salaries")}


# ---------------------------------------------------------------- a real MySQL server

HOST = os.getenv("TEST_MYSQL_HOST")
server = pytest.mark.skipif(not HOST, reason="set TEST_MYSQL_HOST to a MySQL server")


@pytest.fixture(scope="module")
def shop():
    import pymysql
    root = pymysql.connect(host=HOST, user="root", password=os.environ["TEST_MYSQL_ROOT_PASSWORD"], autocommit=True)
    db, other, user, pw = f"shop_{uuid.uuid4().hex[:6]}", f"hr_{uuid.uuid4().hex[:6]}", f"agent_{uuid.uuid4().hex[:6]}", "Agent-pw-42"
    with root.cursor() as c:
        for name in (db, other):
            c.execute(f"CREATE DATABASE {name}")
        c.execute(f"CREATE TABLE {db}.customers (id INT PRIMARY KEY, name VARCHAR(50), city VARCHAR(30))")
        c.execute(f"CREATE TABLE {db}.orders (id INT PRIMARY KEY, customer_id INT, status VARCHAR(20), total INT)")
        c.execute(f"CREATE TABLE {db}.secrets (id INT PRIMARY KEY, note VARCHAR(50))")
        c.execute(f"CREATE TABLE {other}.salaries (id INT PRIMARY KEY, amount INT)")
        c.execute(f"INSERT INTO {db}.customers VALUES (1,'Asha','Kakinada'),(2,'Ravi','Rajahmundry'),(3,'Meena','Kakinada')")
        c.executemany(f"INSERT INTO {db}.orders VALUES (%s,%s,%s,%s)",
                      [(i, 1 + i % 3, ["pending", "shipped", "cancelled"][i % 3], 100 * i) for i in range(1, 301)])
        c.execute(f"INSERT INTO {db}.secrets VALUES (1,'do not read')")
        c.execute(f"INSERT INTO {other}.salaries VALUES (1, 90000)")
        c.execute(f"CREATE USER '{user}'@'%' IDENTIFIED BY '{pw}'")
        # The user can technically read the other database too: only the app's checks keep the agent out of it.
        c.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {db}.* TO '{user}'@'%'")
        c.execute(f"GRANT SELECT ON {other}.* TO '{user}'@'%'")
    secret = {"host": HOST, "port": 3306, "dbname": db, "user": user, "password": pw, "sslmode": "prefer"}
    yield secret, other
    with root.cursor() as c:
        c.execute(f"DROP DATABASE {db}")
        c.execute(f"DROP DATABASE {other}")
        c.execute(f"DROP USER '{user}'@'%'")
    root.close()


@pytest.fixture
def conn(shop, monkeypatch):
    secret, _ = shop
    schema = d.read_schema("mysql", secret)
    monkeypatch.setattr(d, "cached_schema", lambda _id: schema)
    return d.Connection(1, 1, "Shop", "mysql", secret, allowed_tables=["customers", "orders"], row_limit=50), schema


@server
def test_schema_lists_tables_columns_and_sample_values(conn):
    _, schema = conn
    tables = {t["name"]: t for t in schema["tables"]}
    assert set(tables) == {"customers", "orders", "secrets"}
    status = next(c for c in tables["orders"]["columns"] if c["name"] == "status")
    assert status["type"] == "VARCHAR" and set(status["values"]) == {"pending", "shipped", "cancelled"}


@server
def test_reads_return_rows_with_a_row_limit(conn):
    rec, _ = conn
    r = d.run_query(rec, "SELECT c.city, count(*) AS n FROM orders o JOIN customers c ON c.id = o.customer_id "
                         "GROUP BY c.city ORDER BY n DESC")
    assert r["columns"] == ["city", "n"] and r["rows"][0] == ["Kakinada", 200]
    r = d.run_query(rec, "SELECT id FROM orders ORDER BY id")
    assert len(r["rows"]) == 50 and r["truncated"] is True
    assert "Kakinada | 200" in d.as_text(d.run_query(rec, "SELECT c.city, count(*) FROM orders o JOIN customers c "
                                                          "ON c.id = o.customer_id GROUP BY c.city ORDER BY 2 DESC"))


@server
@pytest.mark.parametrize("sql, why", [
    ("SELECT * FROM secrets", "the table 'secrets'"),
    ("SELECT * FROM orders WHERE id IN (SELECT id FROM secrets)", "the table 'secrets'"),
    ("WITH secrets AS (SELECT * FROM secrets) SELECT * FROM secrets", "the table 'secrets'"),
    ("WITH c AS (SELECT * FROM orders) SELECT * FROM c JOIN secrets s ON s.id = c.id", "the table 'secrets'"),
    ("SELECT SLEEP(3)", "SLEEP"),
])
def test_refused_reads(conn, sql, why):
    rec, _ = conn
    with pytest.raises(d.DatabaseError, match=why):
        d.run_query(rec, sql)


@server
def test_another_database_on_the_same_server_is_refused(conn, shop):
    rec, _ = conn
    _, other = shop
    with pytest.raises(d.DatabaseError, match="another database"):
        d.run_query(rec, f"SELECT * FROM {other}.salaries")
    with pytest.raises(d.DatabaseError, match="another database"):
        d.run_query(rec, f"SELECT o.id FROM orders o JOIN `{other}`.salaries s ON s.id = o.id")


@server
def test_runaway_query_is_stopped(conn, monkeypatch):
    rec, _ = conn
    monkeypatch.setattr(d, "TIMEOUT_S", 0.3)
    with pytest.raises(d.DatabaseError, match="longer than"):
        d.run_query(rec, "SELECT sum(a.total * b.total + c.id) FROM orders a, orders b, orders c")


@server
def test_writes_need_permission_and_then_change_rows(conn, shop):
    rec, _ = conn
    with pytest.raises(d.DatabaseError, match="read-only"):
        d.run_query(rec, "UPDATE orders SET status = 'cancelled' WHERE id = 1", write=True)
    writable = d.Connection(1, 1, "Shop", "mysql", rec.secret, allow_write=True, allowed_tables=["orders"])
    with pytest.raises(d.DatabaseError, match="read-only"):  # reads never write, even on a writable connection
        d.run_query(writable, "UPDATE orders SET status = 'cancelled' WHERE id = 1")
    r = d.run_query(writable, "UPDATE orders SET status = 'refunded' WHERE id = 1", write=True)
    assert r["kind"] == "write" and r["changed"] == 1
    assert d.run_query(writable, "SELECT status FROM orders WHERE id = 1")["rows"] == [["refunded"]]
    with pytest.raises(d.DatabaseError, match="the table 'customers'"):  # writes obey the allow-list too
        d.run_query(writable, "DELETE FROM customers WHERE id = 3", write=True)


@server
def test_add_connection_route(shop):
    db_url = os.getenv("TEST_DATABASE_URL")
    if not db_url:
        pytest.skip("needs TEST_DATABASE_URL too")
    os.environ["DATABASE_URL"] = db_url
    from fastapi.testclient import TestClient
    from accounts import Account
    from app.main import app
    secret, _ = shop
    with TestClient(app):
        owner = Account(app, "mysql_owner")
        r = owner.post(f"/projects/{owner.project}/databases/mysql",
                       json={"name": "Shop", **{k: secret[k] for k in ("host", "dbname", "user", "password")}})
        assert r.status_code == 201, r.text
        assert r.json()["engine"] == "mysql" and r.json()["summary"].startswith("MySQL · ")
        assert secret["password"] not in r.text
        assert {t["name"] for t in r.json()["tables"]} == {"customers", "orders", "secrets"}
        bad = owner.post(f"/projects/{owner.project}/databases/mysql",
                         json={"name": "x", **{k: secret[k] for k in ("host", "dbname", "user")}, "password": "wrong"})
        assert bad.status_code == 400 and "Could not connect" in bad.json()["detail"]
