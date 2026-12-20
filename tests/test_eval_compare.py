"""Comparing two evaluation runs: score changes with the right direction, and the questions whose result changed
(a refusal is right for a question the documents do not cover, wrong for one they do)."""

from app.evals import compare, verdict


def res(kind, case, **kw):
    return {"kind": kind, "case": case, "question": f"q{case}", "answer": "a", **kw}


A = {"id": 1, "set_id": 7, "status": "done",
     "metrics": {"accuracy": 1.0, "faithfulness": 1.0, "refusal_rate": 1.0, "telugu_hits": 15, "ms_p50": 1500},
     "results": [res("covered", 0, correct=True, refused=False), res("covered", 1, correct=True, refused=False),
                 res("covered", 2, correct=False, refused=False), res("uncovered", 3, refused=True),
                 res("telugu", 4, retrieved_ok=False), res("covered", 5, correct=True, refused=False)]}
B = {"id": 2, "set_id": 7, "status": "done",
     "metrics": {"accuracy": 0.944, "faithfulness": 1.0, "refusal_rate": 0.75, "telugu_hits": 15, "ms_p50": 900},
     "results": [res("covered", 0, correct=True, refused=False), res("covered", 1, correct=False, refused=False),
                 res("covered", 2, correct=True, refused=False), res("uncovered", 3, refused=False),
                 res("telugu", 4, retrieved_ok=True), res("covered", 5, refused=True)]}


def test_scores_with_direction():
    m = {x["name"]: x for x in compare(A, B)["metrics"]}
    assert m["accuracy"]["delta"] == -0.056 and m["accuracy"]["better"] is False
    assert m["faithfulness"]["delta"] == 0 and m["faithfulness"]["better"] is None
    assert m["ms_p50"]["delta"] == -600 and m["ms_p50"]["better"] is True  # faster is better


def test_changed_questions_and_which_way():
    out = compare(A, B)
    assert out["same_questions"] is True
    got = {c["case"]: (c["a"], c["b"], c["better"]) for c in out["changes"]}
    assert got == {1: ("correct", "wrong", False), 2: ("wrong", "correct", True),
                   3: ("refused", "answered", False),  # should have said "I don't know"
                   4: ("missed", "found", True), 5: ("correct", "refused", False)}  # refused a covered question


def test_different_question_sets_compare_scores_only():
    out = compare(A, {**B, "set_id": 8})
    assert out["same_questions"] is False and out["changes"] == [] and out["metrics"][0]["delta"] == -0.056


def test_verdict_words():
    assert verdict(res("covered", 0, error="timeout")) == "error"
    assert verdict(res("covered", 0, correct=None, refused=False)) == "ungraded"


def test_missing_metric_has_no_delta():
    out = compare(A, {**B, "metrics": {**B["metrics"], "faithfulness": None}})
    m = {x["name"]: x for x in out["metrics"]}
    assert m["faithfulness"]["delta"] is None and m["faithfulness"]["better"] is None
