"""Task 3 (R2): evaluation endpoints. Only people who can edit the agent (its creator and the project managers, the
"builder" and "admin" roles) can run or read evaluations; others get 403.

POST /graphs/{id}/evals        start a run: generate a test set from the agent's documents (or reuse set_id) and
                               answer every question in the background; returns the run id      (202)
GET  /graphs/{id}/evals        the agent's recent runs with their scores
GET  /eval-runs/{run_id}       one run: live progress, every question with its answer and verdict, the scores"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import evals, versions
from ..config import settings
from ..access import not_found, require_graph
from ..auth import User, current_user
from ..db import get_conn
from ..pipeline.graph import Graph
from .graphs import check_connections, check_sources
from .pipeline import _source_map
from ..pipeline.validate import validate_graph

router = APIRouter()


class StartRequest(BaseModel):
    set_id: int | None = None   # repeat an earlier test set (same questions), e.g. after changing the agent


@router.post("/graphs/{graph_id}/evals", status_code=202)
def start(graph_id: int, req: StartRequest | None = None, user: User = Depends(current_user)):
    row, access = require_graph(user, graph_id, "edit")
    req = req or StartRequest()
    if req.set_id is not None:
        with get_conn() as conn:
            owner_graph = conn.execute("SELECT graph_id FROM eval_sets WHERE id = %s", (req.set_id,)).fetchone()
        if owner_graph is None or owner_graph[0] != graph_id:
            raise not_found("No such test set for this agent.")
    if evals.active_run(graph_id):
        raise HTTPException(409, "An evaluation of this agent is already running. Wait for it to finish.")
    graph = Graph.model_validate(versions.graph_for_run(graph_id)[0])   # what users get: the published version
    errors = validate_graph(graph) + check_sources(graph, row["project_id"]) + check_connections(graph, row["project_id"])
    if errors:
        raise HTTPException(422, {"message": "The agent is not valid.", "errors": errors})
    source_map = _source_map(graph, row["project_id"])
    if not source_map:
        raise HTTPException(400, "Connect at least one document to this agent: the test questions come from its documents.")
    agent = graph.of_type("agent")[0]
    local_only = bool(agent.config.get("local_only")) or access.local_only or settings.local_only  # server-wide too
    owner = {"org_id": access.org_id, "project_id": row["project_id"], "graph_id": graph_id, "conversation_id": None}
    run_id = evals.start(graph, source_map, owner, user.id, local_only, req.set_id)
    return {"run_id": run_id}


@router.get("/graphs/{graph_id}/evals")
def history(graph_id: int, user: User = Depends(current_user)):
    require_graph(user, graph_id, "edit")
    return {"targets": evals.TARGETS, "runs": evals.runs_of(graph_id)}


@router.get("/eval-runs/{run_id}")
def get_run(run_id: int, user: User = Depends(current_user)):
    run = evals.get_run(run_id)
    if run is None:
        raise not_found("No such evaluation.")
    require_graph(user, run["graph_id"], "edit")
    return run


@router.get("/eval-runs/{a}/compare/{b}")
def compare_runs(a: int, b: int, user: User = Depends(current_user)):
    """Run b against run a, for the same agent. Both must be finished."""
    ra, rb = evals.get_run(a), evals.get_run(b)
    if ra is None or rb is None:
        raise not_found("No such evaluation.")
    require_graph(user, ra["graph_id"], "edit")
    if ra["graph_id"] != rb["graph_id"]:
        raise HTTPException(400, "Only runs of the same agent can be compared.")
    if ra["status"] != "done" or rb["status"] != "done":
        raise HTTPException(409, "Both evaluations must be finished before they can be compared.")
    return evals.compare(ra, rb)
