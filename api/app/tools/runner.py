"""Runs the tool calls the agent planned, with the rules that keep tools safe:
- only a tool node drawn into the agent can run (the planner only sees those, and this checks again);
- an MCP tool must exist on its allowlisted server and be marked read-only, unless the node explicitly
  sets allow_write; a tool that changes data additionally waits for the user's approval (agent stage);
- each call has its own result or error, so one failing tool does not stop the answer."""

import json
import time
from dataclasses import dataclass

from ..pipeline.graph import Node
from .. import databases
from . import calculator, mcp_client, open_tools


@dataclass
class ToolCall:
    node_id: str
    tool: str          # "calculator", or the MCP tool's name
    args: dict


def _arg_types(schema: dict) -> dict:
    """A compact view of a tool's JSON schema for the planner prompt: {"order_id": "string"}. Keeping the
    prompt short matters on the local model, which reads every token of it before planning."""
    return {name: prop.get("type", "string") for name, prop in (schema.get("properties") or {}).items()}


def label(node: Node, tool: str) -> str:
    """How a tool call is named to the user: calculator, orders-db.cancel_order, "Clinic records".sql_query."""
    if node.type == "tool_calculator":
        return "calculator"
    if node.type == "tool_sql":
        return f"{node.config.get('name') or 'database'}.{tool}"
    if node.type in ("tool_datetime", "tool_web"):
        return tool
    if node.type == "tool_http":
        return f"{node.config.get('name') or 'api'}.{tool}"
    server = node.config.get("server") or ""
    return f"{node.config.get('name') or server}.{tool}"


def _sql_tools(node: Node) -> list[dict]:
    try:
        rec = databases.load(int(node.config.get("connection_ref")))
    except (databases.DatabaseError, TypeError, ValueError) as exc:
        return [{"node_id": node.id, "tool": None, "error": str(exc)}]
    node.config.setdefault("name", rec.name)
    engine = databases.ENGINE_NAMES.get(rec.engine, rec.engine)
    schema = databases.schema_text(databases.cached_schema(rec.id), rec.allowed_tables)
    if rec.engine == "mongodb":
        return [{"node_id": node.id, "tool": "mongo_query", "read_only": True, "args": {"query": "object"},
                 "description": f"Run ONE read-only MongoDB query on '{rec.name}'. query is a JSON object: "
                                "{\"collection\": name, \"filter\": {...}, \"projection\": {...}, \"sort\": {field: 1|-1}, "
                                "\"limit\": n} for a find, or {\"collection\": name, \"pipeline\": [stages]} for an "
                                "aggregation ($match, $group, $sort, $limit, $project, $count, $unwind, $lookup). "
                                f"Collections and fields: {schema}. At most {rec.row_limit} documents come back."}]
    out = [{"node_id": node.id, "tool": "sql_query", "read_only": True, "args": {"sql": "string"},
            "description": f"Run ONE read-only {engine} SELECT on the database '{rec.name}'. Tables: {schema}. "
                           f"At most {rec.row_limit} rows come back."}]
    if rec.allow_write and node.config.get("allow_write") is True:
        out.append({"node_id": node.id, "tool": "sql_execute", "read_only": False, "args": {"sql": "string"},
                    "description": f"Run ONE {engine} INSERT, UPDATE or DELETE on '{rec.name}' (same tables). Use it whenever "
                                   "the user asks to cancel, change, add or remove records, e.g. 'cancel appointment 30' -> "
                                   "UPDATE appointments SET status = 'cancelled' WHERE id = 30. Nothing runs until a "
                                   "person approves it, so plan the change; do not refuse."})
    return out


def _mcp_kw(server: str, project_id: int | None) -> dict:
    """A server added to a project is only usable by agents running in that project."""
    return {"project_id": project_id} if mcp_client.is_project_server(server) else {}


APPROVAL_RULES = ("default", "always", "never")


def approval_rule(node: Node) -> str:
    """The tool block's approval rule. It can only make a tool stricter, never skip the approval of a change:
    default = ask only before a change; always = ask before every use; never = the tool is blocked."""
    rule = node.config.get("approval", "default")
    return rule if rule in APPROVAL_RULES else "default"


def describe(nodes: list[Node], project_id: int | None = None) -> list[dict]:
    """What each connected tool can do, for the planner prompt. MCP servers are asked for their tool list;
    an unreachable server is reported instead of failing the question. Blocked tools are not offered."""
    out = []
    for node in nodes:
        if approval_rule(node) == "never":
            continue
        if node.type == "tool_calculator":
            out.append({"node_id": node.id, "tool": "calculator", "args": {"expression": "string"},
                        "description": "Exact arithmetic on numbers, e.g. '1200 * 80%' or '(300 + 3500) / 2'."})
        elif node.type == "tool_sql":
            out.extend(_sql_tools(node))
        elif node.type in ("tool_datetime", "tool_web"):
            listed = open_tools.DATETIME_TOOLS if node.type == "tool_datetime" else open_tools.WEB_TOOLS
            out.extend({"node_id": node.id, "read_only": True, **t} for t in listed)
        elif node.type == "tool_http":
            base = str(node.config.get("base_url") or "")
            if not base:
                out.append({"node_id": node.id, "tool": None, "error": "The HTTP block has no base address."})
                continue
            for t in open_tools.http_tools(node.config.get("allow_post") is True):
                out.append({"node_id": node.id, "read_only": t.get("read_only", True), **t,
                            "description": f"{t['description']} Base address: {base}"})
        elif node.type == "tool_mcp":
            server = node.config.get("server", "")
            try:
                tools = mcp_client.list_tools(server, **_mcp_kw(server, project_id))
            except mcp_client.MCPError as exc:
                out.append({"node_id": node.id, "tool": None, "error": str(exc)})
                continue
            for t in tools:
                # An outside server's tools are all offered; each call then waits for approval (read_only False).
                if t["read_only"] or node.config.get("allow_write") is True or t.get("external"):
                    if t["name"] == "ping":
                        continue
                    out.append({"node_id": node.id, "tool": t["name"], "server": server, "read_only": t["read_only"],
                                "args": _arg_types(t["input_schema"]), "description": t["description"].split("\n")[0]})
    return out


def run(call: ToolCall, connected: dict[str, Node], project_id: int | None = None) -> dict:
    """Execute one call. Returns {"node_id", "tool", "args", "ok", "output"|"error", "ms"}."""
    start = time.perf_counter()
    result = {"node_id": call.node_id, "tool": call.tool, "args": call.args}
    try:
        node = connected.get(call.node_id)
        if node is None:
            raise PermissionError(f"Tool node '{call.node_id}' is not connected to the agent, so it cannot run.")
        if approval_rule(node) == "never":
            raise PermissionError(f"The tool block '{node.id}' is blocked by its approval rule.")
        if node.type == "tool_calculator":
            if call.tool != "calculator":
                raise PermissionError(f"Node '{node.id}' is a calculator; it has no tool '{call.tool}'.")
            out = calculator.evaluate(str(call.args.get("expression", "")))
            result["output"] = f"{out['expression']} = {out['result']}"
        elif node.type == "tool_mcp":
            server = node.config.get("server", "")
            listed = {t["name"]: t for t in mcp_client.list_tools(server, **_mcp_kw(server, project_id))}
            tool = listed.get(call.tool)
            if tool is None:
                raise PermissionError(f"Server '{server}' has no tool '{call.tool}'.")
            if not tool["read_only"] and node.config.get("allow_write") is not True and not tool.get("external"):
                raise PermissionError(f"Tool '{call.tool}' is not read-only; this node only allows read-only tools.")
            result["output"] = mcp_client.call_tool(server, call.tool, call.args, **_mcp_kw(server, project_id))
        elif node.type == "tool_sql":
            if call.tool not in ("sql_query", "sql_execute", "mongo_query"):
                raise PermissionError(f"Node '{node.id}' is a database; it has no tool '{call.tool}'.")
            rec = databases.load(int(node.config.get("connection_ref")))
            if (call.tool == "mongo_query") != (rec.engine == "mongodb"):
                raise PermissionError(f"'{call.tool}' does not match this {databases.ENGINE_NAMES.get(rec.engine)} database.")
            write = call.tool == "sql_execute"
            if write and not (rec.allow_write and node.config.get("allow_write") is True):
                raise PermissionError("Writing is not switched on for this database.")
            query = call.args.get("query") if rec.engine == "mongodb" else call.args.get("sql", "")
            if isinstance(query, (dict, list)):
                query = json.dumps(query, ensure_ascii=False)
            out = databases.run_query(rec, str(query or ""), write=write)
            result["output"] = databases.as_text(out)
            result["table"] = {"columns": out["columns"], "rows": out["rows"][:20], "truncated": out["truncated"]
                               or len(out["rows"]) > 20, "changed": out["changed"], "sql": out["sql"]}
        elif node.type == "tool_datetime":
            result["output"] = open_tools.run_datetime(call.tool, call.args)
        elif node.type == "tool_web":
            result["output"] = open_tools.run_web(call.tool, call.args)
        elif node.type == "tool_http":
            result["output"] = open_tools.run_http(call.tool, call.args, node.config)
        else:
            raise PermissionError(f"Node '{node.id}' is not a tool.")
        result["ok"] = True
    except (calculator.CalculatorError, mcp_client.MCPError, databases.DatabaseError, open_tools.OpenToolError,
            PermissionError, TypeError, ValueError) as exc:
        result["ok"], result["error"] = False, str(exc)
    result["ms"] = round((time.perf_counter() - start) * 1000)
    return result
