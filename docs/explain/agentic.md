# The agentic part: router modes, planning, subagents and tool approvals

## Two ways the Router decides
The Router block has a setting, **How it decides**:

- **Fixed rules** (default). Simple rules look at the question and at what is connected to the agent
  (documents, calculator, date and time, web, database, MCP servers) and pick one route: search the documents,
  use a tool, or both.
- **The model plans the steps**. The model works one step at a time. Each step is one small JSON object with one
  action: `search` (short English search words, even for a Telugu or Hindi question), `tool` (one connected tool
  with its arguments), `answer`, or `delegate` (only when subagents are switched on). The app runs the step, shows
  the model what it found, and asks for the next one.

## Limits that keep it safe
- At most **4 steps** by default; the Router can allow 6 or 8.
- Only tools that are drawn into the agent are accepted. A step naming any other tool is refused.
- An unreadable reply is retried once; a repeated step is pointed out and then stopped.
- The whole question is also searched once at the end, so planning never finds less than the fixed rules.

## Subagents
With **Subagents** switched on, the model can hand one separate part of a question to a subagent. A subagent
has its own plan of at most **3 steps**, works on the same sources and tools, cannot delegate again, and reports
back. There are at most **2 subagents** per question. In the run log their steps are shown indented (1.1, 1.2).

## Tool approval rules
Each tool block has an **Approval** setting: *default* asks a person only before a tool changes data, *always*
asks before every use, and *never* blocks the tool (it is not offered to the model and refuses to run).

## The answer stays grounded
However the steps were chosen, the final answer is written only from what was found, with the same citations
and sentence check as every other answer. If nothing supports a part of the question, the answer says so.
