"""Open tools: date & time, and the web (Wikipedia search and reading one public page).

Date & time works with India time (Asia/Kolkata) and never needs the network. The web tools are read-only: they only
download, through the same safe fetch as docs links (http/https only, every redirect checked, private and internal
addresses refused, a size limit), and they cannot send any data anywhere. Wikipedia search uses the free public API
of the English, Telugu or Hindi Wikipedia, so it needs no key.
"""

import html as html_lib
import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

from ..rag import fetch as fetching
from ..rag.webpage import html_to_text

IST = ZoneInfo("Asia/Kolkata")
SEARCH_RESULTS = 3
EXTRACT_CHARS = 900
PAGE_BYTES = 2 * 1024 * 1024
PAGE_CHARS = 3500
WIKI_LANGS = {"en", "te", "hi"}


class OpenToolError(Exception):
    pass


# ---------------------------------------------------------------- date & time

DATETIME_TOOLS = [
    {"tool": "today", "args": {},
     "description": "Today's date, weekday and the current time in India (IST)."},
    {"tool": "days_between", "args": {"start": "string", "end": "string"},
     "description": "Days from one date to another (YYYY-MM-DD, or 'today'), e.g. how many days until a deadline."},
    {"tool": "add_days", "args": {"date": "string", "days": "integer"},
     "description": "The date N days after (or before, with a negative N) a date (YYYY-MM-DD or 'today')."},
]


def _now() -> datetime:
    return datetime.now(IST)


def _date(value) -> date:
    text = str(value or "").strip().lower()
    if text in ("", "today", "now"):
        return _now().date()
    if text == "tomorrow":
        return _now().date() + timedelta(days=1)
    if text == "yesterday":
        return _now().date() - timedelta(days=1)
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %B %Y", "%d %b %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            continue
    raise OpenToolError(f"'{value}' is not a date. Use YYYY-MM-DD, like 2026-12-25, or 'today'.")


def _day(d: date) -> str:
    return f"{d.isoformat()} ({d.strftime('%A, %d %B %Y')})"


def run_datetime(tool: str, args: dict) -> str:
    if tool == "today":
        now = _now()
        return f"Today is {_day(now.date())}. The time in India is {now.strftime('%H:%M')} IST."
    if tool == "days_between":
        a, b = _date(args.get("start")), _date(args.get("end"))
        n = (b - a).days
        return f"From {_day(a)} to {_day(b)} is {n} day{'s' if abs(n) != 1 else ''}."
    if tool == "add_days":
        try:
            n = int(args.get("days"))
        except (TypeError, ValueError):
            raise OpenToolError("days must be a whole number, like 7 or -3.")
        if abs(n) > 36500:
            raise OpenToolError("days must be within 100 years.")
        start = _date(args.get("date"))
        return f"{n} day{'s' if abs(n) != 1 else ''} after {_day(start)} is {_day(start + timedelta(days=n))}."
    raise OpenToolError(f"The date & time block has no tool '{tool}'.")


# ---------------------------------------------------------------- web

WEB_TOOLS = [
    {"tool": "web_search", "args": {"query": "string", "language": "string"},
     "description": "Search Wikipedia (language 'en', 'te' or 'hi') for general knowledge that is not in the "
                    "documents. Returns titles, short extracts and links."},
    {"tool": "read_page", "args": {"url": "string"},
     "description": "Read the text of one public web page (http or https), e.g. a link the user gave."},
]

_TAGS = re.compile(r"<[^>]+>")
_MAIN = re.compile(r"<main\b[^>]*>(.*?)</main>", re.S | re.I)


def _get(url: str, max_bytes: int, transport=None) -> fetching.Fetched:
    try:
        return fetching.fetch(url, max_bytes, transport=transport)
    except fetching.FetchError as exc:
        raise OpenToolError(str(exc)) from exc


def web_search(query: str, language: str = "en", transport=None) -> str:
    """The top Wikipedia articles for the query, each with its opening paragraphs (one request: a search used as
    the generator of the plain-text intro extracts), so the answer can come from them and cite them."""
    query = (query or "").strip()
    if not query:
        raise OpenToolError("The search needs a query.")
    lang = language if language in WIKI_LANGS else "en"
    url = (f"https://{lang}.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&utf8=1"
           f"&generator=search&gsrlimit={SEARCH_RESULTS}&gsrsearch={quote(query[:300])}"
           f"&prop=extracts&exintro=1&explaintext=1&exlimit={SEARCH_RESULTS}")
    try:
        data = json.loads(_get(url, 1024 * 1024, transport).body)
    except ValueError as exc:
        raise OpenToolError("Wikipedia's reply could not be read.") from exc
    pages = sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 99))
    if not pages:
        return f"Wikipedia ({lang}) has no results for '{query}'."
    lines = [f"Wikipedia ({lang}) results for '{query}':"]
    for i, page in enumerate(pages[:SEARCH_RESULTS], 1):
        title = page.get("title", "")
        extract = re.sub(r"\s+", " ", html_lib.unescape(page.get("extract") or "")).strip()
        if len(extract) > EXTRACT_CHARS:
            extract = extract[:EXTRACT_CHARS].rsplit(" ", 1)[0] + " …"
        link = f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
        lines.append(f"{i}. {title} ({link}): {extract or '(no summary)'}")
    return "\n".join(lines)


def read_page(url: str, transport=None) -> str:
    url = (url or "").strip()
    if urlparse(url).scheme not in ("http", "https"):
        raise OpenToolError("Give a full http or https address, like https://example.org/page.")
    page = _get(url, PAGE_BYTES, transport)
    if page.content_type not in ("text/html", "text/plain", "application/xhtml+xml", ""):
        raise OpenToolError(f"{page.url} is not a web page ({page.content_type}).")
    raw = page.body.decode("utf-8", errors="replace")
    if "html" in page.content_type or "<html" in raw[:500].lower():
        title, _ = html_to_text(raw[:raw.lower().find("</head>") + 7] if "</head>" in raw.lower() else "")
        main = _MAIN.search(raw)  # the page's main content, without menus and sidebars, when it marks it
        _, text = html_to_text(main.group(1) if main else raw)
        title = title or html_to_text(raw)[0]
    else:
        title, text = "", raw
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        raise OpenToolError(f"{page.url} has no readable text.")
    cut = text[:PAGE_CHARS] + (" … (cut to fit)" if len(text) > PAGE_CHARS else "")
    return f"Page: {page.url}" + (f"\nTitle: {title}" if title else "") + f"\n{cut}"


def run_web(tool: str, args: dict, transport=None) -> str:
    if tool == "web_search":
        return web_search(str(args.get("query", "")), str(args.get("language", "en")), transport)
    if tool == "read_page":
        return read_page(str(args.get("url", "")), transport)
    raise OpenToolError(f"The web block has no tool '{tool}'.")
