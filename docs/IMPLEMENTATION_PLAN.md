# Implementation plan: the 48-hour hackathon build

Six members, six tasks, one product. This plan says **what** each member builds, **how** (files, tables,
endpoints, events, screens), **in what order**, **how to test it**, and **how the six pieces fit together**.

- The short brief for each task is in [TEAM_TASKS.md](TEAM_TASKS.md). This document is the detailed version.
- The final product these tasks move towards is in [final-product/PRD.md](final-product/PRD.md). Requirement
  numbers (FR-n) below point there.
- How the existing app works is in [TECHNICAL_DETAILS.md](TECHNICAL_DETAILS.md) and the main [README](../README.md).

| Member | Task | PRD items | Migration | Risk |
|---|---|---|---|---|
| Member 1 | Multi-step agent | FR-8, FR-14, FR-23 | none | High (core loop) |
| Member 2 | Versions: publish, history, diff | FR-7d, FR-16, FR-17 | `m0004` | Medium |
| Member 3 | Better search and pasted text | FR-10, FR-19, FR-22 | `m0005` | Medium |
| Member 4 | More tools: date/time, HTTP, add MCP servers | FR-12, FR-13, FR-30, FR-31 | `m0008` only if needed | Medium |
| Member 5 | Sign in with GitHub and Google, private repos | (PRD post-v1 item 3) | `m0006` | High (needs OAuth keys) |
| Member 6 | Audit log and API tokens | FR-4, FR-5, FR-43 | `m0007` | Low |

---

## Part A. Rules that keep six branches mergeable

### A1. Setup and branches

1. Everyone runs `setup.cmd` once (README "Run it"). Use the demo account for testing.
2. Branch from the latest `main`: `git switch -c task-<n>-<short-name>`. Never commit to `main` directly.
3. Commit small and often: at least every 2 hours, and always with the app still working.
4. Before each sync point (Part C), run `git fetch origin` then `git rebase origin/main`, fix conflicts, and run the tests.
5. Open a pull request to merge. One other member reads it before merging (pairs: 1↔4, 2↔6, 3↔5).

### A2. Who owns which file

Only the owner changes a file freely. Anyone else changes it only in the way listed here.

| File | Owner | Others may |
|---|---|---|
| `api/app/pipeline/stages/agent.py` | 1 | 3: one line adding `found_by` to the retrieval detail |
| `api/app/tools/planner.py`, `api/app/pipeline/stages/router.py` | 1 | none |
| `api/app/tools/runner.py`, `api/app/tools/mcp_client.py` | 4 | none (1 calls only `runner.describe`, `runner.run`, `runner.label`) |
| `api/app/pipeline/graph.py`, `api/app/pipeline/validate.py` | 4 | 1: agent config keys only |
| `api/app/routes/graphs.py`, `api/app/routes/conversations.py` | 2 | none |
| `api/app/routes/pipeline.py` | 2 | 6: one `audit.record` call in `POST /approvals/{id}` |
| `api/app/rag/*`, `api/app/knowledge.py`, `api/app/routes/sources.py` | 3 | 5: `rag/repo.py` `download()` gains a `token` argument |
| `api/app/routes/auth.py` + new `routes/oauth.py` | 5 | none |
| `api/app/auth.py` | nobody | 5 and 6 only **import** from it; do not edit |
| new `api/app/audit.py`, `api_tokens.py`, `routes/audit.py`, `routes/tokens.py`, `routes/public_api.py` | 6 | everyone calls `audit.record` (A4) |
| `web/src/canvas/RunConsole.jsx`, `web/src/Chat.jsx` | 1 | 2: version badge in Chat header |
| `web/src/canvas/Builder.jsx` + new `canvas/Versions.jsx` | 2 | none |
| `web/src/canvas/graphModel.js`, `PipelineNode.jsx` | 4 | none |
| `web/src/canvas/ConfigPanel.jsx` | 4 | 1: the "Max steps" field in the Agent section |
| `web/src/Knowledge.jsx` | 3 | 5: the "Pick from my GitHub repos" box |
| `web/src/AuthPages.jsx` | 5 | none |
| `web/src/Settings.jsx` + new `web/src/Audit.jsx` | 6 | none |
| `api/app/main.py` | everyone | add only your own `include_router` line |
| `api/app/config.py`, `.env.example` | everyone | add your settings at the **end**, under a comment with your task name |
| `web/src/App.jsx` | everyone | add only your nav entry and route line |
| `web/src/styles.css` | everyone | add your styles at the **end** under `/* Task n: ... */` |

### A3. Database migrations

- New tables and columns go in `api/app/migrations/m000N_<name>.py` with `def upgrade(conn, upload_dir)`.
  Copy `m0003_db_connections.py` as the template. Never edit an older migration or `schema.sql`.
- Numbers are fixed so branches never collide: **0004** versions, **0005** search, **0006** OAuth,
  **0007** audit and tokens, **0008** reserved for task 4.
- The migration test reads the numbers from the folder, so you do not touch `tests/test_tenancy_db.py`.
- Every migration must work on a database that already has demo data (use `ADD COLUMN ... DEFAULT`, never
  `NOT NULL` without a default).

### A4. Contracts between tasks

These are the only places one task depends on another. Each has a deadline (Part C).

**C1. Audit log (task 6 provides, everyone calls).** Task 6 merges this by **hour 4**:

```python
# api/app/audit.py
def record(user_id: int | None, org_id: int | None, action: str, target: str, detail: dict | None = None,
           project_id: int | None = None, conn=None) -> None:
    """Write one audit row. Never raises: a failed audit write is logged, the user's action still succeeds.
    detail must not hold secrets (no passwords, tokens or API keys)."""
```

Action names (dotted, past tense): `database.added`, `database.changed`, `database.removed`, `approval.approved`,
`approval.denied`, `member.role_changed`, `member.removed`, `budget.changed`, `agent.published` (task 2),
`mcp.server_added` (task 4), `auth.oauth_linked` (task 5), `token.created`, `token.revoked`.
Until C1 is merged, write `# TODO(audit): audit.record(...)` where the call goes and add it after the rebase.

**C2. Tools (task 4 provides, task 1 uses).** The planner and the multi-step loop see tools only through
`runner.describe(nodes) -> list[dict]` (each: `node_id`, `tool`, `description`, `args`, `read_only`, optional
`error`) and `runner.run(ToolCall, connected) -> dict` (`ok`, `output`, `error`, `ms`). New tools must fit this
shape; then task 1's loop uses them with no change.

**C3. Run events (task 1 adds, everyone renders safely).** New event, sent once per agent step:

```json
{"type": "step", "stage": "agent", "node_id": "n4", "step": 2, "max_steps": 4,
 "action": "search" | "tool" | "answer", "summary": "Searching refund-policy.pdf for 'cancel refund'"}
```

`RunConsole.jsx` and `Chat.jsx` must ignore event types they do not know (they already do; keep it so).

**C4. Which graph runs (task 2 provides, task 1 and task 6 use).** After task 2, the graph to run comes from one
function: `versions.graph_for_run(graph_id, version_id=None) -> (Graph, version_id)`. Task 6's public API calls it,
so token callers get the published version.

**C5. Encryption (exists).** Store any secret (OAuth tokens, MCP headers) with `databases.encrypt()` /
`databases.decrypt()`. Never store a secret in plain text, never return it from an endpoint, never log it.

**C6. Account linking (task 5).** OAuth links to an existing account only by a **verified** email from the
provider. A new OAuth user gets the same personal workspace and first project as `POST /auth/register`; task 5
moves that code into a shared helper `create_personal_workspace(conn, user_id, name)` inside `routes/auth.py`.

### A5. Definition of done (every task)

1. The "done when" demo works in the running app (`docker compose up -d --build api web`).
2. New tests pass, and `scripts\test-all.ps1` passes in full.
3. No secret in the diff (`git diff origin/main | findstr /i "gsk_ AIza password="` finds nothing new).
4. Free models only. Every model call goes through `app.models.generate`, so fallback, cost and spend limits apply.
5. Works in Local only mode, or says clearly in the UI why it cannot (for example, web requests).
6. The README "What is left" table is updated by the integration lead on merge (not by each member).

---

## Part B. 48-hour timeline

Hours are counted from the start. Sleep in shifts: never more than two members asleep at once, and never both
members of a review pair.

| Hours | Everyone | Milestone |
|---|---|---|
| 0–1 | Pull `main`, run `setup.cmd`, read your task in Part D, create your branch | All six apps running |
| 1–4 | Build step 1 of your task. Task 6 builds C1 first | **Sync 1 (h4):** task 6 merges `audit.record` + `m0007` |
| 4–12 | Build steps 2–3 | Backend of every task works with tests |
| 12 | **Sync 2:** rebase, demo each backend in 5 minutes on a call | Blockers found early |
| 12–22 | Build the UI steps | Each task's "done when" demo works on its branch |
| 22–24 | **Sync 3: merge round 1** in order 1, 3, 4 (lowest conflict first after the core) | `main` has three new features |
| 24–32 | 2, 5, 6 finish; 1, 3, 4 fix bugs found after merge and help | |
| 32–34 | **Sync 4: merge round 2** in order 2, 6, 5 | All six on `main` |
| 34–40 | Integration testing (Part E), bug fixes only | |
| 40 | **Code freeze.** Only demo-breaking fixes after this | |
| 40–44 | Demo data, demo script, README, slides, rehearsal ×2 | |
| 44–48 | Buffer. Rest before presenting | |

**If a task is late at hour 32**, it is cut from the demo, not rushed in. The app on `main` must always work.

---

## Part C. Sync points in detail

- **Sync 1 (h4).** Task 6 opens a PR with `audit.py`, `m0007` (both tables) and tests. Task 2 reviews it. After
  merge, everyone rebases once.
- **Sync 2 (h12).** Each member shows their API working (curl or the Swagger page at http://localhost:8000/docs).
  Agree on any change to a contract in Part A4 here and nowhere else.
- **Sync 3 and 4 (merges).** The integration lead (member 1) merges in the stated order. After each merge:
  `docker compose up -d --build`, run `scripts\test-all.ps1`, and click through the Part E checklist quickly.
  If a merge breaks `main`, revert that merge commit at once and fix it on the branch.

---

## Part D. The six tasks

### Task 1: Multi-step agent (Member 1, integration lead)

**Goal.** Today a rule-based router picks one route and the model plans tool calls once. After this task the
agent decides step by step: search the documents, look at what it found, query the database, calculate, then
answer, up to a maximum number of steps. Every step is shown live and every fact is still cited.

**Design.**

- New module `api/app/pipeline/stages/loop.py` with `run_loop(ctx, node, graph) -> Iterator[dict]`.
- Each step, the model receives: the question, the evidence gathered so far (numbered), the tools offered
  (`runner.describe`), plus a pseudo-tool `search_documents(query)` when sources are connected, and must reply
  with JSON: `{"action": "search", "query": "..."}`, `{"action": "tool", "calls": [...]}` or `{"action": "answer"}`.
- `search` calls the existing `_retrieve` path with the model's query (so task 3's better search is used
  automatically) and adds new chunks to the evidence, without duplicates.
- `tool` reuses the body of `_use_tools` (approvals, denial handling, results as negative-id chunks). Move that
  body into a function `_run_calls(ctx, calls, offered)` so both the old and new paths share it.
- `answer` ends the loop; the existing answer, citation and claim-check code runs on all the evidence.
- Stop conditions: `answer`; `max_steps` reached (default 4, agent config `max_steps`, 1–8); two steps in a row
  that add no new evidence; spend limit reached (the existing budget check already raises).
- **When the loop runs:** agent config `mode: "auto"` (new default for new agents) and the model is a cloud
  model. The local model (`qwen2.5:3b`) and `mode: "fixed"` keep today's router path, because a 3B model does
  not plan reliably. Old saved agents keep today's behaviour unless the user switches them.
- Emits the C3 `step` event before each step.
- Planner prompt lives in `planner.py` as `LOOP_SYSTEM` and `loop_prompt(...)`; parsing in `planner.parse_step`.
  Unreadable JSON: ask once more, then fall back to `answer` with what is gathered.

**Steps.**

1. (h1–4) Refactor `_use_tools` into `_run_calls`; no behaviour change; all tests pass.
2. (h4–8) `planner.LOOP_SYSTEM`, `loop_prompt`, `parse_step` with unit tests on sample model replies (valid,
   unreadable, unknown tool, empty).
3. (h8–12) `loop.run_loop` with the stop conditions; wire it into `agent.run` behind `mode == "auto"`.
4. (h12–16) Telugu/Hindi: the loop prompt asks for search queries in English plus the original language, so
   romanized questions still find English documents.
5. (h16–20) UI: `RunConsole.jsx` shows "Step 2 of 4: searching refund-policy.pdf…"; Chat shows the current step
   under the typing indicator; ConfigPanel Agent section gets "Planning: Automatic / Fixed route" and "Max steps".
6. (h20–22) Tests with a fake model that scripts a 3-step plan (search → sql → answer); approval inside the loop;
   max-steps stop; no-progress stop.

**Tests (`tests/test_agent_loop.py`).** Scripted plans; evidence de-duplicated; approval denied mid-loop leads
to "not carried out"; local model uses the fixed route; old agent without `mode` unchanged; every answer
sentence still needs a citation.

**Done when.** In the "Clinic front desk (records)" agent: *"Which lab tests are waiting for a sample, and what
refund would each get if cancelled?"* shows three steps (database, document search, calculator) and a cited answer.

**Risks.** Groq free-tier limits with several calls per question → keep prompts short, max 4 steps by default,
show the step count in usage. If the loop is unstable at hour 32, ship with `mode: "fixed"` as the default.

---

### Task 2: Versions: publish, history and diff (Member 2)

**Goal.** An agent can be published as an immutable version with a note. Chat uses the latest published version,
and a conversation keeps the version it started with, so answers are reproducible.

**Database (`m0004_versions.py`).**

```sql
CREATE TABLE graph_versions (
    id          SERIAL PRIMARY KEY,
    graph_id    INT NOT NULL REFERENCES graphs(id) ON DELETE CASCADE,
    number      INT NOT NULL,                      -- 1, 2, 3 per agent
    graph       JSONB NOT NULL,                    -- exact snapshot
    note        TEXT NOT NULL DEFAULT '',
    created_by  INT REFERENCES users(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (graph_id, number)
);
ALTER TABLE graphs ADD COLUMN published_version_id INT REFERENCES graph_versions(id) ON DELETE SET NULL;
ALTER TABLE conversations ADD COLUMN version_id INT REFERENCES graph_versions(id) ON DELETE SET NULL;
```

**API (new `api/app/routes/versions.py`, plus `api/app/versions.py` for the logic).**

| Method | Path | Access | Does |
|---|---|---|---|
| POST | `/graphs/{id}/versions` | edit | Validate the saved graph (same checks as save), snapshot it, set it published. Body `{note}` |
| GET | `/graphs/{id}/versions` | view | List: number, note, author, date, is_published |
| GET | `/versions/{vid}` | view | One snapshot (the compiled JSON view) |
| POST | `/versions/{vid}/publish` | edit | Roll back: make an older version the published one |
| GET | `/versions/{a}/diff/{b}` | view | Diff (below) |

- `versions.diff(a, b)`: nodes added, removed and changed (config keys that differ, old → new); edges added and
  removed. Pure function, unit-tested.
- `versions.graph_for_run(graph_id, version_id=None)` (contract C4): a pinned version if given; else the
  published version; else the saved draft (so agents never published still work).
- Chat: a new conversation stores `version_id` from `graph_for_run`; later turns reuse it. The builder's Run tab
  always runs the draft. Change `routes/pipeline.py` `/run` to call `graph_for_run` when `graph_id` is given and
  no edited graph is sent.
- Audit: `agent.published` (C1).

**UI.** Builder toolbar: **Publish** button (asks for a note) and a "v3 · published" badge. New
`canvas/Versions.jsx` side panel: version list, "View JSON", "Compare with…" (two selects), "Make this the
published version". The diff shows added nodes green, removed red, changed amber with old → new values; also
highlight changed nodes on the canvas when the panel is open. Chat header shows "Agent name · v3".

**Steps.** (h1–4) migration + `versions.py` + diff unit tests → (h4–10) routes + access tests → (h10–12)
`graph_for_run` in `/run` and conversations → (h12–20) Versions panel, Publish button, badge → (h20–22) canvas
highlighting and tests.

**Tests (`tests/test_versions_db.py`).** Numbers increase per agent; snapshot unchanged when the draft changes;
viewer cannot publish; conversation pinned to v1 still runs v1 after v2 is published; diff of identical graphs is
empty; a graph that fails validation cannot be published.

**Done when.** Publish v1, change the model, publish v2, see the diff; an older conversation still answers with v1.

---

### Task 3: Better search and pasted text (Member 3)

**Goal.** Vector search misses exact strings (order IDs, course codes, names). Add keyword search, merge both
rankings, and let users paste text as a source.

**Database (`m0005_keyword_search.py`).**

```sql
ALTER TABLE chunks ADD COLUMN tsv tsvector
    GENERATED ALWAYS AS (to_tsvector('simple', coalesce(file_name, '') || ' ' || content)) STORED;
CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);
```

Use the `simple` configuration (no English stemming), so Telugu, Hindi and codes like `ORD-1001` match as typed.

**Backend.**

- `rag/store.py`: new `keyword_search(query, source_ids, k, scope)` using `websearch_to_tsquery('simple', q)` and
  `ts_rank_cd`, same scope and source filter as `search`.
- `rag/retrieve.py`: hybrid retrieval. Run both searches (k = 10 each), merge with Reciprocal Rank Fusion
  (`score = Σ 1 / (60 + rank)`), keep the top `RAG_TOP_K`. A keyword-only hit must still pass a relevance rule:
  keep it if it contains an exact token from the question of length ≥ 4 or with a digit (IDs), otherwise it needs
  the usual similarity threshold. This keeps "I don't know" honest.
- `store.Chunk` gets `found_by: str = "vector"` (`"vector"`, `"keyword"`, `"both"`). Task 1 owns `agent.py`; add
  only `"found_by": c.found_by` to the candidates dict there.
- Settings (end of `config.py`): `RAG_HYBRID=true`, `RAG_RRF_K=60`. With `RAG_HYBRID=false` behaviour is exactly
  today's (tests prove it).
- Pasted text: `POST /projects/{pid}/sources/text` with `{title, text}` (contribute, max 200 KB). `kind` `text`
  already exists in the `sources` table; reuse the Markdown ingestion path in `knowledge.py`.

**UI.** Knowledge page: "Paste text" button → dialog with title and a large text box. Run details (AnswerCard
sources panel): a small tag "keyword", "meaning" or "both" next to each source.

**Steps.** (h1–4) migration + `keyword_search` with tests → (h4–10) RRF merge + relevance rule + tests →
(h10–14) paste text endpoint → (h14–20) UI → (h20–22) measure: run `scripts/eval_languages.py` before and after,
write the numbers in the PR.

**Tests (`tests/test_hybrid_search_db.py`).** An exact ID found by keyword when vector misses it; RRF order;
unconnected sources never returned; hybrid off equals old results; pasted text answers a question with a citation.

**Done when.** A question naming an exact code that appears once in a long document is answered with a citation
(and was "I don't know" before); a pasted note can be asked about.

---

### Task 4: More tools (Member 4)

**Goal.** More blocks in the Tools part of the palette: Date and time, Web request, and your own MCP server.

**Date and time (`tools/datetime_tool.py`, node type `tool_datetime`).** Tools: `now(timezone="Asia/Kolkata")`
and `date_math(date, add_days)`, `weekday(date)`. Pure Python, read-only, works offline.

**Web request (`tools/http_tool.py`, node type `tool_http`).**

- Config: `allowed_domains` (required, list), `allow_post` (default false).
- Tool `http_get(url)`; and `http_post(url, json)` only when `allow_post`, marked `read_only: False` so it needs
  approval (C2 shape; task 1's loop handles approval).
- Safety: reuse `rag/fetch.py` `check_url` (blocks private and internal addresses); the host must be in
  `allowed_domains`; https only; 5 s timeout; 200 KB response cap; JSON pretty-printed, HTML reduced to text;
  no cookies; redirects re-checked.
- Local only mode: not offered (it would send data out); `describe` returns `error` explaining why.

**Your own MCP server (extend `tool_mcp`).**

- Today `mcp_client.MCP_SERVERS` is a fixed list (`orders-db`). Add project-level MCP servers stored in a table
  (`m0008_mcp_servers.py`: `id, project_id, name, url, headers_secret BYTEA, enabled, tools_cache JSONB,
  created_by, created_at`). Headers (API keys) encrypted with C5.
- Routes `routes/mcp_servers.py`: list, add (test by listing tools first), enable/disable, refresh tools, delete;
  manage rights to add and delete. HTTP transport only (no stdio: no sandbox in 48 hours). URL checked with
  `check_url`, so the app's own containers cannot be targeted.
- Block config: `server_ref` (id) instead of `server` name; per-tool on/off list `tools_enabled`. Keep
  `server: "orders-db"` working for old agents.
- Validation (`validate.py`): `tool_http` needs `allowed_domains`; `tool_mcp` with `server_ref` must belong to
  the project (like `check_connections`).
- Audit: `mcp.server_added` (C1).

**UI.** Palette: "Date and time", "Web request". ConfigPanel sections: allowed domains (chips), "Allow POST
(needs approval)" switch; MCP block: server picker, tool list with switches. Knowledge page (or Settings) gets an
"MCP servers" card to add servers.

**Steps.** (h1–4) date tool end to end (backend, palette, test) → (h4–10) HTTP tool + safety tests → (h10–18)
MCP servers table, routes and client changes → (h18–22) UI → (h22) hand C2 confirmation to member 1.

**Tests (`tests/test_more_tools.py`).** Date math across month ends; HTTP blocks `localhost`, `db`, private IPs,
non-allowed domains, redirects to blocked hosts; POST needs approval; MCP URL to an internal host refused;
headers never returned by the list endpoint; old `server: "orders-db"` agents still work.

**Done when.** "What day is it 10 days from today?" uses the date tool; an agent reads an allowed public JSON API
(for example a public holidays API); a second MCP server is added from the UI and one of its tools is used.

---

### Task 5: Sign in with GitHub and Google, private repos (Member 5)

**Before hour 0 (blocking).** One person registers the two OAuth apps and puts four values in their own `.env`
(never in git): `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`.
Callback URLs: `http://localhost:3000/api/auth/github/callback` and `http://localhost:3000/api/auth/google/callback`.
Google: consent screen in Testing mode with the team's Gmail addresses as test users. Each member who wants to
test OAuth needs the same four values in their own `.env`; share them privately, not in the repo or a chat log.

**Database (`m0006_oauth.py`).**

```sql
CREATE TABLE oauth_accounts (
    id            SERIAL PRIMARY KEY,
    user_id       INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider      TEXT NOT NULL CHECK (provider IN ('github', 'google')),
    provider_uid  TEXT NOT NULL,
    email         TEXT,
    token_secret  BYTEA,          -- encrypted (C5); GitHub only, for private repos
    scopes        TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (provider, provider_uid)
);
CREATE TABLE oauth_states (
    state_hash   TEXT PRIMARY KEY,
    provider     TEXT NOT NULL,
    link_user_id INT REFERENCES users(id) ON DELETE CASCADE,  -- set when linking from Settings
    expires_at   TIMESTAMPTZ NOT NULL
);
```

Note: `users_active_has_login` requires `password_hash` for active users. Give OAuth-only users an argon2 hash of a
random 32-byte secret nobody knows; "Set a password" in Settings replaces it later.

**Flow (`routes/oauth.py`).**

1. `GET /auth/{provider}/start?link=0|1` → create a random `state` (store its hash, 10 minutes), redirect to the
   provider. GitHub scopes: `read:user user:email` plus `repo` only when the user ticks "Allow private repos".
   Google scopes: `openid email profile`.
2. `GET /auth/{provider}/callback?code&state` → check and delete the state (one use); exchange the code
   server-side; read the profile and **verified** emails (GitHub `/user/emails` `verified: true`; Google
   `email_verified`).
3. Find the user: by `(provider, provider_uid)`; else by verified email (link it); else create a user with the
   personal workspace (C6). If `link_user_id` is set, link to that signed-in user instead.
4. `create_session` + `set_session_cookie` (imported from `app.auth`), redirect to `/#/app/overview`.
5. Never put tokens or emails in URLs; errors redirect to `/#/login?error=<short code>`.

Rate-limit the callback with the existing failed-login limiter. Audit `auth.oauth_linked`.

**Private repos.** `GET /me/github/repos` lists the user's repos (name, private, updated) using their decrypted
token. `rag/repo.py` `download(url, token=None)` uses the user's token when given (owned by task 3; this is the one
allowed change). Adding a repo source as that user passes their token; the token is never stored on the source.

**UI.** Sign-in and register pages: "Continue with GitHub" and "Continue with Google" buttons (plain links to
`/api/auth/{provider}/start`). Settings: "Connected accounts" with Link and Unlink (unlink refused if it is the
only way to sign in). Knowledge: "Pick from my GitHub repos" list when GitHub is linked with the `repo` scope.

**Steps.** (h0–2) OAuth apps and keys → (h2–8) migration, state handling, GitHub flow → (h8–12) Google flow +
linking rules → (h12–18) private repo list and indexing → (h18–24) UI → (h24–32) tests and fixes.

**Tests (`tests/test_oauth_db.py`, with the provider HTTP calls faked).** State reused or expired is refused;
unverified email never links; existing email links instead of duplicating; new user gets a workspace; token stored
encrypted and never in any response; unlinking the last sign-in method refused; callback errors do not leak details.

**Done when.** A new person signs in with Google; another signs in with GitHub, ticks private repos, picks one of
their private repositories and asks a question that is answered from it with a citation.

**If OAuth keys are not ready by hour 2:** build and test everything with the faked provider; demo with recorded
screenshots, and say so honestly.

---

### Task 6: Audit log and API tokens (Member 6)

**Goal.** Owners and admins can see who changed what. A saved agent can be called from outside the app with a
token.

**Database (`m0007_audit_tokens.py`, merged by hour 4).**

```sql
CREATE TABLE audit_log (
    id          BIGSERIAL PRIMARY KEY,
    org_id      INT REFERENCES organizations(id) ON DELETE CASCADE,
    project_id  INT REFERENCES projects(id) ON DELETE SET NULL,
    user_id     INT REFERENCES users(id) ON DELETE SET NULL,
    action      TEXT NOT NULL,
    target      TEXT NOT NULL,          -- e.g. "database:3", "approval:ab12", "member:7"
    detail      JSONB NOT NULL DEFAULT '{}',
    ip          TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX audit_org_time_idx ON audit_log (org_id, created_at DESC);
CREATE TABLE api_tokens (
    id          SERIAL PRIMARY KEY,
    org_id      INT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    project_id  INT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    prefix      TEXT NOT NULL,          -- first 8 characters, shown in the list
    token_hash  TEXT NOT NULL UNIQUE,   -- sha256 of the full token
    created_by  INT REFERENCES users(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at TIMESTAMPTZ,
    expires_at  TIMESTAMPTZ,
    revoked_at  TIMESTAMPTZ
);
```

**Audit.** `audit.record` (C1) plus calls in the routes nobody else owns: database connections
(`routes/databases.py`), members and roles (`routes/orgs.py`, `routes/projects.py`), spend limits
(`routes/projects.py`), approvals (one line in `routes/pipeline.py` `POST /approvals/{id}`).
`GET /orgs/{org_id}/audit?action=&user_id=&from=&to=&limit=&before=` for owners and admins only, newest first,
paged. Never store secrets in `detail` (test it: add a database with a password, check the row).

**API tokens.**

- `routes/tokens.py`: create (manage rights on the project; returns the token **once**, format
  `bat_<32 random url-safe chars>`), list (prefix, name, dates, never the token), revoke.
- `api_tokens.py`: `user_for_token(header) -> TokenAccess(org_id, project_id, created_by)`; constant-time hash
  compare; refuses revoked or expired tokens; updates `last_used_at`.
- `routes/public_api.py`: `POST /v1/agents/{graph_id}/ask` with `Authorization: Bearer bat_...`, body
  `{question, language?, model?}`. The agent must be in the token's project. Runs the agent with
  `versions.graph_for_run` (C4; until task 2 merges, the saved graph) and `stream=false`. No approvals possible
  (no person is watching): write tools are refused, with a clear message. Usage and spend limits are recorded
  against the token's project and its creator. Returns `{answer, citations, model, cost_inr}`.
- Rate limit per token: 30 requests a minute (simple in-memory window, like the login limiter).
- No CSRF on `/v1/*` (no cookies are used there); cookies are ignored on that path.

**UI.** New `web/src/Audit.jsx` page (nav "Audit log", owners and admins): table with time, who, action, target,
details; filters by action and person. Settings: "API tokens" section per project: create (shows the token once
with a Copy button and a warning), list, revoke. Include a ready `curl` example in the dialog.

**Steps.** (h1–4) migration + `audit.record` + tests → **merge (Sync 1)** → (h4–10) audit calls + audit endpoint →
(h10–16) tokens + public API + tests → (h16–22) UI → (h22–32) help others add their audit calls.

**Tests (`tests/test_audit_tokens_db.py`).** Audit rows for each action; members cannot read the audit log;
another org's log is invisible; no secret in any row; token shown once and stored only hashed; revoked and expired
tokens refused; a token cannot reach an agent in another project; write tools refused through the API; rate limit.

**Done when.** Approving a write appears in the Audit page; `curl` with a token gets a cited answer from an agent;
a revoked token is refused.

---

## Part E. Integration test checklist (hours 34–40)

Run on `main` after `setup.cmd` on a **second laptop** (a fresh clone), not only the integration laptop.

1. Fresh setup with `setup.cmd` completes; demo setup creates the demo data; all old features still work:
   Generate, cited answers, Telugu/Hindi (script and romanized), approvals, spend limits, Stop, databases.
2. Multi-step: the done-when question of task 1 on the clinic agent; Local only switches to the fixed route.
3. Versions: publish, diff, pinned conversation; the public API answers with the published version.
4. Search: exact code question; pasted text.
5. Tools: date, allowed web request, blocked internal address, own MCP server.
6. OAuth: Google sign-in, GitHub sign-in, private repo answer.
7. Audit: database added, approval decided, token created and revoked all appear.
8. `scripts\test-all.ps1` passes. No error in `docker compose logs api` during the run.
9. Light and dark theme, phone width, on the new screens.

---

## Part F. Demo script (8 minutes)

1. (1 min) The problem: offices answer the same questions from PDFs and records all day.
2. (1 min) Generate an agent from one sentence; publish it as v1.
3. (2 min) A romanized Telugu question that needs the database, the refund policy and a sum: show the three steps
   and the citations.
4. (1 min) A write: cancel an appointment, approval card, Approve; then show it in the Audit log.
5. (1 min) Sign in with GitHub and answer from a private repo.
6. (1 min) The same agent from outside the app with an API token (`curl`).
7. (1 min) Cost: free models, fallback, Local only, spend limits; what comes next (the PRD).

Rehearse twice with a timer. Keep a backup video recorded at hour 42 in case the venue internet fails.

---

## Part G. Risks and fallbacks

| Risk | Fallback |
|---|---|
| Groq or Gemini quota runs out | Second Groq key in `.env`; fallback chain; Local only for the demo of offline mode |
| Venue internet weak | Everything is cached by `setup.cmd`; commit locally, push when online; backup video |
| OAuth keys missing | Task 5 demo from faked-provider tests and screenshots |
| Multi-step loop unstable | Ship `mode: "fixed"` as default; show the loop on one rehearsed question |
| Merge breaks `main` | Revert the merge commit immediately; fix on the branch |
| A member is stuck for 2 hours | Say so at the next sync; their review partner pairs with them |
| Someone commits a key | Remove it, **rotate the key at the provider at once**, then push |
