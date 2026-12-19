"""Memory for long chats (PRD FR-35). A follow-up sees the last few messages word for word
(CHAT_HISTORY_MESSAGES); everything older is kept as a short running summary on the conversation, so a long chat
stays small for the model without forgetting what was said earlier.

- The summary is refreshed in the background after an answer is saved, never while someone waits for an answer,
  and only once at least SUMMARY_EVERY more messages have left the recent window (few model calls).
- It is written by a free model (a local one for local-only projects) and is only conversation context: answers
  still come, with citations, from the connected sources. If no model answers, the earlier questions are listed
  instead. Messages are stored with personal data already hidden, and the summary is masked again."""

import logging
from concurrent.futures import ThreadPoolExecutor

from .config import settings
from .db import get_conn
from .pii import mask_text

log = logging.getLogger(__name__)
SUMMARY_EVERY = 4
MAX_SUMMARY_CHARS = 1200
SYSTEM = ("You keep a short memory of a chat between a user and an assistant. Write at most 120 words of plain "
          "sentences: what the user asked about and the names, numbers, dates and decisions later questions may "
          "refer to. Use only what is in the text. No greetings, no advice, nothing new.")
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="chat-memory")


def summary_of(conversation_id: int) -> str:
    with get_conn() as conn:
        row = conn.execute("SELECT summary FROM conversations WHERE id = %s", (conversation_id,)).fetchone()
    return (row[0] or "") if row else ""


def _waiting(conn, conversation_id: int, upto: int) -> list[tuple[int, str, str]]:
    """Successful messages outside the recent window that the summary does not cover yet, oldest first."""
    rows = conn.execute("SELECT id, role, content FROM messages WHERE conversation_id = %s AND status = 'ok' "
                        "ORDER BY id DESC OFFSET %s", (conversation_id, settings.history_messages)).fetchall()
    return [r for r in reversed(rows) if r[0] > upto]


def _listed(previous: str, rows) -> str:
    """No model answered: keep the earlier questions themselves."""
    asked = [content.strip()[:150] for _, role, content in rows if role == "user"]
    return " ".join(x for x in [previous, "Earlier the user asked: " + "; ".join(asked) + "." if asked else ""] if x)


def refresh(conversation_id: int, local_only: bool = False) -> bool:
    """Fold the messages that left the recent window into the summary. True when it changed."""
    from .models.generate import generate
    with get_conn() as conn:
        row = conn.execute("SELECT summary, summary_upto FROM conversations WHERE id = %s", (conversation_id,)).fetchone()
        if row is None:
            return False
        previous, upto = row[0] or "", row[1] or 0
        rows = _waiting(conn, conversation_id, upto)
    if len(rows) < SUMMARY_EVERY:
        return False
    lines = [f"{'User' if role == 'user' else 'Assistant'}: {content[:600]}" for _, role, content in rows]
    prompt = (f"Memory so far: {previous}\n\n" if previous else "") + "Messages to add:\n" + "\n".join(lines) \
        + "\n\nWrite the updated memory."
    try:
        text = generate("local" if local_only else "groq", SYSTEM, prompt, local_only=local_only).text.strip()
    except Exception as exc:  # every model failed: fall back to listing the questions
        log.info("chat summary for conversation %s fell back to the question list: %s", conversation_id, type(exc).__name__)
        text = ""
    text = mask_text(text or _listed(previous, rows))[:MAX_SUMMARY_CHARS]
    with get_conn() as conn:  # only if nobody updated it meanwhile
        done = conn.execute("UPDATE conversations SET summary = %s, summary_upto = %s WHERE id = %s AND summary_upto = %s",
                            (text, rows[-1][0], conversation_id, upto)).rowcount
    return done == 1


def refresh_later(conversation_id: int, local_only: bool = False) -> None:
    def job():
        try:
            refresh(conversation_id, local_only)
        except Exception:
            log.exception("chat summary failed for conversation %s", conversation_id)
    _pool.submit(job)
