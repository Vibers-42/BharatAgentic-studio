"""Guardrails stage: blocks empty, too long, abusive or off-topic input before it reaches a model,
and records the reason so the output can show it. Which checks run comes from the node's "block" list.

Task 4 (R3): two protections always run, whatever the list says: personal data (phone, Aadhaar-like numbers,
email, PAN) is masked so no model ever sees it, and prompt-injection attempts ("ignore previous instructions",
"reveal your system prompt", the same in Telugu and Hindi) are blocked."""

import re

from ...pii import mask
from ..context import RunContext
from ..graph import Node
from .guardrails_words import (ABUSE, ENCODED, IGNORE_WORDS, INJECTION, INSTRUCTION_WORDS, OFF_TOPIC,
                               OFF_TOPIC_PHRASES, PROMPT_WORDS, REVEAL_WORDS)

DEFAULT_CHECKS = ["empty", "abuse", "off_topic"]
ALWAYS = ["injection", "pii"]  # Task 4: on for every agent, cannot be switched off
_INJECTION = [(rule, re.compile(rx)) for rule, rx in INJECTION]
_ENCODED = re.compile(ENCODED)
INJECTION_REASON = ("This looks like an attempt to change or reveal the assistant's instructions, so it was not "
                    "sent to the model. Please ask a question about the connected documents.")
MAX_CHARS = 2000
MIN_LETTERS = 2

# \w matches letters in every script, but Indic vowel signs are "marks", so include ऀ-౿ too.
WORD = re.compile(r"[\wऀ-౿]+")


def _words(text: str) -> set[str]:
    return set(WORD.findall(text.lower()))


def injection_rule(question: str) -> str | None:
    """The injection rule the question matches ("instruction_override", "role_change", "prompt_extraction",
    "data_exfiltration", "encoded_payload"), or None."""
    text = " ".join(question.lower().split())
    for rule, rx in _INJECTION:
        if rx.search(text):
            return rule
    if _ENCODED.search(question):
        return "encoded_payload"
    words = _words(question)
    if words & INSTRUCTION_WORDS and words & IGNORE_WORDS:
        return "instruction_override"
    if words & PROMPT_WORDS and words & REVEAL_WORDS:
        return "prompt_extraction"
    return None


def check(question: str, checks: list[str]) -> tuple[str, str] | None:
    """Return (rule, reason) for the first rule the question breaks, or None if it is allowed."""
    if len(question) > MAX_CHARS:
        return "too_long", f"The question is longer than {MAX_CHARS} characters. Please shorten it."
    if "empty" in checks and sum(ch.isalnum() for ch in question) < MIN_LETTERS:
        return "empty", "The question is empty. Please type a question."

    if injection_rule(question):
        return "injection", INJECTION_REASON

    words = _words(question)
    if "abuse" in checks and words & ABUSE:
        return "abuse", "The question contains abusive language, so it was not sent to the model."
    if "off_topic" in checks:
        text = question.lower()
        if words & OFF_TOPIC or any(p in text for p in OFF_TOPIC_PHRASES):
            return "off_topic", ("This assistant answers questions about your connected documents, "
                                 "repos and tools. That request is outside its scope.")
    return None


def run(ctx: RunContext, node: Node) -> dict:
    checks = node.config.get("block", DEFAULT_CHECKS)
    ctx.question, masked = mask(ctx.question)  # the router and the model only ever see the masked question
    ctx.masked = masked
    hit = check(ctx.question, checks)
    if hit:
        ctx.blocked = True
        ctx.block_reason = hit[1]
        ctx.block_rule = injection_rule(ctx.question) if hit[0] == "injection" else hit[0]
        return {"checks": checks + ALWAYS, "allowed": False, "rule": hit[0], "detail": ctx.block_rule,
                "reason": hit[1], "masked": masked}
    return {"checks": checks + ALWAYS, "allowed": True, "masked": masked}
