"""A question with several parts where the documents answer only some: the answered parts are given with citations
and a fixed note says the rest is not covered, instead of one "I don't know" for everything. A question the
documents do not answer at all is still refused exactly as before."""

from app.analytics import outcome_of
from app.models import gemini
from app.pipeline.engine import run_pipeline
from app.pipeline.graph import Graph
from app.pipeline.stages import agent
from app.rag import citations, claims
from app.rag.prompt import DONT_KNOW, MISSING, ROMAN_MISSING, rag_system
from app.rag.store import Chunk

REFUND = Chunk(1, "s2", "refund-policy.pdf", 0, 2,
               "A physiotherapy session cancelled less than 6 hours before it starts is not refunded.", 0.7)


def graph(full_graph: dict, language: str = "en") -> dict:
    keep = {"n1", "n2", "n3", "n4", "n5", "s2"}
    full_graph["nodes"] = [n for n in full_graph["nodes"] if n["id"] in keep]
    full_graph["edges"] = [e for e in full_graph["edges"] if e["from"] in keep and e["to"] in keep]
    next(n for n in full_graph["nodes"] if n["id"] == "n4")["config"] = {"model": "gemini", "language": language}
    next(n for n in full_graph["nodes"] if n["id"] == "n2")["config"] = {}
    return full_graph


def answer(monkeypatch, full_graph, model_text: str, language: str = "en", found=True) -> dict:
    monkeypatch.setattr(agent, "retrieve", lambda q, ids, scope="inline", broad=False:
                        ([REFUND], [REFUND]) if found else ([], []))

    def fake(system, prompt):
        yield {"text": model_text}
        yield {"usage": {"input_tokens": 30, "output_tokens": 10}, "finish_reason": "STOP"}
    monkeypatch.setattr(gemini, "stream", fake)
    events = list(run_pipeline(Graph.model_validate(graph(full_graph, language)),
                               "How much is an X-ray, and is a physiotherapy session refunded 2 hours before?"))
    return events[-1]


def test_answered_part_is_kept_and_the_rest_is_noted(monkeypatch, full_graph):
    result = answer(monkeypatch, full_graph, "A session cancelled less than 6 hours before is not refunded [1]. "
                    + MISSING["en"])
    assert result["supported"] is True and result["partial"] is True
    assert result["answer"].startswith("A session cancelled less than 6 hours before is not refunded [1].")
    assert result["answer"].endswith(MISSING["en"]) and result["citations"][0]["file"] == "refund-policy.pdf"


def test_dont_know_written_after_a_cited_part_becomes_the_note(monkeypatch, full_graph):
    result = answer(monkeypatch, full_graph, "No refund under 6 hours [1]. " + DONT_KNOW["en"])
    assert result["partial"] is True and result["answer"] == "No refund under 6 hours [1]. " + MISSING["en"]


def test_nothing_answered_is_still_a_plain_refusal(monkeypatch, full_graph):
    result = answer(monkeypatch, full_graph, DONT_KNOW["en"])
    assert result["answer"] == DONT_KNOW["en"] and result["partial"] is False and result["supported"] is False


def test_note_without_any_citation_is_a_refusal(monkeypatch, full_graph):
    result = answer(monkeypatch, full_graph, "X-rays are cheap. " + MISSING["en"])
    assert result["answer"] == DONT_KNOW["en"] and result["partial"] is False


def test_unsupported_cited_part_is_removed_and_becomes_a_refusal(monkeypatch, full_graph):
    monkeypatch.setattr(claims, "verify", lambda a, c: {"answer": "", "claims": [], "removed": 1})
    result = answer(monkeypatch, full_graph, "An X-ray costs Rs 999 [1]. " + MISSING["en"])
    assert result["answer"] == DONT_KNOW["en"] and result["partial"] is False


def test_note_is_in_the_answer_language(monkeypatch, full_graph):
    result = answer(monkeypatch, full_graph, "6 గంటల కంటే తక్కువ ముందు రద్దు చేస్తే రీఫండ్ లేదు [1]. " + MISSING["te"],
                    language="te")
    assert result["partial"] is True and result["answer"].endswith(MISSING["te"])


def test_split_partial_reads_every_language_and_leaves_other_answers_alone():
    assert citations.split_partial("Fee is Rs 300 [1]. " + ROMAN_MISSING["hi"]) == ("Fee is Rs 300 [1].", True)
    assert citations.split_partial("Fee is Rs 300 [1].") == ("Fee is Rs 300 [1].", False)
    assert citations.split_partial(DONT_KNOW["hi"]) == (DONT_KNOW["hi"], False)


def test_prompt_tells_the_model_both_sentences():
    system = rag_system("en")
    assert MISSING["en"] in system and DONT_KNOW["en"] in system


def test_analytics_counts_partial_answers_separately():
    assert outcome_of({"answer": "No refund [1]. " + MISSING["en"], "partial": True, "supported": True}) == "partial"
    assert outcome_of({"answer": DONT_KNOW["en"]}) == "refused"
    assert outcome_of({"answer": "Fee is Rs 300 [1].", "supported": True}) == "answered"
