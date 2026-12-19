"""Model-driven agent: instead of the router's fixed rules, the model plans the work one step at a time.

Each step it chooses ONE action and replies with a small JSON object:
  {"thought": "...", "action": "search", "query": "refund for cancelled lab test"}
  {"thought": "...", "action": "tool", "node_id": "t1", "tool": "calculate", "args": {"expression": "1200 * 80%"}}
  {"thought": "...", "action": "answer"}
  {"thought": "...", "action": "delegate", "task": "find the physiotherapy refund rule"}   (subagents on only)
A delegated task is worked on by a subagent: its own short plan (at most SUB_STEPS search/tool steps, no further
delegation) over the same connected sources and tools, whose findings come back as one report. At most MAX_SUBAGENTS
per question. The agent stage runs the action, shows the model what it found, and asks for the next step, until the model
chooses "answer" or the turn limit is reached. The final answer is then written from everything found, with
the same citations and sentence check as any other answer, so planning never lets the model answer from its
own knowledge. JSON (not each provider's native function calling) works the same on Groq, Gemini and Qwen."""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

MAX_STEPS = 4            # default turn limit: at most this many steps before the answer is written
STEP_CHOICES = (4, 6, 8)  # the router block may allow longer plans
SUB_STEPS = 3            # a subagent's own turn limit
MAX_SUBAGENTS = 2        # subagents per question
PASSAGE_CHARS = 450       # each found passage shown back to the model (prices are often mid-passage)
MAX_FINDING_CHARS = 1400  # one finding (up to 3 passages) is cut to this, so prompts stay small
STEP_ATTEMPTS = 2         # one retry when the model's reply holds no readable step
UNREADABLE = ("The model did not return a step.", "The model's step was not valid JSON.")
ACTIONS = ("search", "tool", "answer", "delegate")

SYSTEM = (
    "You plan the work of a document assistant, one step at a time. Reply with ONE JSON object only, no other text:\n"
    '{"thought": "<one short sentence>", "action": "search", "query": "<short English search words>"}\n'
    '{"thought": "<one short sentence>", "action": "tool", "node_id": "<id>", "tool": "<tool name>", "args": {...}}\n'
    '{"thought": "<one short sentence>", "action": "answer"}\n'
    "Rules: search the documents before answering a question about them. Search one topic at a time with short, "
    "specific English words, even when the question is in Telugu or Hindi; split a question with several parts into "
    "several searches. If a search finds nothing relevant or nothing new, the documents do not have that part: do not "
    "search it again in other words; move on to the next part of the question (the answer will say what is missing). "
    "Use a tool for arithmetic, records or orders, taking numbers from what you found. Choose "
    '"answer" as soon as the findings are enough, or when more steps will not help. Never repeat a step. Use only the '
    "listed tools, with the exact node_id and tool name. For the calculator write one expression with the actual "
    "numbers; for a database write one SQL statement over the listed tables."
)
DELEGATE_RULE = (
    "\nYou may also hand ONE self-contained part of a question with several parts to a subagent:\n"
    '{"thought": "<one short sentence>", "action": "delegate", "task": "<the part, as a complete question>"}\n'
    "The subagent searches and uses tools for that part on its own and reports back. When the question has two or "
    "more clearly separate parts (different topics), start by delegating each separate part to its own subagent, "
    "then answer from their reports; never delegate the whole question, and do simple one-topic questions yourself."
)
SUBAGENT_RULE = (
    "\nYou are a subagent working on ONE part of a bigger question (the Task below). Work only on that task and "
    'choose "answer" as soon as your findings cover it; another agent writes the final answer.'
)


def system(delegate: bool = False, subagent: bool = False) -> str:
    return SYSTEM + (DELEGATE_RULE if delegate else "") + (SUBAGENT_RULE if subagent else "")


@dataclass
class Step:
    action: str                      # "search", "tool" or "answer"
    thought: str = ""
    query: str = ""                  # search
    task: str = ""                   # delegate
    node_id: str = ""                # tool
    tool: str = ""
    args: dict = field(default_factory=dict)

    def key(self) -> str:
        """Same key = same step: a model that repeats itself is stopped instead of looping."""
        if self.action == "search":
            return f"search:{self.query.lower().strip()}"
        if self.action == "delegate":
            return f"delegate:{self.task.lower().strip()}"
        return f"tool:{self.node_id}.{self.tool}:{json.dumps(self.args, sort_keys=True)}"


def _today_lines() -> list[str]:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    day = timedelta(days=1)
    return [f"Today is {today.isoformat()} ({today.strftime('%A')}); tomorrow is {(today + day).isoformat()}; "
            f"yesterday was {(today - day).isoformat()}. Dates in a database are YYYY-MM-DD text."]


def prompt(question: str, documents: list[str], tools: list[dict], findings: list[str], steps_left: int,
           label: str = "Question") -> str:
    lines = []
    if documents:
        lines += ["Documents you can search:"] + [f"- {d}" for d in documents]
    offered = [t for t in tools if t.get("tool")]
    if offered:
        lines += ["", "Tools:"] + [f'- node_id "{t["node_id"]}", tool "{t["tool"]}", args {json.dumps(t["args"])}: '
                                   f'{t["description"]}' for t in offered]
        if any(t["tool"] in ("sql_query", "sql_execute") for t in offered):
            lines += _today_lines()
    lines += ["", f"{label}: {question}", "", "Findings so far:"]
    lines += [f"{i}. {f[:MAX_FINDING_CHARS]}" for i, f in enumerate(findings, 1)] or ["(none yet)"]
    lines += ["", f"Steps left before you must answer: {steps_left}", "", "JSON:"]
    return "\n".join(lines)


def unreadable(problem: str | None) -> bool:
    return problem in UNREADABLE


def parse(text: str, tools: list[dict], delegate: bool = False) -> tuple[Step | None, str | None]:
    """Read one step. Returns (step, problem). A tool that is not drawn into the agent is refused, so the model
    can never invent a tool or reach an unconnected node."""
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return None, "The model did not return a step."
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None, "The model's step was not valid JSON."
    if not isinstance(data, dict) or data.get("action") not in ACTIONS:
        return None, "The model's step had no known action."
    if data["action"] == "delegate" and not delegate:
        return None, "Subagents are not switched on for this agent."
    step = Step(action=data["action"], thought=str(data.get("thought") or "")[:300])
    if step.action == "search":
        step.query = str(data.get("query") or "").strip()[:200]
        if not step.query:
            return None, "The model asked to search without a query."
    elif step.action == "delegate":
        step.task = str(data.get("task") or "").strip()[:300]
        if not step.task:
            return None, "The model delegated without a task."
    elif step.action == "tool":
        step.node_id, step.tool = str(data.get("node_id") or ""), str(data.get("tool") or "")
        args = data.get("args") or {}
        offered = {(t["node_id"], t["tool"]) for t in tools if t.get("tool")}
        if (step.node_id, step.tool) not in offered or not isinstance(args, dict):
            return None, f"The model asked for a tool that is not connected: {step.node_id}.{step.tool}"
        step.args = args
    return step, None


def document_names(sources) -> list[str]:
    """What the model is told it can search: each connected source's file, link or repository."""
    names = []
    for n in sources:
        c = n.config
        names.append(str(c.get("file") or c.get("name") or c.get("url") or c.get("repo") or n.id))
    return names
