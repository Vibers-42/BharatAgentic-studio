"""Task 4 (R3): hides personal data before it reaches a model, the database or the logs.

mask(text) replaces Indian mobile numbers, Aadhaar-like numbers, email addresses and PAN numbers with [phone],
[aadhaar], [email] and [pan], and says which kinds it found. install_log_masking() makes every log record pass
through mask() as it is created, whichever logger wrote it.

The patterns are deliberately simple and err on the side of hiding: a 12-digit number is treated as an Aadhaar
number and a 10-digit number starting 6-9 as a phone number. Amounts ("Rs 3,500"), dates and order ids
("ORD-1001") are left alone."""

import logging
import re

# Aadhaar: 12 digits, first digit 2-9, often written 1234 5678 9012 or 1234-5678-9012.
AADHAAR = re.compile(r"(?<![\d-])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\d-])")
# Mobile: optional +91 / 91 / 0, then 10 digits starting 6-9, with optional single spaces or dashes between digits.
PHONE = re.compile(r"(?<![\d+])(?:\+?91[ -]?|0)?[6-9](?:[ -]?\d){9}(?![\d])")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")

# Order matters: Aadhaar (12 digits) before phone (10 digits), so a 12-digit number is never half-masked.
RULES = [("aadhaar", AADHAAR), ("phone", PHONE), ("email", EMAIL), ("pan", PAN)]


def mask(text: str | None) -> tuple[str, list[str]]:
    """Return (masked text, kinds found), e.g. ("call me on [phone]", ["phone"])."""
    if not text:
        return text or "", []
    found = []
    for kind, pattern in RULES:
        text, n = pattern.subn(f"[{kind}]", text)
        if n:
            found.append(kind)
    return text, found


def mask_text(text: str | None) -> str:
    return mask(text)[0]


_installed = False


def install_log_masking() -> None:
    """Mask personal data in every log record from now on (all loggers, including uvicorn's)."""
    global _installed
    if _installed:
        return
    make = logging.getLogRecordFactory()

    def factory(*args, **kwargs):
        record = make(*args, **kwargs)
        try:
            message = record.getMessage()
        except Exception:  # a broken format string: leave the record as it is
            return record
        masked = mask_text(message)
        if masked != message:
            record.msg, record.args = masked, ()
        return record

    logging.setLogRecordFactory(factory)
    _installed = True
