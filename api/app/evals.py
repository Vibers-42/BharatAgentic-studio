"""Task 3 (R2): measure how well an agent answers, on a test set generated from its own documents.

1. Generate. Pick up to 20 passages spread across the agent's documents; for each, a model writes one question the
   passage answers and a short reference answer. Add 5 questions the documents do not cover, and translate 15 of
   the covered questions into Telugu.
2. Run. Ask every English question through the real pipeline (the same code Chat uses).
3. Score.
   - Accuracy: a judge model says correct / incorrect from the question, the reference and the answer
     (correct ÷ covered questions; a refusal on a covered question counts as incorrect).
   - Faithfulness: share of answer sentences supported by the cited passages, from the app's own claim checker
     (rag/claims.py), averaged over answers. The same idea as RAGAS faithfulness.
   - Refusal rate: uncovered questions answered "I don't know" ÷ uncovered questions.
   - Telugu retrieval: is the passage the Telugu question came from in the top 5 search results? hits / 15.
   - Answer time: the median time of one answer (NFR: under 5 s).
The run happens in a background thread; the dashboard polls its progress."""

import json
import re
import statistics
import threading
import time

from psycopg.types.json import Jsonb

from . import knowledge
from .db import get_conn
from .models.generate import generate
from .pipeline.engine import run_pipeline
from .pipeline.graph import Graph
from .rag import embeddings, store
from .rag.prompt import DONT_KNOW, ROMAN_DONT_KNOW

TARGETS = {"accuracy": 0.80, "faithfulness": 0.85}
COVERED_N, UNCOVERED_N, TELUGU_N, TOP = 20, 5, 15, 5
PAUSE = 2.0           # seconds between model calls: the free tiers allow about 30 calls a minute
QUOTA_WAIT = 20.0     # when a free cloud model is over its per-minute limit, wait this long and try again
QUOTA_TRIES = 4
_LIVE: set[int] = set()   # runs whose thread is alive in this process (a restart ends them)
MIN_PASSAGE = 200     # characters; shorter passages make poor questions
_REFUSALS = [*DONT_KNOW.values(), *ROMAN_DONT_KNOW.values()]


# ---- small helpers (unit-tested without a database) --------------------------------------------------------------

def parse_json(text: str):
    """The first JSON object in a model reply (models sometimes wrap it in ``` fences or add a sentence)."""
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def is_refusal(answer: str) -> bool:
    a = (answer or "").strip()
    return not a or any(r in a for r in _REFUSALS) or "i don't know" in a.lower() or "i do not know" in a.lower()


def faithfulness_of(result: dict) -> float | None:
    """Supported sentences ÷ all sentences the model wrote (before unsupported ones were removed)."""
    claims = result.get("claims") or []
    if not claims:
        return None
    return sum(1 for c in claims if c.get("verdict") == "supported") / len(claims)


def spread(items: list, n: int) -> list:
    """n items evenly spread over the list (so every document and every part of it is tested)."""
    if len(items) <= n:
        return list(items)
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def is_hit(hits, case: dict) -> bool:
    """The Telugu question found its passage: the passage itself, or the neighbouring passage of the same document
    (passages overlap by design, so the same sentence is in both)."""
    return any(h.id == case["chunk_id"] or (h.source_id == case.get("source_id") and case.get("chunk_index") is not None
                                             and abs(h.chunk_index - case["chunk_index"]) <= 1) for h in hits)


def score(results: list[dict]) -> dict:
    covered = [r for r in results if r["kind"] == "covered"]
    judged = [r for r in covered if r.get("correct") is not None]
    faith = [r["faithfulness"] for r in covered if r.get("faithfulness") is not None and not r.get("refused")]
    uncovered = [r for r in results if r["kind"] == "uncovered"]
    telugu = [r for r in results if r["kind"] == "telugu"]
    times = [r["ms"] for r in results if r.get("ms") is not None]
    out = {
        "accuracy": round(sum(1 for r in judged if r["correct"]) / len(judged), 3) if judged else None,
        "accuracy_n": len(judged),
        "faithfulness": round(statistics.mean(faith), 3) if faith else None,
        "faithfulness_n": len(faith),
        "refusal_rate": round(sum(1 for r in uncovered if r["refused"]) / len(uncovered), 3) if uncovered else None,
        "refusal_n": len(uncovered),
        "telugu_hits": sum(1 for r in telugu if r.get("retrieved_ok")),
        "telugu_total": len(telugu),
        "ms_p50": int(statistics.median(times)) if times else None,
        "targets": TARGETS,
    }
    out["passed"] = {
        "accuracy": out["accuracy"] is not None and out["accuracy"] >= TARGETS["accuracy"],
        "faithfulness": out["faithfulness"] is not None and out["faithfulness"] >= TARGETS["faithfulness"],
    }
    return out


# ---- model prompts ----------------------------------------------------------------------------------------------

GEN_SYSTEM = "You write test questions for an assistant that answers from an organisation's documents. Reply with JSON only."
JUDGE_SYSTEM = "You grade the answers of a document assistant fairly and strictly. Reply with JSON only."


class QuotaError(RuntimeError):
    """The free cloud models stayed over their limits; the small local model is not good enough to grade."""


def _ask(model: str, system: str, prompt: str, local_only: bool):
    """One model call. When a cloud model is asked for but the answer came from the local fallback (the free
    per-minute limits ran out), wait and try again: the local model cannot write or grade test questions well."""
    for attempt in range(QUOTA_TRIES):
        gen = generate(model, system, prompt, local_only)
        time.sleep(PAUSE)
        if local_only or not gen.model.startswith("local"):
            return gen
        if attempt + 1 < QUOTA_TRIES:
            time.sleep(QUOTA_WAIT)
    raise QuotaError("The free Groq and Gemini limits were used up during this evaluation. Wait a few minutes "
                     "and press Re-run same questions.")


def make_case(chunk: dict, model: str, local_only: bool) -> dict | None:
    prompt = (f"Passage from \"{chunk['file_name']}\"{f' (page {chunk['page']})' if chunk['page'] else ''}:\n"
              f"\"\"\"\n{chunk['content']}\n\"\"\"\n\n"
              "Write ONE question a patient, student or customer might really ask, which this passage answers "
              "completely, and the short correct answer taken only from the passage. Do not mention \"the passage\" "
              "or \"the document\". JSON: {\"question\": \"...\", \"answer\": \"...\"}")
    d = parse_json(_ask(model, GEN_SYSTEM, prompt, local_only).text)
    if not isinstance(d, dict) or not isinstance(d.get("question"), str) or not isinstance(d.get("answer"), str):
        return None
    return {"kind": "covered", "question": d["question"].strip()[:500], "reference": d["answer"].strip()[:1000],
            "chunk_id": chunk["id"], "source_id": chunk["source_id"], "chunk_index": chunk["chunk_index"],
            "file": chunk["file_name"], "page": chunk["page"]}


def make_uncovered(titles: list[str], topics: list[str], n: int, model: str, local_only: bool,
                   answers=None) -> list[dict]:
    """n questions the documents do not answer. The model is told what the documents cover and writes a few extra;
    any question whose best passages do answer it (checked by the model, see `answers`) is dropped."""
    prompt = (f"An assistant answers only from these documents: {', '.join(titles)}.\n"
              "They cover these topics:\n- " + "\n- ".join(topics) + "\n\n"
              f"Write {n + 3} short, realistic questions a visitor might ask this organisation about something "
              "these documents do NOT cover at all (a topic missing from the list above). "
              "JSON: {\"questions\": [\"...\"]}")
    d = parse_json(_ask(model, GEN_SYSTEM, prompt, local_only).text)
    qs = [q.strip()[:500] for q in ((d or {}).get("questions") or []) if isinstance(q, str) and q.strip()]
    kept = [q for q in qs if answers is None or not answers(q)]
    return [{"kind": "uncovered", "question": q, "reference": None} for q in kept[:n]]


def passages_answer(question: str, passages: list[str], model: str, local_only: bool) -> bool:
    """True if the passages answer the question (then it is not a fair "not in the documents" question)."""
    joined = "\n---\n".join(passages)
    prompt = (f"Question: {question}\nPassages:\n{joined}\n\nDo these passages answer the question, even partly? "
              "JSON: {\"answered\": true or false}")
    d = parse_json(_ask(model, JUDGE_SYSTEM, prompt, local_only).text)
    return not isinstance(d, dict) or d.get("answered") is not False   # unreadable: treat as answered (drop it)


def translate_te(cases: list[dict], model: str, local_only: bool) -> list[dict]:
    numbered = "\n".join(f"{i + 1}. {c['question']}" for i, c in enumerate(cases))
    prompt = ("Translate each question into natural Telugu in Telugu script, the way a person in Andhra Pradesh "
              f"would ask it. Keep numbers as they are. Same order.\n{numbered}\n"
              "JSON: {\"telugu\": [\"...\"]}")
    d = parse_json(_ask(model, GEN_SYSTEM, prompt, local_only).text)
    te = d.get("telugu") if isinstance(d, dict) else None
    if not isinstance(te, list):
        return []
    return [{"kind": "telugu", "question": q.strip()[:500], "english": c["question"], "reference": None,
             "chunk_id": c["chunk_id"], "source_id": c["source_id"], "chunk_index": c["chunk_index"],
             "file": c["file"], "page": c["page"]}
            for c, q in zip(cases, te) if isinstance(q, str) and q.strip()]


def judge(question: str, reference: str, answer: str, model: str, local_only: bool) -> tuple[bool | None, str, str]:
    """(correct or None if the judge's reply was unreadable, reason, model that judged)."""
    prompt = (f"Question: {question}\nReference answer: {reference}\nAssistant's answer: {answer}\n\n"
              "Is the assistant's answer correct and consistent with the reference? Extra correct detail is fine. "
              "A refusal (\"I don't know\"), a wrong number or a wrong fact is incorrect. "
              "JSON: {\"correct\": true or false, \"reason\": \"one short sentence\"}")
    gen = _ask(model, JUDGE_SYSTEM, prompt, local_only)
    d = parse_json(gen.text)
    if not isinstance(d, dict) or not isinstance(d.get("correct"), bool):
        return None, "the judge's reply could not be read", gen.model
    return d["correct"], str(d.get("reason", ""))[:300], gen.model


# ---- the run -----------------------------------------------------------------------------------------------------

def _passages(scope: str, source_ids: list[str]) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("""SELECT id, source_id, file_name, page, content, chunk_index FROM chunks
                               WHERE scope = %s AND source_id = ANY(%s) AND length(content) >= %s
                               ORDER BY source_id, chunk_index""", (scope, source_ids, MIN_PASSAGE)).fetchall()
    return [dict(zip(["id", "source_id", "file_name", "page", "content", "chunk_index"], r)) for r in rows]


def _update(run_id: int, finished: bool = False, **fields) -> None:
    cols = ", ".join([f"{k} = %s" for k in fields] + (["finished_at = now()"] if finished else []))
    vals = [Jsonb(v) if k in ("metrics", "results") else v for k, v in fields.items()]
    with get_conn() as conn:
        conn.execute(f"UPDATE eval_runs SET {cols} WHERE id = %s", (*vals, run_id))


def generate_set(graph: Graph, source_map: dict, scope: str, model: str, local_only: bool) -> list[dict]:
    source_ids = sorted(set(source_map.values()))
    passages = spread(_passages(scope, source_ids), COVERED_N)
    if not passages:
        raise ValueError("This agent has no document text to test. Connect a ready document first.")
    covered, seen = [], set()
    for p in passages:   # neighbouring passages overlap, so the same question can come twice: keep it once
        c = make_case(p, model, local_only)
        key = re.sub(r"\W+", " ", c["question"].lower()).strip() if c else None
        if c and key not in seen:
            seen.add(key)
            covered.append(c)
    if not covered:
        raise ValueError("The model could not write test questions. Try again in a minute.")
    titles = sorted({p["file_name"] for p in passages})
    topics = [p["content"].split(". ")[0][:90] for p in passages]

    def answers(q: str) -> bool:
        hits = store.search(embeddings.embed_one(q), source_ids, 3, scope)
        return bool(hits) and passages_answer(q, [h.content for h in hits], model, local_only)

    uncovered = make_uncovered(titles, topics, UNCOVERED_N, model, local_only, answers)
    return covered + uncovered + translate_te(covered[:TELUGU_N], model, local_only)


def run(run_id: int, graph: Graph, source_map: dict, owner: dict, user_id: int, local_only: bool,
        set_id: int | None = None) -> None:
    """Generate the set (unless set_id is given), run every case and store the scores. Never raises: a failure is
    stored on the run."""
    try:
        scope = knowledge.scope_of(owner["project_id"])
        agent = graph.of_type("agent")[0]
        model = "local" if local_only else agent.config.get("model", "groq")
        helper = "local" if local_only else "groq"                  # writes the questions
        judge_model = "local_small" if local_only else ("gemini" if model == "groq" else "groq")
        if set_id is None:
            cases = generate_set(graph, source_map, scope, helper, local_only)
            with get_conn() as conn:
                set_id = conn.execute("INSERT INTO eval_sets (graph_id, project_id, created_by, cases) VALUES "
                                      "(%s, %s, %s, %s) RETURNING id", (owner["graph_id"], owner["project_id"],
                                                                        user_id, Jsonb(cases))).fetchone()[0]
        else:
            with get_conn() as conn:
                cases = conn.execute("SELECT cases FROM eval_sets WHERE id = %s", (set_id,)).fetchone()[0]
        _update(run_id, set_id=set_id, status="running", total=len(cases), model=model)

        source_ids = sorted(set(source_map.values()))
        results, judges = [], set()
        for i, case in enumerate(cases):
            r = {"case": i, **{k: case.get(k) for k in ("kind", "question", "reference", "english", "file", "page")}}
            if case["kind"] == "telugu":
                hits = store.search(embeddings.embed_one(case["question"]), source_ids, TOP, scope)
                r.update(retrieved_ok=is_hit(hits, case),
                         retrieved=[f"{h.file_name} p.{h.page}" if h.page else h.file_name for h in hits])
            else:
                for attempt in range(QUOTA_TRIES):
                    t0 = time.monotonic()
                    events = list(run_pipeline(graph, case["question"], None, None, user_id, scope, local_only,
                                               source_map=source_map, owner=owner, can_approve=False))
                    ms = int((time.monotonic() - t0) * 1000)
                    result = next((e for e in events if e["type"] == "result"), None)
                    used = str((result or {}).get("model") or "")
                    if local_only or not used.startswith("local") or attempt + 1 == QUOTA_TRIES:
                        break
                    time.sleep(QUOTA_WAIT)   # the free cloud limit ran out and a local model answered: wait, ask again
                if used.startswith("local") and not local_only:
                    raise QuotaError("The free Groq and Gemini limits were used up during this evaluation. Wait a "
                                     "few minutes and press Re-run same questions.")
                r["model"] = used.split(":")[0] or None
                error = next((e for e in events if e["type"] == "error"), None)
                answer = result["answer"] if result else ""
                r.update(answer=answer[:2000], ms=ms, refused=bool(result and result.get("blocked")) or is_refusal(answer),
                         faithfulness=faithfulness_of(result) if result else None,
                         citations=[f"{c['file']} p.{c['page']}" if c.get("page") else c["file"]
                                    for c in (result or {}).get("citations", [])],
                         error=error["message"] if error and not result else None)
                if case["kind"] == "covered":
                    if r["refused"] or not result:
                        r.update(correct=False, reason="no answer" if not result else "refused a question the documents answer")
                    else:
                        ok, why, used = judge(case["question"], case["reference"], answer, judge_model, local_only)
                        judges.add(used)
                        if used != judge_model:   # the preferred judge failed (e.g. its free quota): keep the one that worked
                            judge_model = used
                        r.update(correct=ok, reason=why)
                time.sleep(PAUSE)
            results.append(r)
            _update(run_id, done=i + 1, results=results)
        _update(run_id, finished=True, status="done", metrics=score(results), judge=", ".join(sorted(judges)) or None)
    except Exception as exc:  # stored on the run, so the dashboard can show it
        _update(run_id, finished=True, status="failed", error=str(exc)[:500])
    finally:
        _LIVE.discard(run_id)


def start(graph: Graph, source_map: dict, owner: dict, user_id: int, local_only: bool, set_id: int | None) -> int:
    with get_conn() as conn:
        run_id = conn.execute("INSERT INTO eval_runs (graph_id, set_id, created_by, status) VALUES (%s, %s, %s, %s) "
                              "RETURNING id", (owner["graph_id"], set_id, user_id,
                                               "generating" if set_id is None else "running")).fetchone()[0]
    _LIVE.add(run_id)
    threading.Thread(target=run, args=(run_id, graph, source_map, owner, user_id, local_only, set_id),
                     daemon=True, name=f"eval-{run_id}").start()
    return run_id


def _reap() -> None:
    """A run still marked running whose thread is gone (the api restarted) is shown as stopped."""
    with get_conn() as conn:
        conn.execute("UPDATE eval_runs SET status = 'failed', finished_at = now(), "
                     "error = 'Stopped because the server restarted. Press Re-run same questions.' "
                     "WHERE status IN ('generating', 'running') AND NOT (id = ANY(%s))", (list(_LIVE),))


_RUN_COLS = ["id", "graph_id", "set_id", "status", "done", "total", "model", "judge", "metrics", "error",
             "started_at", "finished_at"]


def _run_row(r) -> dict:
    d = dict(zip(_RUN_COLS, r))
    d["started_at"] = d["started_at"].isoformat()
    d["finished_at"] = d["finished_at"].isoformat() if d["finished_at"] else None
    return d


def runs_of(graph_id: int) -> list[dict]:
    _reap()
    with get_conn() as conn:
        rows = conn.execute(f"SELECT {', '.join(_RUN_COLS)} FROM eval_runs WHERE graph_id = %s "
                            "ORDER BY started_at DESC LIMIT 20", (graph_id,)).fetchall()
    return [_run_row(r) for r in rows]


def get_run(run_id: int) -> dict | None:
    _reap()
    with get_conn() as conn:
        r = conn.execute(f"SELECT {', '.join(_RUN_COLS)}, results FROM eval_runs WHERE id = %s", (run_id,)).fetchone()
    if r is None:
        return None
    return {**_run_row(r[:-1]), "results": r[-1]}


def active_run(graph_id: int) -> int | None:
    _reap()
    with get_conn() as conn:
        r = conn.execute("SELECT id FROM eval_runs WHERE graph_id = %s AND status IN ('generating', 'running') "
                         "LIMIT 1", (graph_id,)).fetchone()
    return r[0] if r else None



# ---- comparing two runs (PRD FR-44: compare across versions) -----------------------------------------------------

METRICS = [("accuracy", True), ("faithfulness", True), ("refusal_rate", True), ("telugu_hits", True), ("ms_p50", False)]


def verdict(r: dict) -> str:
    """One word per question, so two runs can be compared question by question."""
    if r.get("error"):
        return "error"
    if r["kind"] == "telugu":
        return "found" if r.get("retrieved_ok") else "missed"
    if r["kind"] == "uncovered":
        return "refused" if r.get("refused") else "answered"
    if r.get("refused"):
        return "refused"
    return {True: "correct", False: "wrong"}.get(r.get("correct"), "ungraded")


GOOD = {"covered": "correct", "uncovered": "refused", "telugu": "found"}  # the right result per question kind


def compare(a: dict, b: dict) -> dict:
    """Run b against run a (b is usually the newer one): each score with its change, and the questions whose
    result changed. Questions are matched when both runs used the same saved question set."""
    ma, mb = a.get("metrics") or {}, b.get("metrics") or {}
    metrics = []
    for name, higher_is_better in METRICS:
        va, vb = ma.get(name), mb.get(name)
        delta = round(vb - va, 3) if isinstance(va, (int, float)) and isinstance(vb, (int, float)) else None
        metrics.append({"name": name, "a": va, "b": vb, "delta": delta,
                        "better": None if not delta else (delta > 0) == higher_is_better})
    same = a.get("set_id") is not None and a.get("set_id") == b.get("set_id")
    changes = []
    if same:
        old = {(r["kind"], r["case"]): r for r in a.get("results") or []}
        for r in b.get("results") or []:
            before = old.get((r["kind"], r["case"]))
            if before is None:
                continue
            va, vb = verdict(before), verdict(r)
            if va != vb:
                good_a, good_b = va == GOOD[r["kind"]], vb == GOOD[r["kind"]]
                changes.append({"kind": r["kind"], "case": r["case"], "question": r.get("question"), "a": va, "b": vb,
                                "better": good_b if good_a != good_b else None,
                                "answer_a": before.get("answer"), "answer_b": r.get("answer")})
    keep = ("id", "set_id", "status", "model", "judge", "started_at", "total")
    return {"a": {k: a.get(k) for k in keep}, "b": {k: b.get(k) for k in keep}, "same_questions": same,
            "metrics": metrics, "changes": changes}
