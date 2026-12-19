"""Task 2 (R1): the version diff, without a database."""

from app.versions import diff


def g(nodes, edges=()):
    return {"nodes": [{"id": i, "type": t, "config": c} for i, t, c in nodes],
            "edges": [{"from": a, "to": b} for a, b in edges]}


BASE = g([("n1", "input", {}), ("n4", "agent", {"model": "gemini", "language": "en"})], [("n1", "n4")])


def test_equal_graphs_have_no_changes():
    d = diff(BASE, BASE)
    assert d["same"] is True
    assert d["nodes"] == {"added": [], "removed": [], "changed": []} and d["edges"] == {"added": [], "removed": []}


def test_positions_are_ignored():
    moved = g([("n1", "input", {}), ("n4", "agent", {"model": "gemini", "language": "en"})], [("n1", "n4")])
    moved["nodes"][0]["position"] = {"x": 500, "y": 20}
    assert diff(BASE, moved)["same"] is True


def test_changed_settings_show_old_and_new_values():
    new = g([("n1", "input", {}), ("n4", "agent", {"model": "groq", "language": "te"})], [("n1", "n4")])
    d = diff(BASE, new)
    assert d["same"] is False
    assert d["nodes"]["changed"] == [{"id": "n4", "type": "agent", "changes": [
        {"key": "language", "old": "en", "new": "te"}, {"key": "model", "old": "gemini", "new": "groq"}]}]


def test_added_and_removed_blocks_and_connections():
    new = g([("n4", "agent", {"model": "gemini", "language": "en"}), ("c1", "tool_calc", {})], [("c1", "n4")])
    d = diff(BASE, new)
    assert d["nodes"]["added"] == [{"id": "c1", "type": "tool_calc"}]
    assert d["nodes"]["removed"] == [{"id": "n1", "type": "input"}]
    assert d["edges"] == {"added": [{"from": "c1", "to": "n4"}], "removed": [{"from": "n1", "to": "n4"}]}
