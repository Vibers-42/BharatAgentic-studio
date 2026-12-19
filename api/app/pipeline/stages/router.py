"""Router stage: decides whether the agent should search the sources, call a tool, or answer directly.
Simple, explainable rules based on what is drawn into the agent and what the question looks like."""

import re

from ..context import RunContext
from ..graph import SOURCE_TYPES, TOOL_TYPES, Graph, Node

# "1200 * 0.18", "450+30", "18% of 1200". Minus and slash need spaces around them,
# so dates like 2024-11-23 or 12/05 are not mistaken for sums.
ARITHMETIC = re.compile(r"\d\s*[+*x×÷]\s*\d|\d\s+[-/]\s+\d|\d\s*%\s*of\s*\d")
MATH_WORDS = {"calculate", "sum", "total", "percent", "percentage", "multiply", "divide",
              "जोड़", "गुणा", "प्रतिशत", "కూడిక", "గుణకారం", "శాతం"}
GREETINGS = {"hi", "hello", "hey", "namaste", "namaskar", "namaskaram", "thanks", "thank you", "dhanyavad",
             "नमस्ते", "धन्यवाद", "నమస్కారం", "ధన్యవాదాలు"}
WORD = re.compile(r"[\wऀ-౿]+")


# "My lab test cost Rs. 1200 ... how much will I get back?": a number plus a how-much / total question.
AMOUNT_QUESTION = ("how much", "how many rupees", "what amount", "get back", "total", "కి ఎంత", "कितना", "कितने")
ORDER_WORDS = re.compile(r"\bord-\d+|\border(s)?\b|ఆర్డర్|ऑर्डर", re.I)


# Questions about the assistant itself. "Who are you" style questions are answered from the built-in description
# at once; a question that only names BharatAgent still searches the sources first (someone may have connected
# BharatAgent's own docs) and falls back to the description when they hold nothing about it.
ABOUT_YOU = re.compile(
    r"\bwho are you\b|\bwhat are you\b|\bwhat can you do\b|\babout (?:you|yourself)\b|\bintroduce yourself\b|"
    r"\b(?:nuvvu|meeru) evaru\b|\b(?:tum|aap) kaun\b|నువ్వు ఎవరు|మీరు ఎవరు|तुम कौन|आप कौन|"
    r"నువ్వు ఏమి చేయగలవు|तुम क्या कर सकते", re.I)
APP_NAME = re.compile(r"bharat\s*agent|భారత్\s*ఏజెంట్|भारत\s*एजेंट", re.I)


ABOUT_YOU_MAX_WORDS = 6  # "who are you?", "what can you do", "nuvvu evaru": short; longer ones ask about something else


def about_app(question: str) -> str | None:
    """'you' when the question asks who or what the assistant is, 'name' when it names BharatAgent, else None."""
    if ABOUT_YOU.search(question) and len(question.split()) <= ABOUT_YOU_MAX_WORDS:
        return "you"
    if APP_NAME.search(question):
        return "name"
    return None


def looks_like_math(question: str) -> bool:
    text = question.lower()
    if ARITHMETIC.search(text) or set(WORD.findall(text)) & MATH_WORDS:
        return True
    return bool(re.search(r"\d", text)) and any(p in text for p in AMOUNT_QUESTION)


# Date questions ("what is today's date", "how many days until 25 December") and web questions (a link, or "search
# the web / Wikipedia"): with the matching block connected, these use the tool.
DATE_QUESTION = re.compile(
    r"\btoday'?s date\b|\bwhat (?:is the )?(?:date|day)\b|\bwhich day\b|\bday of the week\b|\bhow many days\b|"
    r"\bdays (?:until|till|left|from|between)\b|\bdays? (?:after|before|from now)\b|\bweeks? from\b|"
    r"\bdeadline\b|\bwhat time\b|\bentha samayam\b|\benni rojulu\b|\bkitne din\b|\baaj ki tareekh\b|"
    r"తేదీ|ఎన్ని రోజులు|ఏ రోజు|तारीख|कितने दिन|कौन सा दिन", re.I)
WEB_QUESTION = re.compile(r"https?://\S+|\bwikipedia\b|\bsearch (?:the )?(?:web|internet|online)\b|"
                          r"\b(?:look|search) (?:it )?up online\b|\bon the internet\b|వికీపీడియా|विकिपीडिया", re.I)


def asks_date(question: str) -> bool:
    return bool(DATE_QUESTION.search(question))


def asks_web(question: str) -> bool:
    return bool(WEB_QUESTION.search(question))


def mentions_orders(question: str) -> bool:
    return bool(ORDER_WORDS.search(question))


# Questions that ask for records: counts, lists, statuses, dates. With a database connected and no documents, any
# question that is not a greeting goes to the database; with documents too, these words pick the database.
DATA_QUESTION = re.compile(
    r"\bhow many\b|\bcount\b|\blist\b|\bshow\b|\bwhich\b|\bwho\b|\btotal\b|\baverage\b|\bnumber of\b|"
    r"\btoday\b|\btomorrow\b|\byesterday\b|\bthis week\b|\blast week\b|\bpending\b|\bscheduled\b|\bstatus\b|"
    r"\bupcoming\b|\blatest\b|\brecent\b|\bappointments?\b|\bpatients?\b|\brecords?\b|\breports?\b|"
    r"\bentha mandi\b|\benni\b|\bkitne\b|\bkaun\b|\baaj\b|\brepu\b|\bkal\b|ఎన్ని|ఎవరు|ఈరోజు|రేపు|कितने|कौन|आज|कल",
    re.I)


def wants_data(question: str, table_words: set[str]) -> bool:
    text = question.lower()
    if DATA_QUESTION.search(text):
        return True
    return any(w and w in text for w in table_words)


def _table_words(nodes: list[Node]) -> set[str]:
    """Table names of the connected databases ("lab_tests" also as "lab tests"), so naming a table picks the tool."""
    from ... import databases
    words = set()
    for n in nodes:
        try:
            for t in databases.table_names(databases.cached_schema(int(n.config.get("connection_ref")))):
                words |= {t.lower(), t.lower().replace("_", " ")}
        except Exception:
            continue
    return words


def is_greeting(question: str) -> bool:
    return question.lower().strip(" !.?।") in GREETINGS


def run(ctx: RunContext, node: Node, graph: Graph, agent: Node) -> dict:
    connected = graph.connected_to(agent.id)
    sources = [n.id for n in connected if n.type in SOURCE_TYPES]
    tools = [n.id for n in connected if n.type in TOOL_TYPES]
    calculator = any(n.type == "tool_calculator" for n in connected)
    mcp = any(n.type == "tool_mcp" for n in connected)
    sql_nodes = [n for n in connected if n.type == "tool_sql"]
    dates = any(n.type == "tool_datetime" for n in connected)
    web = any(n.type == "tool_web" for n in connected)
    http = any(n.type == "tool_http" for n in connected)
    added_mcp = any(n.type == "tool_mcp" and str(n.config.get("server", "")).startswith("project:") for n in connected)

    about = about_app(ctx.question)
    ctx.about_app = about is not None
    planned = node.config.get("mode") == "model" and (sources or tools)
    if is_greeting(ctx.question):
        ctx.route, why = "direct", "greeting or thanks"
    elif planned and about != "you":
        # Model-driven agent: no fixed rules; the model plans its own searches and tool calls (bounded steps).
        from ..planning import MAX_STEPS, STEP_CHOICES
        steps = node.config.get("max_steps") if node.config.get("max_steps") in STEP_CHOICES else MAX_STEPS
        subagents = node.config.get("subagents") is True
        ctx.plan_options = {"max_steps": steps, "subagents": subagents}
        ctx.route, why = "plan", (f"the model plans the steps itself (at most {steps} steps"
                                  + (", and it may hand parts of the question to subagents)" if subagents else ")"))
    elif about == "you" or (about == "name" and not sources):
        ctx.route, why = "direct", "the question is about BharatAgent Studio itself"
    elif dates and asks_date(ctx.question):
        ctx.route, why = "tool", "the question is about dates and a date & time block is connected"
    elif web and asks_web(ctx.question):
        ctx.route, why = "tool", "the question asks for a web page or a web search and a web block is connected"
    elif calculator and looks_like_math(ctx.question):
        ctx.route, why = "tool", "the question needs a calculation and a calculator is connected"
    elif mcp and mentions_orders(ctx.question):
        ctx.route, why = "tool", "the question is about orders and an MCP tool is connected"
    elif added_mcp and not sources:
        ctx.route, why = "tool", "an MCP server added to the project is the agent's only knowledge"
    elif http and not sources:
        ctx.route, why = "tool", "an HTTP API block is the agent's only knowledge"
    elif sql_nodes and (not sources or wants_data(ctx.question, _table_words(sql_nodes))):
        ctx.route, why = "tool", ("a database is connected and the question asks for records" if sources
                                  else "a database is connected to the agent")
    elif sources:
        ctx.route, why = "search", ("sources are connected to the agent (if they say nothing about BharatAgent, "
                                    "the built-in description answers)" if about else "sources are connected to the agent")
    else:
        ctx.route, why = "direct", "no sources are connected to the agent"

    return {"route": ctx.route, "why": why, "sources": sources, "tools": tools}
