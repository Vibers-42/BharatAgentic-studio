"""Model-driven agent (router mode "model"): the model plans its own steps (search with its own query, call a
tool, answer) within a turn limit, and the final answer still goes through citations and the sentence check.
Models are scripted here, so no free-tier quota is used."""

import json

import pytest

from app.models import gemini
from app.pipeline import planning
from app.pipeline.engine import run_pipeline
from app.pipeline.graph import Graph
from app.pipeline.stages import agent
from app.pipeline.validate import validate_graph
from app.rag.prompt import DONT_KNOW
from app.rag.store import Chunk

REFUND = Chunk(1, "s2", "refund-policy.pdf", 0, 2,
               "If a lab test is cancelled before the sample is collected, 80 percent is refunded.", 0.72)
CT_SCAN = Chunk(2, "s2", "refund-policy.pdf", 3, 4, "A CT scan costs Rs 3,500.", 0.70)


def planned(graph: dict, keep_tools: bool = True) -> dict:
    """The full example graph with the router set to let the model plan."""
    keep = {"n1", "n2", "n3", "n4", "n5", "s2"} | ({"t1", "t2"} if keep_tools else set())
    graph["nodes"] = [n for n in graph["nodes"] if n["id"] in keep]
    graph["edges"] = [e for e in graph["edges"] if e["from"] in keep and e["to"] in keep]
    for n in graph["nodes"]:
        if n["id"] == "n3":
            n["config"] = {"mode": "model"}
        if n["id"] == "n4":
            n["config"] = {"model": "gemini", "language": "en"}
    return graph


def script(monkeypatch, *replies: str) -> list[str]:
    """The model replies with these texts in order (plan steps, then the answer). Returns the prompts it saw."""
    seen, queue = [], list(replies)

    def fake(system, prompt):
        seen.append(prompt)
        text = queue.pop(0) if queue else '{"action": "answer"}'
        yield {"text": text}
        yield {"usage": {"input_tokens": 40, "output_tokens": 8}, "finish_reason": "STOP"}
    monkeypatch.setattr(gemini, "stream", fake)
    return seen


@pytest.fixture
def searches(monkeypatch):
    """Records each search query; "refund" finds REFUND, "ct scan" finds CT_SCAN, anything else finds nothing."""
    queries = []

    def fake(query, source_ids, scope="inline", broad=False):
        queries.append(query)
        found = [c for word, c in (("refund", REFUND), ("ct scan", CT_SCAN)) if word in query.lower()]
        return found, found
    monkeypatch.setattr(agent, "retrieve", fake)
    return queries


def step(action: str, **kw) -> str:
    return json.dumps({"thought": f"I will {action}.", "action": action, **kw})


def ask(graph: dict, question: str) -> list[dict]:
    return list(run_pipeline(Graph.model_validate(graph), question))


def test_router_hands_over_to_the_model(monkeypatch, searches, full_graph):
    script(monkeypatch, step("search", query="lab test refund"), step("answer"), "80 percent is refunded [1].")
    events = ask(planned(full_graph), "How much do I get back if I cancel a lab test?")
    router = next(e for e in events if e.get("stage") == "router" and e.get("status") == "done")
    assert router["detail"]["route"] == "plan"


def test_model_chooses_its_own_searches_then_answers_with_citations(monkeypatch, searches, full_graph):
    script(monkeypatch, step("search", query="refund for cancelled lab test"), step("search", query="CT scan price"),
           step("answer"), "A cancelled lab test gets 80 percent back [1]. A CT scan costs Rs 3,500 [2].")
    events = ask(planned(full_graph), "Lab test refund and CT scan cost?")
    assert searches == ["refund for cancelled lab test", "CT scan price", "Lab test refund and CT scan cost?"]
    steps = [e for e in events if e["type"] == "agent_step" and not e.get("automatic")]
    assert [s["action"] for s in steps] == ["search", "search", "answer"]
    assert steps[0]["passages"] == 1 and "80 percent" in steps[0]["found"]
    result = events[-1]
    assert result["supported"] is True and len(result["citations"]) == 2
    assert [s["action"] for s in result["steps"]] == ["search", "search", "answer", "search"]
    assert result["steps"][-1]["automatic"] is True


def test_model_calls_a_tool_with_numbers_it_found(monkeypatch, searches, full_graph):
    script(monkeypatch, step("search", query="lab test refund"),
           step("tool", node_id="t1", tool="calculator", args={"expression": "1200 * 80%"}),
           step("answer"), "You get Rs 960 back [2], which is 80 percent [1].")
    events = ask(planned(full_graph), "My lab test cost 1200, I cancelled it. How much comes back?")
    calls = [e for e in events if e["type"] == "tool_result"]
    assert calls and calls[0]["ok"] and "960" in calls[0]["output"]
    result = events[-1]
    assert {c["file"] for c in result["citations"]} >= {"refund-policy.pdf"}
    assert any("(tool)" in c["file"] for c in result["citations"])


def test_turn_limit_stops_a_model_that_keeps_going(monkeypatch, searches, full_graph):
    script(monkeypatch, *[step("search", query=f"refund part {i}") for i in range(10)], "80 percent [1].")
    events = ask(planned(full_graph), "Tell me everything about refunds")
    steps = [e for e in events if e["type"] == "agent_step" and not e.get("automatic")]
    assert len(steps) == planning.MAX_STEPS
    agent_done = next(e for e in events if e.get("stage") == "agent" and e.get("status") == "done")
    assert agent_done["detail"]["plan"]["stop"] == "turn_limit"


def test_a_repeat_is_pointed_out_and_the_model_continues(monkeypatch, searches, full_graph):
    seen = script(monkeypatch, step("search", query="refund"), step("search", query="Refund "),
                  step("search", query="CT scan price"), step("answer"), "80 percent [1]. Rs 3,500 [2].")
    events = ask(planned(full_graph), "refund and CT scan?")
    steps = [e for e in events if e["type"] == "agent_step" and not e.get("automatic")]
    assert steps[1].get("repeated") is True and "already did" in seen[2]
    assert searches == ["refund", "CT scan price", "refund and CT scan?"] and steps[-1]["action"] == "answer"


def test_a_second_repeat_stops_planning(monkeypatch, searches, full_graph):
    script(monkeypatch, step("search", query="refund"), step("search", query="refund"), step("search", query="refund"),
           "80 percent [1].")
    events = ask(planned(full_graph), "refund?")
    agent_done = next(e for e in events if e.get("stage") == "agent" and e.get("status") == "done")
    assert agent_done["detail"]["plan"]["stop"] == "repeated" and searches == ["refund", "refund?"]


def test_tool_that_is_not_connected_is_refused(monkeypatch, searches, full_graph):
    script(monkeypatch, step("tool", node_id="t9", tool="delete_everything", args={}), "anything")
    events = ask(planned(full_graph), "refund?")
    assert not [e for e in events if e["type"] == "tool_call"]
    assert any("not connected" in w for w in events[-1]["warnings"])


def test_answering_without_searching_still_searches_the_documents(monkeypatch, searches, full_graph):
    script(monkeypatch, step("answer"), "80 percent is refunded [1].")
    events = ask(planned(full_graph), "lab test refund?")
    assert searches == ["lab test refund?"]  # the safety net searched the question itself
    assert events[-1]["supported"] is True


def test_nothing_found_means_dont_know(monkeypatch, searches, full_graph):
    script(monkeypatch, step("search", query="ATM in the clinic"), step("answer"), "There is an ATM.")
    events = ask(planned(full_graph), "Is there an ATM?")
    assert events[-1]["answer"] == DONT_KNOW["en"] and events[-1]["supported"] is False


def test_greeting_skips_planning(monkeypatch, searches, full_graph):
    seen = script(monkeypatch, "Hello! How can I help?")
    events = ask(planned(full_graph), "hello")
    assert not [e for e in events if e["type"] == "agent_step"] and len(seen) == 1


def test_rules_mode_is_unchanged(monkeypatch, searches, full_graph):
    graph = planned(full_graph)
    next(n for n in graph["nodes"] if n["id"] == "n3")["config"] = {}
    script(monkeypatch, "80 percent is refunded [1].")
    events = ask(graph, "lab test refund?")
    assert not [e for e in events if e["type"] == "agent_step"]
    assert next(e for e in events if e.get("stage") == "router" and e.get("status") == "done")["detail"]["route"] == "search"


def test_unknown_router_mode_is_refused(full_graph):
    graph = planned(full_graph)
    next(n for n in graph["nodes"] if n["id"] == "n3")["config"] = {"mode": "magic"}
    assert any(e["code"] == "bad_router_mode" for e in validate_graph(Graph.model_validate(graph)))


def test_parse_reads_one_step_and_refuses_bad_ones():
    tools = [{"node_id": "t1", "tool": "calculator", "args": {"expression": "string"}, "description": "math"}]
    s, problem = planning.parse('Sure: {"action": "search", "query": "refund"}', tools)
    assert problem is None and s.query == "refund"
    assert planning.parse("no json here", tools)[1]
    assert planning.parse('{"action": "fly"}', tools)[1]
    assert planning.parse('{"action": "search", "query": ""}', tools)[1]
    assert planning.parse('{"action": "tool", "node_id": "t2", "tool": "calculator"}', tools)[1]


def test_empty_reply_is_asked_once_more(monkeypatch, searches, full_graph):
    script(monkeypatch, "", step("search", query="lab test refund"), step("answer"), "80 percent is refunded [1].")
    events = ask(planned(full_graph), "lab test refund?")
    assert searches == ["lab test refund", "lab test refund?"] and events[-1]["supported"] is True
    assert not events[-1]["warnings"]


def test_whole_question_is_searched_when_the_model_chases_a_missing_part(monkeypatch, searches, full_graph):
    # The model only looks for an X-ray price the documents do not have, then gives up: the whole question is
    # still searched, so the part the documents do answer (the refund) is answered and cited.
    script(monkeypatch, step("search", query="X-ray price"), "", "", "80 percent is refunded [1].")
    events = ask(planned(full_graph), "X-ray price and lab test refund?")
    assert searches == ["X-ray price", "X-ray price and lab test refund?"]
    assert events[-1]["supported"] is True and events[-1]["citations"][0]["file"] == "refund-policy.pdf"
