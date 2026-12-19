"""Task 2 (R1): version history and rollback for agents.

POST /graphs/{id}/versions        publish the saved agent (validated first), with an optional note   (edit rights)
GET  /graphs/{id}/versions        the agent's versions, newest first, and which one is published     (view rights)
GET  /versions/{vid}              one version with its graph                                         (view rights)
POST /versions/{vid}/rollback     publish that version again and restore it into the draft           (edit rights)
GET  /versions/{a}/diff/{b}       what changed from version a to version b (same agent)              (view rights)

Edit rights are the agent's: its creator and the project managers. Everyone else gets 403."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import versions
from ..access import not_found, require_graph
from ..auth import User, current_user
from ..db import get_conn
from ..pipeline.graph import Graph
from .graphs import _check, _sync_links

router = APIRouter()


class PublishRequest(BaseModel):
    note: str = Field(default="", max_length=versions.NOTE_MAX)


def _version(version_id: int, user: User, level: str = "view") -> dict:
    v = versions.get(version_id, with_graph=True)
    if v is None:
        raise not_found("No such version.")
    require_graph(user, v["graph_id"], level)   # 404 if the user cannot see the agent, 403 if they cannot edit it
    return v


@router.post("/graphs/{graph_id}/versions", status_code=201)
def publish(graph_id: int, req: PublishRequest | None = None, user: User = Depends(current_user)):
    row, _ = require_graph(user, graph_id, "edit")
    _check(Graph.model_validate(row["graph"]), row["project_id"])   # an invalid agent is never published
    return versions.publish(graph_id, user.id, (req or PublishRequest()).note)


@router.get("/graphs/{graph_id}/versions")
def history(graph_id: int, user: User = Depends(current_user)):
    require_graph(user, graph_id)
    return versions.history(graph_id)


@router.get("/versions/{version_id}")
def get_version(version_id: int, user: User = Depends(current_user)):
    return _version(version_id, user)


@router.post("/versions/{version_id}/rollback")
def rollback(version_id: int, user: User = Depends(current_user)):
    v = _version(version_id, user, "edit")
    row, _ = require_graph(user, v["graph_id"], "edit")
    graph = Graph.model_validate(v["graph"])
    _check(graph, row["project_id"])   # e.g. a source that version used has been deleted since
    versions.rollback(version_id)
    with get_conn() as conn:
        _sync_links(conn, v["graph_id"], graph)
    return {k: v[k] for k in ("id", "graph_id", "number", "note")} | {"published": True}


@router.get("/versions/{a}/diff/{b}")
def diff(a: int, b: int, user: User = Depends(current_user)):
    va, vb = _version(a, user), _version(b, user)
    if va["graph_id"] != vb["graph_id"]:
        raise HTTPException(400, "Both versions must belong to the same agent.")
    return {"from": va["number"], "to": vb["number"], **versions.diff(va["graph"], vb["graph"])}
