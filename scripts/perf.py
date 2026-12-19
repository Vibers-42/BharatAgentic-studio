"""NFR performance check: is a cited answer back in under 5 seconds?

Against the running app (docker compose up -d), with a fresh test account:
  1. uploads the sample refund policy and hostel rules (times each upload: read, chunk, embed),
  2. saves an agent over them on the chosen model (Groq by default: real, free-tier calls),
  3. asks N questions in English, Telugu, Hindi and Telugu/Hindi in English letters, one at a time, and times
     each from request to full answer (what a user waits for),
  4. times the plain api (list projects, sources, agents) 30 times without any model.

Writes docs/results/performance.md and docs/results/performance.json. Passes when the 95th-percentile answer
time is under 5 s. Uses about N model requests (12 by default) of the free daily quota.

  python scripts/perf.py                      # Groq, 12 questions
  python scripts/perf.py --model gemini --questions 6
"""

import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _session import add_file, sign_up  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT_MD = ROOT / "docs" / "results" / "performance.md"
OUT_JSON = ROOT / "docs" / "results" / "performance.json"
TARGET_MS = 5000

QUESTIONS = [
    ("en", "How much is refunded if a lab test is cancelled before the sample is collected?"),
    ("en", "What time do the hostel gates close at night?"),
    ("te", "ల్యాబ్ టెస్ట్ రద్దు చేస్తే ఎంత రీఫండ్ వస్తుంది?"),
    ("hi", "हॉस्टल का गेट रात को कितने बजे बंद होता है?"),
    ("te-latn", "lab test cancel chesthe refund enta vastundi?"),
    ("hi-latn", "hostel mein guest ko kitne baje tak rukne ki anumati hai?"),
    ("en", "Is a consultation fee refundable after the doctor has seen the patient?"),
    ("en", "Can students cook in their hostel rooms?"),
    ("te", "హాస్టల్‌లో అతిథులు ఎంతసేపు ఉండవచ్చు?"),
    ("hi", "सैंपल लेने के बाद टेस्ट रद्द करने पर रिफ़ंड मिलता है?"),
    ("en", "Is there an ATM in the clinic?"),
    ("en", "How long does a refund take to reach my account?"),
]


def pct(values, p):
    s = sorted(values)
    if not s:
        return None
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo))


def summary(values):
    return {"n": len(values), "median_ms": round(statistics.median(values)) if values else None,
            "p95_ms": pct(values, 95), "max_ms": max(values) if values else None,
            "mean_ms": round(statistics.mean(values)) if values else None}


def agent_graph(sources, model):
    main = ["input", "guardrails", "router", "agent", "output"]
    nodes = [{"id": f"n{i + 1}", "type": t, "config": {}} for i, t in enumerate(main)]
    nodes[1]["config"] = {"block": ["empty", "abuse"]}
    nodes[3]["config"] = {"model": model, "language": "en"}
    edges = [{"from": f"n{i}", "to": f"n{i + 1}"} for i in range(1, 5)]
    for i, sid in enumerate(sources):
        nodes.append({"id": f"s{i + 1}", "type": "source_doc", "config": {"source_ref": sid}})
        edges.append({"from": f"s{i + 1}", "to": "n4"})
    return {"nodes": nodes, "edges": edges}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://localhost:3000/api")
    ap.add_argument("--model", default="groq", choices=["groq", "gemini", "local", "local_small"])
    ap.add_argument("--questions", type=int, default=12)
    ap.add_argument("--pause", type=float, default=2.5, help="seconds between questions (free-tier rate limits)")
    args = ap.parse_args()

    acct = sign_up(args.api, "perf")
    c = acct.client
    print(f"Test account in project {acct.project_id}; model {args.model}")

    uploads = []
    sources = []
    for name in ("refund-policy.pdf", "hostel-rules.pdf"):
        t0 = time.perf_counter()
        sources.append(add_file(acct, ROOT / "samples" / name))
        uploads.append({"file": name, "ms": round((time.perf_counter() - t0) * 1000)})
        print(f"  upload {name}: {uploads[-1]['ms']} ms")

    r = c.post("/graphs", json={"project_id": acct.project_id, "name": "Performance check",
                                "graph": agent_graph(sources, args.model)})
    r.raise_for_status()
    graph_id = r.json()["id"]

    answers = []
    for i, (lang, q) in enumerate(QUESTIONS[: args.questions]):
        if i:
            time.sleep(args.pause)
        t0 = time.perf_counter()
        r = c.post("/pipeline/run", params={"stream": "false"}, json={"question": q, "graph_id": graph_id})
        ms = round((time.perf_counter() - t0) * 1000)
        if r.status_code != 200:
            answers.append({"lang": lang, "question": q, "ms": ms, "ok": False, "error": r.text[:200]})
            print(f"  [{lang}] {ms} ms  ERROR {r.status_code}")
            continue
        res = next((e for e in r.json()["events"] if e["type"] == "result"), {})
        answers.append({"lang": lang, "question": q, "ms": ms, "ok": True, "model": res.get("model"),
                        "fallback": bool(res.get("fallback")), "cited": bool(res.get("citations")),
                        "server_ms": res.get("response_ms")})
        print(f"  [{lang}] {ms} ms  {res.get('model')}  {'cited' if res.get('citations') else 'no citation'}")

    api_ms = []
    for _ in range(10):
        for path in (f"/projects?org_id={acct.org_id}", f"/projects/{acct.project_id}/sources",
                     f"/graphs?project_id={acct.project_id}"):
            t0 = time.perf_counter()
            c.get(path).raise_for_status()
            api_ms.append(round((time.perf_counter() - t0) * 1000))

    ok = [a["ms"] for a in answers if a["ok"]]
    s_ans, s_api = summary(ok), summary(api_ms)
    passed = bool(ok) and len(ok) == len(answers) and s_ans["p95_ms"] < TARGET_MS
    report = {"when": datetime.now().isoformat(timespec="seconds"), "model": args.model, "target_ms": TARGET_MS,
              "passed": passed, "answers": s_ans, "api": s_api, "uploads": uploads, "questions": answers}
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    rows = "\n".join(f"| {a['lang']} | {a['question']} | {a['ms']:,} | {a.get('model') or '—'} | "
                     f"{'yes' if a.get('cited') else 'no'} |" for a in answers)
    OUT_MD.write_text(f"""# Performance (NFR: answer under 5 seconds)

Run {report['when']} with `python scripts/perf.py --model {args.model}` against the app running in Docker on one
laptop, free-tier models, one question at a time. Times are measured by the client: from sending the question
to having the full, checked answer with citations.

| | Median | 95th percentile | Max | Result |
|---|---|---|---|---|
| Answer time ({s_ans['n']} questions) | {s_ans['median_ms']:,} ms | {s_ans['p95_ms']:,} ms | {s_ans['max_ms']:,} ms | {'**pass** (under 5 s)' if passed else '**fail**'} |
| Plain api, no model ({s_api['n']} requests) | {s_api['median_ms']:,} ms | {s_api['p95_ms']:,} ms | {s_api['max_ms']:,} ms | |

Uploads (read, chunk, embed with bge-m3 on the CPU): {', '.join(f"{u['file']} {u['ms']:,} ms" for u in uploads)}.

| Language | Question | Time (ms) | Model | Cited |
|---|---|---|---|---|
{rows}

`te-latn` and `hi-latn` are Telugu and Hindi typed in English letters. Questions the documents do not answer
are refused ("I don't know based on the connected sources"), so they have no citation by design. When the
free Groq tier asks the app to slow down, a chat answer does not wait more than 2 seconds: the next model
(Gemini) answers instead, so the user still gets an answer in about a second.
""", encoding="utf-8")
    print(f"\nAnswers: median {s_ans['median_ms']} ms, p95 {s_ans['p95_ms']} ms, max {s_ans['max_ms']} ms -> "
          f"{'PASS' if passed else 'FAIL'} (target {TARGET_MS} ms)")
    print(f"Api: median {s_api['median_ms']} ms, p95 {s_api['p95_ms']} ms")
    print(f"Wrote {OUT_MD.relative_to(ROOT)} and {OUT_JSON.relative_to(ROOT)}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
