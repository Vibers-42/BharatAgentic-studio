"""Share links (Phase 2, R1 and R3).

Signed-in endpoints (the builder):
  POST   /graphs/{id}/share   create the agent's public link (or return the active one)   edit rights on the agent
  GET    /graphs/{id}/share   the active link, or null                                     anyone who can view it
  DELETE /share/{link_id}     revoke the link                                              edit rights on the agent

Public endpoints (no sign-in, no cookies needed):
  GET  /public/share/{slug}       the agent's name and description only
  POST /public/share/{slug}/ask   ask a question; 429 with Retry-After past the link's limit per minute

A visitor never sees the agent's settings or sources, and cannot approve tool calls, so tools that change data
are refused. Unknown, revoked or archived links all answer the same 404, so links cannot be probed."""

import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import analytics, budgets, knowledge, share
from ..access import not_found, require_graph
from ..auth import User, current_user
from ..config import settings
from ..models.generate import is_local
from ..pipeline.engine import run_pipeline
from ..pipeline.validate import validate_graph
from .graphs import check_connections, check_sources
from .pipeline import _source_map

router = APIRouter()

GONE = "This link does not work. Ask the person who shared it for a new one."


class ShareRequest(BaseModel):
    rate_per_min: int = Field(30, ge=1, le=300)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    language: Literal["en", "te", "hi"] | None = None


def _link_json(link: share.Link) -> dict:
    return {"id": link.id, "graph_id": link.graph_id, "slug": link.slug, "path": f"/#/share/{link.slug}",
            "rate_per_min": link.rate_per_min}


@router.post("/graphs/{graph_id}/share", status_code=201)
def create_link(graph_id: int, req: ShareRequest | None = None, user: User = Depends(current_user)):
    require_graph(user, graph_id, "edit")
    link = share.create(graph_id, user.id, (req or ShareRequest()).rate_per_min)
    if link is None:
        raise HTTPException(409, "The link could not be created. Try again.")
    return _link_json(link)


@router.get("/graphs/{graph_id}/share")
def get_link(graph_id: int, user: User = Depends(current_user)):
    require_graph(user, graph_id, "view")
    link = share.active_for_graph(graph_id)
    return _link_json(link) if link else None


@router.delete("/share/{link_id}", status_code=204)
def revoke_link(link_id: int, user: User = Depends(current_user)):
    graph_id = share.graph_id_of_link(link_id)
    if graph_id is None:
        raise not_found("No such link.")
    require_graph(user, graph_id, "edit")
    share.revoke(link_id)


def _active(slug: str) -> share.Link:
    link = share.by_slug(slug)
    if link is None:
        raise HTTPException(404, GONE)
    return link


@router.get("/public/share/{slug}")
def public_info(slug: str):
    link = _active(slug)
    return {"name": link.agent_name, "description": link.agent_description}


@router.post("/public/share/{slug}/ask")
def public_ask(slug: str, req: AskRequest):
    link = _active(slug)
    allowed, retry_after = share.limiter().allow(link.id, link.rate_per_min)
    if not allowed:
        return JSONResponse({"detail": f"Too many questions on this link. Please wait {retry_after} seconds."},
                            status_code=429, headers={"Retry-After": str(retry_after)})
    if link.created_by is None:  # the person who shared it no longer has an account
        raise HTTPException(404, GONE)

    graph = share.graph_to_run(link)
    if validate_graph(graph) + check_sources(graph, link.project_id) + check_connections(graph, link.project_id):
        raise HTTPException(503, "This assistant is being updated. Please try again later.")
    source_map = _source_map(graph, link.project_id)

    agent = graph.of_type("agent")[0]
    model = agent.config.get("model", "groq")
    local_only = agent.config.get("local_only") is True or link.local_only or settings.local_only
    if local_only and not is_local(model):
        model = "local_small"
    refusal, _ = budgets.check(link.project_id, None)
    if refusal:
        if not is_local(model):
            raise HTTPException(503, "This assistant has reached its usage limit for now. Please try again later.")
        local_only = True

    owner = {"org_id": link.org_id, "project_id": link.project_id, "graph_id": link.graph_id, "conversation_id": None}
    result, error = None, None
    started = time.monotonic()
    # can_approve=False: nobody on a public page may approve a tool that changes data, so such calls are refused.
    for ev in run_pipeline(graph, req.question, req.language, model, link.created_by, knowledge.scope_of(link.project_id),
                           local_only, source_map=source_map, owner=owner, can_approve=False):
        if ev["type"] == "result":
            result = ev
        elif ev["type"] == "error":
            error = ev
    analytics.record(link.project_id, link.graph_id, "share", req.question, result,  # Task 4
                     int((time.monotonic() - started) * 1000), req.language)
    if result is None:
        message = (error or {}).get("message") or "No answer could be produced."
        raise HTTPException(503, f"The assistant could not answer right now. {message}")
    return {
        "answer": result.get("answer") or "",
        "citations": [{k: c.get(k) for k in ("n", "file", "page", "snippet", "origin")} for c in result.get("citations") or []],
        "language": result.get("language"),
        "blocked": bool(result.get("blocked")),
        "grounded": result.get("grounded"),
        "supported": result.get("supported"),
        "model": result.get("model"),
    }
