"""Database connections: encrypted credentials, the SQL guard, schema reading and safe query execution.

Safety, in layers:
1. Credentials are encrypted at rest (Fernet); the app only ever shows a password-free summary.
2. The guard accepts exactly one SELECT/WITH statement (or, when writes are on, one INSERT/UPDATE/DELETE), with no
   comments, no admin keywords and no system catalogs.
3. Every table the query touches must be in the connection's allowed tables. SQLite checks this with an
   authorizer (the engine itself reports each table read or written); PostgreSQL with EXPLAIN, which lists
   every relation the plan scans, before anything runs; MySQL with EXPLAIN and the statement MySQL rewrites from it
   (every table named with its database), which also refuses other databases on the same server.
4. Reads run read-only (SQLite opened with mode=ro, PostgreSQL and MySQL in a READ ONLY transaction), with a time
   limit and a row limit. Writes additionally wait for a person's approval in the agent stage.
5. A PostgreSQL, MySQL or MongoDB host that is one of this stack's own services (its database included) is refused.
MongoDB is not SQL: its read-only guard is in mongo.py."""

import base64
import ipaddress
import json
import os
import re
import socket
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .config import settings

TIMEOUT_S = 5.0
MAX_OUTPUT_CHARS = 4000
MAX_SCHEMA_TABLES = 40
MAX_SAMPLE_VALUES = 8   # a text column with at most this many distinct values (status, department) lists them
SAMPLE_ROWS = 500
INTERNAL_HOSTS = {"db", "api", "web", "ollama", "mcp-runner", "localhost", "127.0.0.1", "::1", "0.0.0.0"}


class DatabaseError(Exception):
    """A problem to show the user as is (no credentials in the message)."""


# ---------------------------------------------------------------- encryption

def _key() -> bytes:
    env = os.getenv("APP_SECRET_KEY", "").strip()
    if env:
        try:
            Fernet(env.encode())
            return env.encode()
        except ValueError:
            # Any other string: derive a valid key from it, so a plain passphrase also works.
            import hashlib
            return base64.urlsafe_b64encode(hashlib.sha256(env.encode()).digest())
    path = Path(settings.upload_dir) / ".connections.key"
    if path.exists():
        return path.read_bytes().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    key = Fernet.generate_key()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    return key


def encrypt(data: dict) -> bytes:
    return Fernet(_key()).encrypt(json.dumps(data).encode())


def decrypt(token: bytes) -> dict:
    try:
        return json.loads(Fernet(_key()).decrypt(bytes(token)))
    except InvalidToken:
        raise DatabaseError("The saved credentials cannot be read (the encryption key changed). "
                            "Delete this connection and add it again.")


# ---------------------------------------------------------------- connection records

@dataclass
class Connection:
    id: int
    project_id: int
    name: str
    engine: str                  # sqlite | postgres
    secret: dict                 # sqlite: {"path"}; postgres: {"host", "port", "dbname", "user", "password", "sslmode"}
    allow_write: bool = False
    allowed_tables: list[str] | None = None   # None: every table
    row_limit: int = 50


def load(connection_id: int) -> Connection:
    from .db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT id, project_id, name, engine, secret, allow_write, allowed_tables, row_limit "
                           "FROM db_connections WHERE id = %s", (connection_id,)).fetchone()
    if row is None:
        raise DatabaseError("This database connection no longer exists.")
    return Connection(row[0], row[1], row[2], row[3], decrypt(row[4]), row[5], row[6], row[7])


def _internal_ips() -> set[str]:
    ips = set()
    for host in INTERNAL_HOSTS:
        try:
            ips |= {a[4][0] for a in socket.getaddrinfo(host, None)}
        except OSError:
            pass
    return ips


def check_host(host: str) -> None:
    """Refuse this stack's own services (the app's database above all) and link-local / metadata addresses."""
    h = (host or "").strip().lower()
    if not h:
        raise DatabaseError("Enter the database host.")
    if h in INTERNAL_HOSTS:
        raise DatabaseError(f"'{host}' is one of BharatAgent's own services and cannot be connected. To reach a "
                            "database on this computer, use host.docker.internal.")
    try:
        addrs = {a[4][0] for a in socket.getaddrinfo(h, None)}
    except OSError:
        raise DatabaseError(f"The host '{host}' could not be found.")
    internal = _internal_ips()
    for a in addrs:
        ip = ipaddress.ip_address(a.split("%")[0])
        if a in internal or ip.is_link_local or ip.is_unspecified:
            raise DatabaseError(f"The host '{host}' points at an address BharatAgent does not allow.")


# ---------------------------------------------------------------- the SQL guard

READ_START = ("select", "with")
WRITE_START = ("insert", "update", "delete")
ALWAYS_FORBIDDEN = re.compile(
    # Only statement-starting words that could also appear inside a query; COPY, LOCK, ANALYZE etc. can only start a
    # statement, which the first-word check already refuses (and they are common column names).
    r"\b(attach|detach|pragma|drop|alter|create|grant|revoke|truncate|"
    r"load_extension|pg_sleep|pg_read_file|pg_read_binary_file|pg_ls_dir|pg_stat_file|dblink\w*|lo_import|lo_export|"
    r"set_config|pg_terminate_backend|pg_cancel_backend|sqlite_master|sqlite_schema|sqlite_temp_master|"
    r"information_schema|pg_catalog|pg_shadow|pg_authid|pg_user|pg_roles)\b", re.I)
WRITE_WORDS = re.compile(r"\b(insert|update|delete|merge|upsert|replace\s+into|into)\b", re.I)


def check_sql(sql: str, allow_write: bool) -> tuple[str, str]:
    """Returns (kind, statement) with kind "read" or "write", or raises DatabaseError explaining the refusal."""
    s = (sql or "").strip()
    while s.endswith(";"):
        s = s[:-1].rstrip()
    if not s:
        raise DatabaseError("The query is empty.")
    if len(s) > 4000:
        raise DatabaseError("The query is too long (over 4,000 characters).")
    if ";" in s:
        raise DatabaseError("Only one statement can run at a time.")
    if "--" in s or "/*" in s:
        raise DatabaseError("Comments are not allowed in queries.")
    first = s.split(None, 1)[0].lower()
    bad = ALWAYS_FORBIDDEN.search(s)
    if bad:
        raise DatabaseError(f"'{bad.group(0)}' is not allowed. Queries can only read and change table rows.")
    if first in READ_START:
        if WRITE_WORDS.search(s):
            raise DatabaseError("A read query cannot change data.")
        return "read", s
    if first in WRITE_START:
        if not allow_write:
            raise DatabaseError("This connection is read-only. Writing must be switched on for it (and every "
                                "write still needs approval).")
        return "write", s
    raise DatabaseError("Only SELECT queries are allowed (and INSERT, UPDATE or DELETE when writing is switched on).")


CTE_NAME = re.compile(r'(?:\bwith(?:\s+recursive)?|,)\s*"?(\w+)"?\s*(?:\([^()]*\))?\s+as\s*\(', re.I)


def cte_names(sql: str) -> set[str]:
    """Names a WITH clause defines (SQLite reports reads of a recursive CTE like reads of a table)."""
    return {m.lower() for m in CTE_NAME.findall(sql)}


def _allowed(conn_rec: Connection, known: set[str]) -> set[str]:
    allow = {t.lower() for t in (conn_rec.allowed_tables or [])}
    return allow if allow else {t.lower() for t in known}


# ---------------------------------------------------------------- SQLite

SQLITE_ACTIONS = {
    "read": {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE},
}
# Python opens a transaction (BEGIN) itself before a write; the statement cannot contain one (one statement only).
SQLITE_ACTIONS["write"] = SQLITE_ACTIONS["read"] | {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE,
                                                   sqlite3.SQLITE_TRANSACTION}


def _sqlite_connect(path: str, write: bool) -> sqlite3.Connection:
    p = Path(path)
    if not p.exists():
        raise DatabaseError("The SQLite file is missing. Upload it again.")
    uri = f"file:{p.as_posix()}?mode={'rw' if write else 'ro'}"
    conn = sqlite3.connect(uri, uri=True, timeout=TIMEOUT_S, check_same_thread=False)
    conn.execute("PRAGMA query_only = %s" % ("OFF" if write else "ON"))
    return conn


def _sqlite_schema(path: str) -> dict:
    conn = _sqlite_connect(path, write=False)
    try:
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view') "
                                            "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()]
        tables = []
        for name in names[:MAX_SCHEMA_TABLES]:
            q = name.replace('"', "")
            cols = [{"name": c[1], "type": (c[2] or "").upper()} for c in conn.execute(f'PRAGMA table_info("{q}")').fetchall()]
            for c in cols:
                if "CHAR" in c["type"] or "TEXT" in c["type"] or not c["type"]:
                    col = c["name"].replace('"', "")
                    vals = [r[0] for r in conn.execute(f'SELECT DISTINCT "{col}" FROM (SELECT "{col}" FROM "{q}" LIMIT {SAMPLE_ROWS}) '
                                                       f'WHERE "{col}" IS NOT NULL LIMIT {MAX_SAMPLE_VALUES + 1}').fetchall()]
                    _add_values(c, vals)
            tables.append({"name": name, "columns": cols})
        return {"tables": tables}
    finally:
        conn.close()


def _add_values(col: dict, values: list) -> None:
    """Keep the distinct values of a short categorical text column, so the model filters on real values
    ('report ready', not 'ready'). Long free text, names and dates are left out."""
    if 0 < len(values) <= MAX_SAMPLE_VALUES and all(isinstance(v, str) and len(v) <= 30 for v in values):
        if not all(re.fullmatch(r"\d{4}-\d{2}-\d{2}.*|[\d\s:+-]+", v) for v in values):
            col["values"] = sorted(values)


def _sqlite_run(rec: Connection, sql: str, kind: str, known: set[str]) -> tuple[list[str], list[tuple], bool, int | None]:
    allowed = _allowed(rec, known)
    defined = cte_names(sql)
    actions = SQLITE_ACTIONS[kind]
    refused: list[str] = []

    def authorizer(action, arg1, arg2, dbname, source):
        if action not in actions:
            refused.append("this kind of statement")
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() in ("load_extension", "readfile", "writefile"):
            refused.append(f"the function {arg2}")
            return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_READ, sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE):
            table = (arg1 or "").lower()
            if table.startswith("sqlite_") or (table not in allowed and table not in defined):
                refused.append(f"the table '{arg1}'")
                return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    conn = _sqlite_connect(rec.secret["path"], write=(kind == "write"))
    deadline = time.monotonic() + TIMEOUT_S
    conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
    conn.set_authorizer(authorizer)
    try:
        cur = conn.execute(sql)
        if kind == "write":
            changed = cur.rowcount
            conn.commit()
            return [], [], False, changed
        cols = [d[0] for d in (cur.description or [])]
        rows = cur.fetchmany(rec.row_limit + 1)
        return cols, rows[:rec.row_limit], len(rows) > rec.row_limit, None
    except sqlite3.DatabaseError as exc:
        if refused:
            raise DatabaseError(f"Not allowed: {refused[0]}. Allowed tables: {', '.join(sorted(allowed)) or 'none'}.")
        if "interrupted" in str(exc):
            raise DatabaseError(f"The query took longer than {TIMEOUT_S:.0f} seconds and was stopped.")
        raise DatabaseError(f"The database said: {exc}")
    finally:
        conn.close()


# ---------------------------------------------------------------- PostgreSQL

def _pg_connect(secret: dict):
    import psycopg
    check_host(secret.get("host", ""))
    try:
        return psycopg.connect(host=secret["host"], port=int(secret.get("port") or 5432), dbname=secret["dbname"],
                               user=secret["user"], password=secret.get("password", ""),
                               sslmode=secret.get("sslmode") or "prefer", connect_timeout=5,
                               application_name="bharatagent-studio")
    except psycopg.OperationalError as exc:
        msg = str(exc).strip().splitlines()[-1] if str(exc).strip() else "connection failed"
        raise DatabaseError(f"Could not connect: {msg}")


def _pg_schema(secret: dict) -> dict:
    from psycopg import sql as psql
    with _pg_connect(secret) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        rows = conn.execute(
            """SELECT c.table_schema, c.table_name, c.column_name, c.data_type
               FROM information_schema.columns c
               JOIN information_schema.tables t ON t.table_schema = c.table_schema AND t.table_name = c.table_name
               WHERE c.table_schema NOT IN ('pg_catalog', 'information_schema') AND c.table_schema NOT LIKE 'pg_%'
               ORDER BY c.table_schema, c.table_name, c.ordinal_position""").fetchall()
        tables: dict[str, list] = {}
        for schema, table, col, dtype in rows:
            name = table if schema == "public" else f"{schema}.{table}"
            if name not in tables and len(tables) >= MAX_SCHEMA_TABLES:
                continue
            c = {"name": col, "type": dtype.upper()}
            if dtype in ("text", "character varying", "character"):
                try:
                    vals = [r[0] for r in conn.execute(psql.SQL(
                        "SELECT DISTINCT {c} FROM (SELECT {c} FROM {s}.{t} LIMIT %s) x WHERE {c} IS NOT NULL LIMIT %s").format(
                        c=psql.Identifier(col), s=psql.Identifier(schema), t=psql.Identifier(table)),
                        (SAMPLE_ROWS, MAX_SAMPLE_VALUES + 1)).fetchall()]
                    _add_values(c, vals)
                except Exception:
                    conn.rollback()
                    conn.execute("SET TRANSACTION READ ONLY")
            tables.setdefault(name, []).append(c)
    return {"tables": [{"name": n, "columns": c} for n, c in tables.items()]}


def _pg_relations(plan) -> set[str]:
    found = set()
    if isinstance(plan, dict):
        if "Relation Name" in plan:
            schema = plan.get("Schema", "public")
            found.add(plan["Relation Name"] if schema == "public" else f"{schema}.{plan['Relation Name']}")
        for v in plan.values():
            found |= _pg_relations(v)
    elif isinstance(plan, list):
        for v in plan:
            found |= _pg_relations(v)
    return found


def _pg_run(rec: Connection, sql: str, kind: str, known: set[str]) -> tuple[list[str], list[tuple], bool, int | None]:
    import psycopg
    allowed = _allowed(rec, known)
    with _pg_connect(rec.secret) as conn:
        try:
            if kind == "read":
                conn.execute("SET TRANSACTION READ ONLY")
            conn.execute(f"SET LOCAL statement_timeout = {int(TIMEOUT_S * 1000)}")
            plan = conn.execute(f"EXPLAIN (FORMAT JSON) {sql}").fetchone()[0]
            touched = {t.lower() for t in _pg_relations(plan)}
            outside = sorted(touched - allowed)
            if outside:
                raise DatabaseError(f"Not allowed: the table '{outside[0]}'. Allowed tables: "
                                    f"{', '.join(sorted(allowed)) or 'none'}.")
            cur = conn.execute(sql)
            if kind == "write":
                changed = cur.rowcount
                conn.commit()
                return [], [], False, changed
            cols = [d.name for d in (cur.description or [])]
            rows = cur.fetchmany(rec.row_limit + 1)
            conn.rollback()
            return cols, rows[:rec.row_limit], len(rows) > rec.row_limit, None
        except psycopg.errors.QueryCanceled:
            raise DatabaseError(f"The query took longer than {TIMEOUT_S:.0f} seconds and was stopped.")
        except psycopg.Error as exc:
            raise DatabaseError(f"The database said: {str(exc).strip().splitlines()[0]}")


# ---------------------------------------------------------------- MySQL

# Functions and words that only MySQL has: waiting, reading server files, writing files, server internals.
MYSQL_FORBIDDEN = re.compile(
    r"\b(sleep|benchmark|load_file|get_lock|release_lock|is_free_lock|sys_exec|sys_eval)\s*\(|"
    r"\b(outfile|dumpfile|infile|performance_schema|handler|lock\s+tables?|unlock\s+tables?)\b|"
    r"\b(mysql|sys)\s*`?\s*\.", re.I)


def _my_connect(secret: dict, timeout: float = TIMEOUT_S + 5):
    import ssl as ssl_lib
    import pymysql
    check_host(secret.get("host", ""))
    mode = secret.get("sslmode") or "prefer"
    args = dict(host=secret["host"], port=int(secret.get("port") or 3306), user=secret["user"],
                password=secret.get("password", ""), database=secret["dbname"], connect_timeout=5,
                read_timeout=timeout, write_timeout=timeout, charset="utf8mb4", autocommit=False,
                local_infile=False, program_name="bharatagent-studio")

    def attempt(use_ssl: bool):
        if use_ssl:
            ctx = ssl_lib.create_default_context()
            if mode != "verify-full":
                ctx.check_hostname, ctx.verify_mode = False, ssl_lib.CERT_NONE
            return pymysql.connect(ssl=ctx, **args)
        return pymysql.connect(ssl_disabled=True, **args)
    try:
        if mode == "disable":
            return attempt(False)
        try:
            return attempt(True)
        except pymysql.err.OperationalError as exc:
            if mode != "prefer" or "ssl" not in str(exc).lower():
                raise
            return attempt(False)  # "prefer": the server does not offer encryption
    except pymysql.err.MySQLError as exc:
        raise DatabaseError(f"Could not connect: {exc.args[-1] if exc.args else exc}")


def _my_quote(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


def _my_schema(secret: dict) -> dict:
    conn = _my_connect(secret)
    try:
        with conn.cursor() as cur:
            cur.execute("START TRANSACTION READ ONLY")
            cur.execute("""SELECT table_name, column_name, data_type FROM information_schema.columns
                           WHERE table_schema = DATABASE() ORDER BY table_name, ordinal_position""")
            rows = cur.fetchall()
            tables: dict[str, list] = {}
            for table, col, dtype in rows:
                if table not in tables and len(tables) >= MAX_SCHEMA_TABLES:
                    continue
                c = {"name": col, "type": str(dtype).upper()}
                if str(dtype).lower() in ("char", "varchar", "text", "tinytext", "mediumtext", "enum"):
                    try:
                        cur.execute(f"SELECT DISTINCT x.v FROM (SELECT {_my_quote(col)} AS v FROM {_my_quote(table)} "
                                    f"LIMIT %s) x WHERE x.v IS NOT NULL LIMIT %s", (SAMPLE_ROWS, MAX_SAMPLE_VALUES + 1))
                        _add_values(c, [r[0] for r in cur.fetchall()])
                    except Exception:
                        pass
                tables.setdefault(table, []).append(c)
        conn.rollback()
    except Exception as exc:
        import pymysql
        if isinstance(exc, pymysql.err.MySQLError):
            raise DatabaseError(f"The database said: {exc.args[-1] if exc.args else exc}")
        raise
    finally:
        conn.close()
    return {"tables": [{"name": n, "columns": c} for n, c in tables.items()]}


# After EXPLAIN, MySQL's note 1003 holds the statement rewritten with every real table written as `db`.`table`
# (columns are `db`.`alias`.`col`; WITH and derived-table names have no database part). Works for SELECT, INSERT,
# UPDATE and DELETE on MySQL 5.7 and 8.x, unlike the JSON plan, which shows aliases and no tables for some UPDATEs.
QUALIFIED = re.compile(r"(?<![`.])`((?:[^`]|``)+)`\.`((?:[^`]|``)+)`(?!\.)")


def _my_tables(rewritten: str, databases: set[str]) -> set[tuple[str, str]]:
    """(database, table) for every table (or view, or stored function) the rewritten statement uses. A derived
    table's column (`alias`.`col`) has the same shape, so only pairs whose first part is a database on the server
    count; a real table always qualifies, so nothing can hide behind this filter."""
    found = {(a.replace("``", "`"), b.replace("``", "`")) for a, b in QUALIFIED.findall(rewritten)}
    return {(a, b) for a, b in found if a.lower() in databases}


def _my_run(rec: Connection, sql: str, kind: str, known: set[str]) -> tuple[list[str], list[tuple], bool, int | None]:
    import pymysql
    bad = MYSQL_FORBIDDEN.search(sql)
    if bad:
        raise DatabaseError(f"'{bad.group(0).strip()}' is not allowed. Queries can only read and change table rows.")
    allowed = _allowed(rec, known)
    conn = _my_connect(rec.secret)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DATABASE()")
            current = cur.fetchone()[0]
            cur.execute("SELECT lower(schema_name) FROM information_schema.schemata")
            dbs = {r[0] for r in cur.fetchall()}
            cur.execute(f"SET SESSION max_execution_time = {int(TIMEOUT_S * 1000)}")
            cur.execute("START TRANSACTION READ ONLY" if kind == "read" else "START TRANSACTION")
            cur.execute(f"EXPLAIN {sql}")
            cur.fetchall()
            cur.execute("SHOW WARNINGS")
            rewritten = next((r[2] for r in cur.fetchall() if r[1] == 1003), None)
            if rewritten is None:
                raise DatabaseError("Could not check which tables this query uses, so it was not run.")
            used = _my_tables(rewritten, dbs)
            other = sorted({db for db, _ in used if db.lower() != current.lower()})
            if other:
                raise DatabaseError(f"Not allowed: another database ('{other[0]}'). Only this connection's database "
                                    "can be used.")
            outside = sorted({t.lower() for _, t in used} - allowed)
            if outside:
                raise DatabaseError(f"Not allowed: the table '{outside[0]}'. Allowed tables: "
                                    f"{', '.join(sorted(allowed)) or 'none'}.")
            changed = cur.execute(sql)
            if kind == "write":
                conn.commit()
                return [], [], False, changed
            cols = [d[0] for d in (cur.description or [])]
            rows = cur.fetchmany(rec.row_limit + 1)
            conn.rollback()
            return cols, [tuple(r) for r in rows[:rec.row_limit]], len(rows) > rec.row_limit, None
    except pymysql.err.MySQLError as exc:
        code = exc.args[0] if exc.args else None
        if code in (3024, 1317):  # the time limit (max_execution_time) stopped it
            raise DatabaseError(f"The query took longer than {TIMEOUT_S:.0f} seconds and was stopped.")
        raise DatabaseError(f"The database said: {exc.args[-1] if exc.args else exc}")
    finally:
        conn.close()


# ---------------------------------------------------------------- public API

ENGINE_NAMES = {"sqlite": "SQLite", "postgres": "PostgreSQL", "mysql": "MySQL", "mongodb": "MongoDB"}


def read_schema(engine: str, secret: dict) -> dict:
    if engine == "sqlite":
        try:
            return _sqlite_schema(secret["path"])
        except sqlite3.DatabaseError as exc:
            raise DatabaseError(f"This is not a readable SQLite database: {exc}")
    if engine == "mysql":
        return _my_schema(secret)
    if engine == "mongodb":
        from . import mongo
        return mongo.read_schema(secret)
    return _pg_schema(secret)


def schema_text(schema: dict | None, allowed: list[str] | None = None, limit: int = 2500) -> str:
    """Compact schema for the planner prompt: appointments(id INTEGER, patient_id INTEGER, ...); ..."""
    allow = {t.lower() for t in (allowed or [])}
    parts = []
    for t in (schema or {}).get("tables", []):
        if allow and t["name"].lower() not in allow:
            continue
        cols = ", ".join(f"{c['name']} {c['type']}".strip() + (" [" + "|".join(f"'{v}'" for v in c["values"]) + "]"
                         if c.get("values") else "") for c in t["columns"])
        parts.append(f"{t['name']}({cols})")
    text = "; ".join(parts)
    return text if len(text) <= limit else text[:limit] + "…"


def table_names(schema: dict | None) -> set[str]:
    return {t["name"] for t in (schema or {}).get("tables", [])}


def cached_schema(connection_id: int) -> dict | None:
    from .db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT schema_cache FROM db_connections WHERE id = %s", (connection_id,)).fetchone()
    return row[0] if row else None


def run_query(rec: Connection, sql: str, write: bool = False) -> dict:
    """Run one guarded statement. write=False refuses writes even when the connection allows them (a write must go
    through the approval-gated sql_execute tool). Returns {"kind", "sql", "columns", "rows", "truncated",
    "changed", "ms"}."""
    if rec.engine == "mongodb":
        if write:
            raise DatabaseError("MongoDB connections are read-only.")
        from . import mongo
        return mongo.run(rec, sql, table_names(cached_schema(rec.id)))
    kind, stmt = check_sql(sql, allow_write=write and rec.allow_write)
    known = table_names(cached_schema(rec.id))
    start = time.perf_counter()
    runner = {"sqlite": _sqlite_run, "mysql": _my_run}.get(rec.engine, _pg_run)
    cols, rows, truncated, changed = runner(rec, stmt, kind, known)
    return {"kind": kind, "sql": stmt, "columns": cols, "rows": [[_plain(v) for v in r] for r in rows],
            "truncated": truncated, "changed": changed, "ms": round((time.perf_counter() - start) * 1000)}


def _plain(v):
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    return str(v)


def as_text(result: dict) -> str:
    """The query result as the numbered source the model reads and cites."""
    if result["kind"] == "write":
        return f"SQL: {result['sql']}\nRows changed: {result['changed']}"
    label = "Query" if result["sql"].lstrip().startswith("{") else "SQL"  # MongoDB queries are JSON
    lines = [f"{label}: {result['sql']}", "Columns: " + " | ".join(result["columns"])]
    for i, r in enumerate(result["rows"], 1):
        lines.append(f"{i}. " + " | ".join("" if v is None else str(v) for v in r))
    if not result["rows"]:
        lines.append("(no rows)")
    lines.append(f"{len(result['rows'])} row(s)" + (", more rows exist but were not shown" if result["truncated"] else ""))
    text = "\n".join(lines)
    return text if len(text) <= MAX_OUTPUT_CHARS else text[:MAX_OUTPUT_CHARS] + "\n… (cut to fit)"
