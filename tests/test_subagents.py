"""Subagents and longer plans (router settings "subagents" and "max_steps"): the planner may hand one part of a
question to a subagent, which runs its own short plan (at most SUB_STEPS steps, no further delegation) over the same
sources and tools; what it finds is cited in the final answer. Off by default. Models are scripted (no quota used)."""

import pytest

from app.pipeline import planning
from test_planning import CT_SCAN, REFUND, ask, planned, script, searches, step  # noqa: F401 (fixture)


def with_router(graph, **config):
    for n in graph["nodes"]:
        if n["id"] == "n3":
            n["config"].update(config)
    return graph


def steps_of(events):
    return [e for e in events if e.get("type") == "agent_step"]


def test_a_subagent_works_on_its_part_and_its_findings_are_cited(monkeypatch, searches, full_graph):
    seen = script(monkeypatch,
                  step("delegate", task="What does a CT scan cost?"),      # main step 1
                  step("search", query="CT scan price"),                     # subagent 1, step 1
                  step("answer"),                                            # subagent 1 done
                  step("search", query="lab test refund"),                   # main step 2
                  step("answer"),                                            # main step 3
                  "A cancelled lab test gets 80 percent back [1]. A CT scan costs Rs 3,500 [2].")
    events = ask(with_router(planned(full_graph, keep_tools=False), subagents=True), "Lab test refund and CT scan cost?")
    s = steps_of(events)
    assert [(x["action"], str(x["step"])) for x in s[:5]] == [
        ("delegate", "1"), ("search", "1.1"), ("answer", "1.2"), ("search", "2"), ("answer", "3")]
    assert s[0]["task"] == "What does a CT scan cost?" and s[0]["subagent"] == 1 and s[1]["sub"] == 1
    assert "Task: What does a CT scan cost?" in seen[1]
    assert 'Subagent 1 on "What does a CT scan cost?"' in seen[3]  # the report reached the main plan
    result = next(e for e in events if e.get("type") == "result")
    assert "Rs 3,500 [2]" in result["answer"] and {c["file"] for c in result["citations"]} == {"refund-policy.pdf"}
    plan = next(e for e in events if e.get("stage") == "agent" and e.get("status") == "done")["detail"]["plan"]
    assert plan["subagents"] == 1
    assert [x["step"] for x in s if x.get("automatic")] == [4]  # numbered after the main steps, not the subagent's


def test_subagents_are_off_unless_switched_on(monkeypatch, searches, full_graph):
    script(monkeypatch, step("delegate", task="CT scan cost"), step("delegate", task="CT scan cost"), "x")
    events = ask(planned(full_graph, keep_tools=False), "Lab test refund and CT scan cost?")
    assert not [x for x in steps_of(events) if x["action"] == "delegate"]
    assert any("Subagents are not switched on" in w for w in
               next(e for e in events if e.get("type") == "result").get("warnings", []))


def test_subagents_cannot_delegate_and_are_limited(monkeypatch, searches, full_graph):
    seen = script(monkeypatch,
                  step("delegate", task="part one"), step("answer"),
                  step("delegate", task="part two"), step("answer"),
                  step("delegate", task="part three"),
                  step("answer"), "Nothing found.")
    events = ask(with_router(planned(full_graph, keep_tools=False), subagents=True), "Three parts?")
    delegated = [x for x in steps_of(events) if x["action"] == "delegate"]
    assert [d.get("subagent") for d in delegated] == [1, 2, None]
    assert "No subagents left" in delegated[2]["found"]
    assert "delegate" not in planning.system(subagent=True)
    assert '"action": "delegate"' not in seen[1]  # the subagent's prompt


def test_longer_plans_follow_the_router_setting(monkeypatch, searches, full_graph):
    script(monkeypatch, *[step("search", query=f"refund q{i}") for i in range(8)], "Done [1].")
    events = ask(with_router(planned(full_graph, keep_tools=False), max_steps=6), "Refunds?")
    planned_steps = [x for x in steps_of(events) if not x.get("automatic")]
    assert len(planned_steps) == 6
    router = next(e for e in events if e.get("stage") == "router" and e.get("status") == "done")
    assert "at most 6 steps" in router["detail"]["why"]


@pytest.mark.parametrize("value", [5, "8", 100])
def test_unknown_step_counts_fall_back_to_four(monkeypatch, searches, full_graph, value):
    script(monkeypatch, *[step("search", query=f"refund q{i}") for i in range(8)], "Done [1].")
    events = ask(with_router(planned(full_graph, keep_tools=False), max_steps=value), "Refunds?")
    assert len([x for x in steps_of(events) if not x.get("automatic")]) == planning.MAX_STEPS


def test_a_delegate_step_needs_subagents_switched_on_and_a_task():
    """The planner only accepts "delegate" when subagents are on, and only with a task to hand over."""
    off, problem = planning.parse('{"action": "delegate", "task": "CT scan price"}', [], delegate=False)
    assert off is None and problem == "Subagents are not switched on for this agent."
    empty, problem = planning.parse('{"action": "delegate", "task": "  "}', [], delegate=True)
    assert empty is None and problem == "The model delegated without a task."
    ok, problem = planning.parse('{"action": "delegate", "task": "CT scan price"}', [], delegate=True)
    assert problem is None and ok.action == "delegate" and ok.task == "CT scan price"
