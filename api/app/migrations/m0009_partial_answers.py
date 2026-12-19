"""Answers to part of a question: the analytics log gets the outcome "partial" (the rest of the question is listed
with the unanswered questions, so the builder sees which documents are missing)."""


def upgrade(conn, upload_dir: str) -> None:
    conn.execute("ALTER TABLE question_log DROP CONSTRAINT IF EXISTS question_log_outcome_check")
    conn.execute("""ALTER TABLE question_log ADD CONSTRAINT question_log_outcome_check
                    CHECK (outcome IN ('answered', 'partial', 'refused', 'blocked', 'direct', 'error'))""")
