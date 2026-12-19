"""Task 2 (R1): agent versions. An agent has one editable draft (graphs.graph) and any number of published,
never-changing copies (graph_versions). Chat and share links run the published copy; the builder's Run runs the
draft, so a builder can try changes safely. Rollback publishes an older copy again and copies it into the draft.

graph_for_run() is the single place that decides which copy a run uses:
  a conversation's pinned version  >  the published version  >  the saved draft (agents never published)."""

from psycopg.types.json import Jsonb

from .db import get_conn

NOTE_MAX = 200


def _row(r) -> dict:
    return {"id": r[0], "graph_id": r[1], "number": r[2], "note": r[3], "created_by": r[4],
            "created_by_name": r[5] or "", "created_at": r[6].isoformat()}


_SELECT = """SELECT v.id, v.graph_id, v.number, v.note, v.created_by, u.full_name, v.created_at
             FROM graph_versions v LEFT JOIN users u ON u.id = v.created_by"""


def publish(graph_id: int, user_id: int, note: str = "") -> dict:
    """Store the saved draft as the next version and make it the published one."""
    with get_conn() as conn:
        # Lock the agent row: two people publishing at once still get numbers 3 and 4, not two 3s.
        draft = conn.execute("SELECT graph FROM graphs WHERE id = %s FOR UPDATE", (graph_id,)).fetchone()[0]
        number = conn.execute("SELECT coalesce(max(number), 0) + 1 FROM graph_versions WHERE graph_id = %s",
                              (graph_id,)).fetchone()[0]
        vid = conn.execute("INSERT INTO graph_versions (graph_id, number, graph, note, created_by) "
                           "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                           (graph_id, number, Jsonb(draft), note.strip()[:NOTE_MAX], user_id)).fetchone()[0]
        conn.execute("UPDATE graphs SET published_version_id = %s WHERE id = %s", (vid, graph_id))
    return get(vid)


def history(graph_id: int) -> dict:
    with get_conn() as conn:
        published = conn.execute("SELECT published_version_id FROM graphs WHERE id = %s", (graph_id,)).fetchone()[0]
        rows = conn.execute(_SELECT + " WHERE v.graph_id = %s ORDER BY v.number DESC", (graph_id,)).fetchall()
    return {"published_version_id": published,
            "versions": [{**_row(r), "published": r[0] == published} for r in rows]}


def get(version_id: int, with_graph: bool = False) -> dict | None:
    with get_conn() as conn:
        r = conn.execute(_SELECT.replace("v.created_at", "v.created_at, v.graph") + " WHERE v.id = %s",
                         (version_id,)).fetchone()
    if r is None:
        return None
    out = _row(r)
    if with_graph:
        out["graph"] = r[7]
    return out


def rollback(version_id: int) -> dict:
    """Publish this older version again and copy it into the editable draft. Returns the version and its graph
    (the caller re-links the draft's sources)."""
    v = get(version_id, with_graph=True)
    with get_conn() as conn:
        conn.execute("UPDATE graphs SET graph = %s, published_version_id = %s, updated_at = now() WHERE id = %s",
                     (Jsonb(v["graph"]), version_id, v["graph_id"]))
    return v


def graph_for_run(graph_id: int, version_id: int | None = None) -> tuple[dict, int | None]:
    """The graph a run uses and the version it came from (None: the unpublished draft)."""
    with get_conn() as conn:
        if version_id is not None:
            r = conn.execute("SELECT graph FROM graph_versions WHERE id = %s AND graph_id = %s",
                             (version_id, graph_id)).fetchone()
            if r is not None:
                return r[0], version_id
        r = conn.execute("""SELECT g.graph, v.graph, v.id FROM graphs g
                            LEFT JOIN graph_versions v ON v.id = g.published_version_id WHERE g.id = %s""",
                         (graph_id,)).fetchone()
    if r[1] is not None:
        return r[1], r[2]
    return r[0], None


def conversation_version(conversation_id: int) -> int | None:
    with get_conn() as conn:
        r = conn.execute("SELECT version_id FROM conversations WHERE id = %s", (conversation_id,)).fetchone()
    return r[0] if r else None


def pin(conversation_id: int, version_id: int) -> None:
    """A conversation keeps the version it started on (only set once)."""
    with get_conn() as conn:
        conn.execute("UPDATE conversations SET version_id = %s WHERE id = %s AND version_id IS NULL",
                     (version_id, conversation_id))


def _edges(g: dict) -> set[tuple[str, str]]:
    return {(e.get("from"), e.get("to")) for e in g.get("edges", [])}


def diff(old: dict, new: dict) -> dict:
    """What changed from one version to another: blocks added, removed and changed (setting by setting, old → new),
    and connections added and removed. Positions on the canvas are ignored."""
    a = {n["id"]: n for n in old.get("nodes", [])}
    b = {n["id"]: n for n in new.get("nodes", [])}
    changed = []
    for nid in sorted(a.keys() & b.keys()):
        changes = []
        if a[nid].get("type") != b[nid].get("type"):
            changes.append({"key": "type", "old": a[nid].get("type"), "new": b[nid].get("type")})
        ca, cb = a[nid].get("config") or {}, b[nid].get("config") or {}
        for key in sorted(ca.keys() | cb.keys()):
            if ca.get(key) != cb.get(key):
                changes.append({"key": key, "old": ca.get(key), "new": cb.get(key)})
        if changes:
            changed.append({"id": nid, "type": b[nid].get("type"), "changes": changes})
    ea, eb = _edges(old), _edges(new)
    out = {
        "nodes": {"added": [{"id": i, "type": b[i].get("type")} for i in sorted(b.keys() - a.keys())],
                  "removed": [{"id": i, "type": a[i].get("type")} for i in sorted(a.keys() - b.keys())],
                  "changed": changed},
        "edges": {"added": [{"from": f, "to": t} for f, t in sorted(eb - ea)],
                  "removed": [{"from": f, "to": t} for f, t in sorted(ea - eb)]},
    }
    out["same"] = not any(out["nodes"].values()) and not any(out["edges"].values())
    return out
