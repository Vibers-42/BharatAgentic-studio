"""Project databases: connect a PostgreSQL or MySQL database or a SQLite file (or the demo clinic database), see its tables,
try a read-only query, change its permissions, delete it. Viewers see the list; contributors can try queries;
only workspace owners and admins can add, change or delete a connection, because a connection gives every agent
in the project access to that data."""

import uuid
from pathlib import Path

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .. import databases, demo_clinic_db
from ..access import not_found, project_access, require_project
from ..auth import User, current_user
from ..config import settings
from ..db import get_conn

router = APIRouter()

COLUMNS = ["id", "project_id", "name", "engine", "summary", "allow_write", "allowed_tables", "row_limit",
           "schema_cache", "last_error", "last_tested_at", "created_at"]


class PostgresRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    host: Annotated[str, Field(max_length=300)]
    port: int = 5432
    dbname: Annotated[str, Field(max_length=300)]
    user: Annotated[str, Field(max_length=300)]
    password: Annotated[str, Field(max_length=200)] = ""
    sslmode: Annotated[str, Field(max_length=20)] = "prefer"


class MySQLRequest(PostgresRequest):
    port: int = 3306


class MongoRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    host: Annotated[str, Field(max_length=300)]
    port: int = 27017
    dbname: Annotated[str, Field(max_length=300)]
    user: Annotated[str, Field(max_length=300)] = ""
    password: Annotated[str, Field(max_length=200)] = ""
    auth_source: Annotated[str, Field(max_length=100)] = "admin"
    tls: bool = False


class UpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    allow_write: bool | None = None
    allowed_tables: list[str] | None = None
    row_limit: int | None = Field(default=None, ge=1, le=500)


class QueryRequest(BaseModel):
    sql: Annotated[str, Field(max_length=5000)]


def _json(row: dict, can_manage: bool) -> dict:
    schema = row.pop("schema_cache") or {}
    row["tables"] = [{"name": t["name"], "columns": [c["name"] for c in t["columns"]]} for t in schema.get("tables", [])]
    row["can_manage"] = can_manage
    return row


def _get(connection_id: int) -> dict:
    with get_conn() as conn:
        row = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM db_connections WHERE id = %s", (connection_id,)).fetchone()
    if row is None:
        raise not_found("No such database connection.")
    return dict(zip(COLUMNS, row))


def require_connection(user: User, connection_id: int, need: str = "view") -> tuple[dict, object]:
    row = _get(connection_id)
    if project_access(user.id, row["project_id"]) is None:
        raise not_found("No such database connection.")
    return row, require_project(user, row["project_id"], need)


def _save(project_id: int, user: User, name: str, engine: str, secret: dict, summary: str, schema: dict) -> dict:
    with get_conn() as conn:
        cid = conn.execute(
            "INSERT INTO db_connections (project_id, name, engine, secret, summary, schema_cache, last_tested_at, "
            "created_by) VALUES (%s, %s, %s, %s, %s, %s, now(), %s) RETURNING id",
            (project_id, name.strip(), engine, databases.encrypt(secret), summary, Jsonb(schema), user.id)).fetchone()[0]
    return _json(_get(cid), True)


def _db_dir(project_id: int) -> Path:
    return Path(settings.upload_dir) / f"project_{project_id}" / "databases"


@router.get("/projects/{project_id}/databases")
def list_databases(project_id: int, user: User = Depends(current_user)):
    access = require_project(user, project_id)
    with get_conn() as conn:
        rows = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM db_connections WHERE project_id = %s ORDER BY id",
                            (project_id,)).fetchall()
    return [_json(dict(zip(COLUMNS, r)), access.can_manage) for r in rows]


@router.post("/projects/{project_id}/databases/postgres", status_code=201)
def add_postgres(project_id: int, req: PostgresRequest, user: User = Depends(current_user)):
    require_project(user, project_id, "manage")
    if req.sslmode not in ("disable", "prefer", "require", "verify-ca", "verify-full"):
        raise HTTPException(400, "Unknown SSL mode.")
    secret = {"host": req.host.strip(), "port": req.port, "dbname": req.dbname.strip(), "user": req.user.strip(),
              "password": req.password, "sslmode": req.sslmode}
    try:
        schema = databases.read_schema("postgres", secret)  # test before saving: a connection that fails is not kept
    except databases.DatabaseError as exc:
        raise HTTPException(400, str(exc))
    summary = f"PostgreSQL · {secret['user']}@{secret['host']}:{secret['port']}/{secret['dbname']}"
    return _save(project_id, user, req.name, "postgres", secret, summary, schema)


@router.post("/projects/{project_id}/databases/mysql", status_code=201)
def add_mysql(project_id: int, req: MySQLRequest, user: User = Depends(current_user)):
    require_project(user, project_id, "manage")
    if req.sslmode not in ("disable", "prefer", "require", "verify-full"):
        raise HTTPException(400, "Unknown SSL mode.")
    secret = {"host": req.host.strip(), "port": req.port, "dbname": req.dbname.strip(), "user": req.user.strip(),
              "password": req.password, "sslmode": req.sslmode}
    try:
        schema = databases.read_schema("mysql", secret)  # test before saving: a connection that fails is not kept
    except databases.DatabaseError as exc:
        raise HTTPException(400, str(exc))
    summary = f"MySQL · {secret['user']}@{secret['host']}:{secret['port']}/{secret['dbname']}"
    return _save(project_id, user, req.name, "mysql", secret, summary, schema)


@router.post("/projects/{project_id}/databases/mongodb", status_code=201)
def add_mongodb(project_id: int, req: MongoRequest, user: User = Depends(current_user)):
    """A read-only MongoDB connection (find and safe aggregation only; see mongo.py)."""
    require_project(user, project_id, "manage")
    secret = {"host": req.host.strip(), "port": req.port, "dbname": req.dbname.strip(), "user": req.user.strip(),
              "password": req.password, "auth_source": req.auth_source.strip() or "admin", "tls": req.tls}
    try:
        schema = databases.read_schema("mongodb", secret)  # test before saving: a connection that fails is not kept
    except databases.DatabaseError as exc:
        raise HTTPException(400, str(exc))
    who = f"{secret['user']}@" if secret["user"] else ""
    summary = f"MongoDB · {who}{secret['host']}:{secret['port']}/{secret['dbname']} · read-only"
    return _save(project_id, user, req.name, "mongodb", secret, summary, schema)


def _store_sqlite(project_id: int, data: bytes) -> Path:
    folder = _db_dir(project_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}.sqlite"
    path.write_bytes(data)
    return path


@router.post("/projects/{project_id}/databases/sqlite", status_code=201)
def add_sqlite(project_id: int, name: str = Form(...), file: UploadFile = File(...), user: User = Depends(current_user)):
    require_project(user, project_id, "manage")
    data = file.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {settings.max_upload_mb} MB.")
    if not data.startswith(b"SQLite format 3\x00"):
        raise HTTPException(400, "This is not a SQLite database file.")
    path = _store_sqlite(project_id, data)
    try:
        schema = databases.read_schema("sqlite", {"path": str(path)})
    except databases.DatabaseError as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(400, str(exc))
    label = (file.filename or "database.sqlite")[:80]
    return _save(project_id, user, name, "sqlite", {"path": str(path)}, f"SQLite file · {label}", schema)


@router.post("/projects/{project_id}/databases/demo", status_code=201)
def add_demo(project_id: int, user: User = Depends(current_user)):
    """The fictional clinic database (patients, appointments, lab tests), for trying the Database tool."""
    require_project(user, project_id, "manage")
    folder = _db_dir(project_id)
    path = demo_clinic_db.build(folder / f"{uuid.uuid4().hex}.sqlite")
    schema = databases.read_schema("sqlite", {"path": str(path)})
    return _save(project_id, user, "Clinic records (demo)", "sqlite", {"path": str(path)},
                 "SQLite file · fictional clinic data", schema)


@router.post("/databases/{connection_id}/test")
def test_connection(connection_id: int, user: User = Depends(current_user)):
    row, access = require_connection(user, connection_id, "contribute")
    rec = databases.load(connection_id)
    try:
        schema = databases.read_schema(rec.engine, rec.secret)
        error = None
    except databases.DatabaseError as exc:
        schema, error = None, str(exc)
    with get_conn() as conn:
        if schema is not None:
            conn.execute("UPDATE db_connections SET schema_cache = %s, last_error = NULL, last_tested_at = now(), "
                         "updated_at = now() WHERE id = %s", (Jsonb(schema), connection_id))
        else:
            conn.execute("UPDATE db_connections SET last_error = %s, last_tested_at = now() WHERE id = %s",
                         (error, connection_id))
    return {"ok": error is None, "error": error, "connection": _json(_get(connection_id), access.can_manage)}


@router.patch("/databases/{connection_id}")
def update_connection(connection_id: int, req: UpdateRequest, user: User = Depends(current_user)):
    row, access = require_connection(user, connection_id, "manage")
    sets, args = [], []
    if req.name is not None:
        sets.append("name = %s"); args.append(req.name.strip())
    if req.allow_write and row["engine"] == "mongodb":
        raise HTTPException(400, "MongoDB connections are read-only.")
    if req.allow_write is not None:
        sets.append("allow_write = %s"); args.append(req.allow_write)
    if req.allowed_tables is not None:
        known = {t.lower(): t for t in databases.table_names(databases.cached_schema(connection_id))}
        unknown = [t for t in req.allowed_tables if t.lower() not in known]
        if unknown:
            raise HTTPException(400, f"Unknown table: {unknown[0]}.")
        sets.append("allowed_tables = %s"); args.append([known[t.lower()] for t in req.allowed_tables] or None)
    if req.row_limit is not None:
        sets.append("row_limit = %s"); args.append(req.row_limit)
    if sets:
        with get_conn() as conn:
            conn.execute(f"UPDATE db_connections SET {', '.join(sets)}, updated_at = now() WHERE id = %s",
                         (*args, connection_id))
    return _json(_get(connection_id), access.can_manage)


@router.delete("/databases/{connection_id}", status_code=204)
def delete_connection(connection_id: int, user: User = Depends(current_user)):
    require_connection(user, connection_id, "manage")
    rec = databases.load(connection_id)
    with get_conn() as conn:
        conn.execute("DELETE FROM db_connections WHERE id = %s", (connection_id,))
    if rec.engine == "sqlite":
        p = Path(rec.secret.get("path", ""))
        if p.is_file() and _db_dir(rec.project_id) in p.parents:
            p.unlink(missing_ok=True)


@router.post("/databases/{connection_id}/query")
def try_query(connection_id: int, req: QueryRequest, user: User = Depends(current_user)):
    """Try a read-only query from the Knowledge page. Writes are never run here, only by an agent, after approval."""
    require_connection(user, connection_id, "contribute")
    try:
        return databases.run_query(databases.load(connection_id), req.sql, write=False)
    except databases.DatabaseError as exc:
        raise HTTPException(400, str(exc))
