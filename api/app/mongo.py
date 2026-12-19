"""MongoDB connections, read-only. The agent sends one query as JSON:

  {"collection": "appointments", "filter": {"status": "booked"}, "projection": {"_id": 0}, "sort": {"date": -1},
   "limit": 20}
  {"collection": "appointments", "pipeline": [{"$match": {...}}, {"$group": {...}}, {"$sort": {...}}]}

Safety, in layers (like the SQL guard in databases.py):
1. Only find and aggregate run; nothing can insert, update or delete. A pipeline may use only the stages in STAGES;
   anything that runs JavaScript or writes ($where, $function, $accumulator, $out, $merge, ...) is refused anywhere
   in the query, and $lookup may only read an allowed collection (no sub-pipelines).
2. Every collection the query reads must exist and be in the connection's allowed tables; system collections never.
3. Each query has a server-side time limit and the row limit; the host must not be one of this stack's services.
Use a database user with only the read role as well: the guard is the second line, not the only one."""

import json
import re

STAGES = {"$match", "$group", "$sort", "$limit", "$skip", "$project", "$count", "$unwind", "$addFields", "$set",
          "$unset", "$sortByCount", "$lookup"}
FORBIDDEN = {"$where", "$function", "$accumulator", "$out", "$merge", "$currentOp", "$listSessions",
             "$listLocalSessions", "$planCacheStats", "$collStats", "$indexStats", "$unionWith", "$graphLookup",
             "$documents", "$changeStream"}
SAMPLE_DOCS = 50
MAX_COLUMNS = 20
NAME = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")


def _error(msg):
    from .databases import DatabaseError
    return DatabaseError(msg)


def connect(secret: dict):
    from pymongo import MongoClient
    from .databases import TIMEOUT_S, check_host
    check_host(secret["host"])
    ms = int((TIMEOUT_S + 5) * 1000)
    return MongoClient(host=secret["host"], port=int(secret.get("port") or 27017), username=secret.get("user") or None,
                       password=secret.get("password") or None, authSource=secret.get("auth_source") or "admin",
                       tls=bool(secret.get("tls")), directConnection=True, serverSelectionTimeoutMS=ms,
                       connectTimeoutMS=ms, socketTimeoutMS=ms, appname="BharatAgentStudio")


def _type(v) -> str:
    return {bool: "bool", int: "int", float: "double", str: "string", dict: "object", list: "array"}.get(type(v), type(v).__name__)


def read_schema(secret: dict) -> dict:
    """Collections of the database with their top-level fields, types and (for short lists) the values seen."""
    from pymongo.errors import PyMongoError
    from .databases import MAX_SAMPLE_VALUES, MAX_SCHEMA_TABLES
    try:
        with connect(secret) as client:
            db = client[secret["dbname"]]
            names = sorted(n for n in db.list_collection_names() if not n.startswith("system."))[:MAX_SCHEMA_TABLES]
            tables = []
            for name in names:
                fields: dict[str, dict] = {}
                for doc in db[name].find({}, limit=SAMPLE_DOCS, max_time_ms=5000):
                    for k, v in doc.items():
                        f = fields.setdefault(k, {"name": k, "type": _type(v), "seen": set()})
                        if isinstance(v, str) and len(v) <= 40:
                            f["seen"].add(v)
                columns = []
                for f in fields.values():
                    col = {"name": f["name"], "type": f["type"]}
                    if f["type"] == "string" and 0 < len(f["seen"]) <= MAX_SAMPLE_VALUES and len(f["seen"]) < SAMPLE_DOCS:
                        col["values"] = sorted(f["seen"])
                    columns.append(col)
                tables.append({"name": name, "columns": columns})
    except PyMongoError as exc:
        raise _error(f"Could not read the MongoDB database: {type(exc).__name__}: {str(exc)[:200]}")
    return {"tables": tables}


def _walk(value, allowed: set[str]) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                raise _error("Query keys must be text.")
            if k in FORBIDDEN:
                raise _error(f"{k} is not allowed (it can run code or write data).")
            _walk(v, allowed)
    elif isinstance(value, list):
        for v in value:
            _walk(v, allowed)


def check(spec: dict, allowed: set[str]) -> tuple[str, dict]:
    """Validate a query against the allowed collections. Returns ("find" | "aggregate", spec)."""
    if not isinstance(spec, dict):
        raise _error("The query must be a JSON object with a collection.")
    coll = spec.get("collection")
    if not isinstance(coll, str) or not NAME.match(coll) or coll.startswith("system."):
        raise _error("Name one collection to read.")
    lower = {a.lower(): a for a in allowed}
    if coll.lower() not in lower:
        raise _error(f"The collection '{coll}' is not one this agent may read.")
    unknown = set(spec) - {"collection", "filter", "projection", "sort", "limit", "pipeline"}
    if unknown:
        raise _error(f"Unknown query field: {sorted(unknown)[0]}.")
    _walk(spec, allowed)
    if "pipeline" in spec:
        pipeline = spec["pipeline"]
        if not isinstance(pipeline, list) or not pipeline or any(not isinstance(s, dict) or len(s) != 1 for s in pipeline):
            raise _error("A pipeline is a list of stages, each with one operator.")
        for stage in pipeline:
            op, body = next(iter(stage.items()))
            if op not in STAGES:
                raise _error(f"The pipeline stage {op} is not allowed.")
            if op == "$lookup":
                if not isinstance(body, dict) or "pipeline" in body or str(body.get("from", "")).lower() not in lower:
                    raise _error("$lookup may only join an allowed collection (without a sub-pipeline).")
        return "aggregate", spec
    for key in ("filter", "projection", "sort"):
        if key in spec and not isinstance(spec[key], dict):
            raise _error(f"{key} must be an object.")
    return "find", spec


def _plain(v):
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, default=str)
    return str(v)  # ObjectId, dates, decimals


def run(rec, text: str, known: set[str]) -> dict:
    """Run one read-only MongoDB query given as JSON text; result in the same shape as SQL results."""
    import time
    from pymongo.errors import ExecutionTimeout, PyMongoError
    from .databases import TIMEOUT_S
    try:
        spec = json.loads(text) if isinstance(text, str) else text
    except ValueError:
        raise _error("The query must be valid JSON, like {\"collection\": \"orders\", \"filter\": {}}.")
    allowed = {t for t in known if not rec.allowed_tables or t.lower() in {a.lower() for a in rec.allowed_tables}}
    kind, spec = check(spec, allowed)
    limit = rec.row_limit
    want = spec.get("limit")
    if isinstance(want, int) and 0 < want < limit:
        limit = want
    ms = int(TIMEOUT_S * 1000)
    start = time.perf_counter()
    try:
        with connect(rec.secret) as client:
            coll = client[rec.secret["dbname"]][spec["collection"]]
            if kind == "find":
                sort = list((spec.get("sort") or {}).items()) or None
                docs = list(coll.find(spec.get("filter") or {}, spec.get("projection") or None, sort=sort,
                                      limit=limit + 1, max_time_ms=ms))
            else:
                docs = list(coll.aggregate(spec["pipeline"] + [{"$limit": limit + 1}], maxTimeMS=ms))
    except ExecutionTimeout:
        raise _error("The query took too long and was stopped.")
    except PyMongoError as exc:
        raise _error(f"MongoDB refused the query: {str(exc)[:200]}")
    truncated = len(docs) > limit
    docs = docs[:limit]
    columns: list[str] = []
    for d in docs:
        for k in d:
            if k not in columns and len(columns) < MAX_COLUMNS:
                columns.append(k)
    rows = [[_plain(d.get(c)) for c in columns] for d in docs]
    return {"kind": "read", "sql": json.dumps(spec, ensure_ascii=False), "columns": columns, "rows": rows,
            "truncated": truncated, "changed": None, "ms": round((time.perf_counter() - start) * 1000)}
