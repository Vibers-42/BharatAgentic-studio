"""MongoDB connections (read-only). The guard is tested without a server; the rest runs against a real MongoDB when
TEST_MONGO_HOST is set (a throwaway server): schema reading, find and aggregation results, the allowed-collection
check (also for $lookup), refused operators, the row limit and the read-only rule."""

import json
import os

import pytest

from app import mongo
from app.databases import Connection, DatabaseError

ALLOWED = {"orders", "customers"}


@pytest.mark.parametrize("spec", [
    {"collection": "orders", "filter": {"status": "shipped"}, "sort": {"total": -1}, "limit": 5},
    {"collection": "orders", "pipeline": [{"$match": {"status": "shipped"}}, {"$group": {"_id": "$city", "n": {"$sum": 1}}}]},
    {"collection": "orders", "pipeline": [{"$lookup": {"from": "customers", "localField": "customer", "foreignField": "_id", "as": "c"}}]},
])
def test_guard_accepts_safe_reads(spec):
    assert mongo.check(spec, ALLOWED)[0] in ("find", "aggregate")


@pytest.mark.parametrize("spec, why", [
    ({"collection": "salaries"}, "not one this agent may read"),
    ({"collection": "system.users"}, "Name one collection"),
    ({"collection": "orders", "filter": {"$where": "sleep(5000)"}}, "not allowed"),
    ({"collection": "orders", "filter": {"total": {"$function": {"body": "x", "args": [], "lang": "js"}}}}, "not allowed"),
    ({"collection": "orders", "pipeline": [{"$out": "copy"}]}, "not allowed"),
    ({"collection": "orders", "pipeline": [{"$merge": {"into": "copy"}}]}, "not allowed"),
    ({"collection": "orders", "pipeline": [{"$lookup": {"from": "salaries", "as": "s", "localField": "a", "foreignField": "b"}}]}, "only join"),
    ({"collection": "orders", "pipeline": [{"$lookup": {"from": "customers", "as": "s", "pipeline": []}}]}, "only join"),
    ({"collection": "orders", "pipeline": [{"$unionWith": "salaries"}]}, "not allowed"),
    ({"collection": "orders", "pipeline": [{"$match": {}, "$limit": 1}]}, "one operator"),
    ({"collection": "orders", "update": {"$set": {"a": 1}}}, "Unknown query field"),
    ("db.orders.drop()", "JSON object"),
])
def test_guard_refuses(spec, why):
    with pytest.raises(DatabaseError, match=why):
        mongo.check(spec, ALLOWED)


HOST = os.getenv("TEST_MONGO_HOST")
server = pytest.mark.skipif(not HOST, reason="set TEST_MONGO_HOST to a throwaway MongoDB server")


@pytest.fixture(scope="module")
def shop():
    from pymongo import MongoClient
    secret = {"host": HOST, "port": 27017, "dbname": "live_shop", "user": "", "password": "", "auth_source": "admin", "tls": False}
    with MongoClient(HOST, 27017, directConnection=True) as c:
        c.drop_database("live_shop")
        db = c["live_shop"]
        db.customers.insert_many([{"_id": 1, "name": "Ravi", "city": "Kakinada"}, {"_id": 2, "name": "Sita", "city": "Rajahmundry"}])
        db.orders.insert_many([{"_id": i, "customer": 1 + i % 2, "total": 100 * i, "status": "shipped" if i % 3 else "cancelled"}
                               for i in range(1, 31)])
        db.salaries.insert_one({"name": "secret", "amount": 99})
        yield secret
        c.drop_database("live_shop")


def rec(secret, allowed=None, limit=10):
    return Connection(1, 1, "Shop", "mongodb", secret, False, allowed, limit)


@server
def test_schema_lists_collections_fields_and_values(shop):
    schema = mongo.read_schema(shop)
    tables = {t["name"]: t for t in schema["tables"]}
    assert set(tables) == {"customers", "orders", "salaries"}
    status = next(c for c in tables["orders"]["columns"] if c["name"] == "status")
    assert status["type"] == "string" and status["values"] == ["cancelled", "shipped"]


@server
def test_find_and_aggregate_return_rows(shop):
    known = {"customers", "orders", "salaries"}
    r = mongo.run(rec(shop, ["orders", "customers"]), json.dumps({"collection": "orders", "filter": {"status": "cancelled"},
                                                                  "sort": {"total": -1}, "limit": 3}), known)
    assert r["columns"][:3] == ["_id", "customer", "total"] and [row[2] for row in r["rows"]] == [3000, 2700, 2400]
    assert r["truncated"] is True
    agg = mongo.run(rec(shop, ["orders", "customers"]), json.dumps({"collection": "orders", "pipeline": [
        {"$match": {"status": "shipped"}},
        {"$lookup": {"from": "customers", "localField": "customer", "foreignField": "_id", "as": "c"}},
        {"$unwind": "$c"}, {"$group": {"_id": "$c.city", "total": {"$sum": "$total"}}}, {"$sort": {"_id": 1}}]}), known)
    shipped = [i for i in range(1, 31) if i % 3]
    assert agg["rows"] == [["Kakinada", sum(100 * i for i in shipped if i % 2 == 1)],
                           ["Rajahmundry", sum(100 * i for i in shipped if i % 2 == 0)]]


@server
def test_limits_and_allowed_collections_on_the_server(shop):
    known = {"customers", "orders", "salaries"}
    r = mongo.run(rec(shop, None, limit=5), json.dumps({"collection": "orders"}), known)
    assert len(r["rows"]) == 5 and r["truncated"]
    with pytest.raises(DatabaseError, match="not one this agent may read"):
        mongo.run(rec(shop, ["orders"]), json.dumps({"collection": "salaries"}), known)
    with pytest.raises(DatabaseError, match="only join"):
        mongo.run(rec(shop, ["orders"]), json.dumps({"collection": "orders", "pipeline": [
            {"$lookup": {"from": "salaries", "localField": "a", "foreignField": "b", "as": "s"}}]}), known)


@server
def test_run_query_refuses_writes_for_mongodb(shop, monkeypatch):
    from app import databases
    monkeypatch.setattr(databases, "cached_schema", lambda cid: {"tables": [{"name": "orders", "columns": []}]})
    with pytest.raises(DatabaseError, match="read-only"):
        databases.run_query(rec(shop), json.dumps({"collection": "orders"}), write=True)
    out = databases.run_query(rec(shop), json.dumps({"collection": "orders", "limit": 2}))
    assert len(out["rows"]) == 2 and databases.as_text(out).startswith('Query: {"collection": "orders"')
