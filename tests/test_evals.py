"""Task 3 (R2): the evaluation's scoring maths and reply parsing, without a database or a model."""

from types import SimpleNamespace as H

from app.evals import faithfulness_of, is_hit, is_refusal, parse_json, score, spread


def test_parse_json_handles_fences_and_extra_text():
    assert parse_json('```json\n{"question": "Q?", "answer": "A"}\n```') == {"question": "Q?", "answer": "A"}
    assert parse_json('Sure! {"correct": true, "reason": "ok"} Hope that helps.') == {"correct": True, "reason": "ok"}
    assert parse_json("no json here") is None
    assert parse_json('{"broken": ') is None
    assert parse_json("") is None


def test_refusals_are_recognised_in_every_language():
    assert is_refusal("I don't know based on the connected sources.")
    assert is_refusal("కనెక్ట్ చేసిన మూలాల ఆధారంగా నాకు ఈ సమాచారం తెలియదు.")
    assert is_refusal("Connect chesina sources lo ee samaachaaram naaku teliyadu.")
    assert is_refusal("")
    assert not is_refusal("The refund is 80 percent of the test amount [1].")


def test_faithfulness_is_the_share_of_supported_sentences():
    assert faithfulness_of({"claims": [{"verdict": "supported"}, {"verdict": "supported"},
                                       {"verdict": "unsupported"}, {"verdict": "uncited"}]}) == 0.5
    assert faithfulness_of({"claims": []}) is None


def test_spread_picks_evenly():
    assert spread(list(range(100)), 4) == [0, 25, 50, 75]
    assert spread([1, 2], 5) == [1, 2]


def test_score():
    results = [
        {"kind": "covered", "correct": True, "faithfulness": 1.0, "refused": False, "ms": 2000},
        {"kind": "covered", "correct": True, "faithfulness": 0.8, "refused": False, "ms": 3000},
        {"kind": "covered", "correct": False, "faithfulness": None, "refused": True, "ms": 1000},
        {"kind": "covered", "correct": None, "faithfulness": 0.9, "refused": False, "ms": 4000},   # judge unreadable
        {"kind": "uncovered", "refused": True, "ms": 1500},
        {"kind": "uncovered", "refused": False, "ms": 2500},     # answered something it should have refused
        {"kind": "telugu", "retrieved_ok": True},
        {"kind": "telugu", "retrieved_ok": True},
        {"kind": "telugu", "retrieved_ok": False},
    ]
    m = score(results)
    assert m["accuracy"] == round(2 / 3, 3) and m["accuracy_n"] == 3           # unreadable verdicts are left out
    assert m["faithfulness"] == 0.9 and m["faithfulness_n"] == 3               # refusals are left out
    assert m["refusal_rate"] == 0.5 and m["refusal_n"] == 2
    assert (m["telugu_hits"], m["telugu_total"]) == (2, 3)
    assert m["ms_p50"] == 2250
    assert m["passed"] == {"accuracy": False, "faithfulness": True}


def test_score_of_nothing():
    m = score([])
    assert m["accuracy"] is None and m["faithfulness"] is None and m["refusal_rate"] is None
    assert m["passed"] == {"accuracy": False, "faithfulness": False}


def test_a_telugu_hit_is_the_passage_or_its_overlapping_neighbour():
    case = {"chunk_id": 10, "source_id": "src1", "chunk_index": 4}
    assert is_hit([H(id=10, source_id="src1", chunk_index=4)], case)
    assert is_hit([H(id=11, source_id="src1", chunk_index=5)], case)        # overlapping neighbour
    assert not is_hit([H(id=12, source_id="src1", chunk_index=6)], case)    # two passages away
    assert not is_hit([H(id=20, source_id="src2", chunk_index=4)], case)    # another document
    assert not is_hit([], case)
