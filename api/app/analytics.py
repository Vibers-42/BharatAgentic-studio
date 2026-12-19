"""Task 4 (R3): records every chat and share-link question (masked) with its outcome, and summarises them for the
builder: questions per day, outcomes, languages, the questions the documents could not answer, blocked attempts
by rule, and answer time."""

import logging

from .db import get_conn
from .evals import is_refusal
from .pii import mask

log = logging.getLogger(__name__)
OUTCOMES = ["answered", "partial", "refused", "blocked", "direct", "error"]


def outcome_of(result: dict | None) -> str:
    """answered / refused / blocked / direct / error for a pipeline result event (None: the run failed)."""
    if not result:
        return "error"
    if result.get("blocked"):
        return "blocked"
    if result.get("partial"):
        return "partial"  # answered in part: the rest is listed with the unanswered questions
    if is_refusal(result.get("answer") or ""):
        return "refused"
    if result.get("route") == "direct" and not result.get("grounded"):
        return "direct"
    return "answered"


def record(project_id: int, graph_id: int | None, channel: str, question: str, result: dict | None,
           ms: int | None, language: str | None = None) -> None:
    """Log one question. Never fails the request: analytics must not break answering."""
    text, found = mask(question)
    r = result or {}
    try:
        with get_conn() as conn:
            conn.execute(
                """INSERT INTO question_log (project_id, graph_id, channel, question, language, outcome, block_rule,
                                             masked, model, response_ms)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (project_id, graph_id, channel, text[:1000], r.get("language") or language, outcome_of(result),
                 r.get("block_rule"), sorted(set(found) | set(r.get("masked") or [])), r.get("model"), ms))
    except Exception:
        log.exception("Could not record a question for analytics")


def summary(project_id: int, days: int) -> dict:
    since = "now() - make_interval(days => %s)"
    with get_conn() as conn:
        def rows(sql, *extra):
            return conn.execute(sql.replace("{since}", since), (project_id, days, *extra)).fetchall()

        outcomes = dict(rows("SELECT outcome, count(*) FROM question_log WHERE project_id = %s "
                             "AND created_at >= {since} GROUP BY outcome"))
        per_day = rows("""SELECT (created_at AT TIME ZONE 'Asia/Kolkata')::date AS d, count(*),
                                 count(*) FILTER (WHERE outcome = 'refused'), count(*) FILTER (WHERE outcome = 'blocked')
                          FROM question_log WHERE project_id = %s AND created_at >= {since} GROUP BY d ORDER BY d""")
        languages = dict(rows("SELECT coalesce(language, 'unknown'), count(*) FROM question_log WHERE project_id = %s "
                              "AND created_at >= {since} GROUP BY 1"))
        channels = dict(rows("SELECT channel, count(*) FROM question_log WHERE project_id = %s "
                             "AND created_at >= {since} GROUP BY 1"))
        unanswered = rows("""SELECT min(q.question), count(*), max(q.created_at), string_agg(DISTINCT g.name, ', ')
                             FROM question_log q LEFT JOIN graphs g ON g.id = q.graph_id
                             WHERE q.project_id = %s AND q.created_at >= {since} AND q.outcome IN ('refused', 'partial')
                             GROUP BY lower(q.question) ORDER BY count(*) DESC, max(q.created_at) DESC LIMIT 25""")
        rules = dict(rows("SELECT coalesce(block_rule, 'other'), count(*) FROM question_log WHERE project_id = %s "
                          "AND created_at >= {since} AND outcome = 'blocked' GROUP BY 1"))
        blocked = rows("""SELECT question, block_rule, channel, created_at FROM question_log
                          WHERE project_id = %s AND created_at >= {since} AND outcome = 'blocked'
                          ORDER BY created_at DESC LIMIT 10""")
        timing = rows("""SELECT avg(response_ms)::int, percentile_cont(0.5) WITHIN GROUP (ORDER BY response_ms)::int
                         FROM question_log WHERE project_id = %s AND created_at >= {since}
                         AND outcome IN ('answered', 'partial', 'refused', 'direct') AND response_ms IS NOT NULL""")[0]
        masked = rows("SELECT count(*) FROM question_log WHERE project_id = %s AND created_at >= {since} "
                      "AND cardinality(masked) > 0")[0][0]
    total = sum(outcomes.values())
    return {
        "days": days,
        "total": total,
        "outcomes": {k: outcomes.get(k, 0) for k in OUTCOMES},
        "answered_rate": round((outcomes.get("answered", 0) + outcomes.get("partial", 0) + outcomes.get("direct", 0)) / total, 3) if total else None,
        "per_day": [{"day": d.isoformat(), "total": t, "refused": r, "blocked": b} for d, t, r, b in per_day],
        "languages": languages,
        "channels": channels,
        "unanswered": [{"question": q, "count": c, "last_asked": w.isoformat(), "agents": a}
                       for q, c, w, a in unanswered],
        "blocked_by_rule": rules,
        "recent_blocked": [{"question": q, "rule": r, "channel": ch, "at": w.isoformat()} for q, r, ch, w in blocked],
        "avg_ms": timing[0],
        "median_ms": timing[1],
        "masked_questions": masked,
    }
