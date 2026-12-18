# Hackathon tasks: six people, six tasks

This is the short brief. The full design of each task (tables, endpoints, steps, tests, timeline and the
contracts between tasks) is in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

Each task is independent: its own branch, mostly its own files, and its own database migration number, so the six
branches merge without fighting each other. Every task ends with a short demo that works in the running app.

## Rules for everyone

1. **Set up once:** double-click `setup.cmd` (see the README). Sign in with the demo account.
2. **Branch:** `git switch -c task-<n>-<short-name>` from the latest `main`. Never commit to `main` directly.
3. **Migration number:** only use the number given for your task (`api/app/migrations/m000N_<name>.py`).
4. **Shared files:** in `api/app/main.py` add only your `include_router` line; in `web/src/styles.css` add your
   styles at the **end** under a comment with your task name; in `web/src/App.jsx` add only your menu entry or route.
5. **Tests:** add tests for your work under `tests/`, and run `scripts\test-all.ps1` before you push. All must pass.
6. **Never commit** `.env`, `.env.demo-account`, API keys or passwords.
7. **Merge order** at the end: 1, 3, 4, 2, 6, 5 (the riskiest merges last). Rebase on `main` before opening a pull request.

---

## Task 1: Multi-step agent (PRD FR-8, FR-14, FR-23)

**Goal:** the agent decides step by step instead of a fixed route: search documents, then query the database,
then calculate, then answer, up to a limit of steps, with each step shown live on the canvas.

- **Files:** `api/app/pipeline/stages/agent.py`, `api/app/pipeline/stages/router.py`, `api/app/tools/planner.py`,
  `web/src/canvas/RunConsole.jsx`.
- **Keep:** citations, the claim check, approvals before writes, spend limits. The current fixed router stays as the
  fallback for the small local model.
- **Agent setting:** "Max steps" (default 4) on the Agent block.
- **Migration:** none.
- **Done when:** "Which lab tests are waiting for a sample, and what refund would each get if cancelled?" answers with
  a database step, a document search step and a calculator step, all cited, in the Clinic front desk agent.

## Task 2: Versions: publish, history and diff (PRD FR-16, FR-17, FR-7d)

**Goal:** an agent can be published as a fixed version; conversations stay on the version they started with.

- **Files:** `api/app/routes/graphs.py` (or a new `routes/versions.py`), `web/src/canvas/Builder.jsx`, a new
  `web/src/canvas/Versions.jsx`.
- **Build:** a Publish button with a change note; a version list; "view compiled JSON"; a diff between two versions
  (blocks added, removed and changed); Chat uses the latest published version.
- **Migration:** `m0004`.
- **Done when:** publish v1, change the model, publish v2, see the diff, and an old conversation still runs on v1.

## Task 3: Better search and pasted text (PRD FR-19, FR-22, FR-10)

**Goal:** find exact words that vector search misses (order IDs, course codes, names).

- **Files:** `api/app/rag/` (retrieval), `api/app/knowledge.py`, `api/app/routes/sources.py`, `web/src/Knowledge.jsx`.
- **Build:** Postgres full-text search next to the vector search, merged with Reciprocal Rank Fusion; a "Paste text"
  source on the Knowledge page; show which search found each chunk in the run details.
- **Migration:** `m0005` (full-text column and index on chunks).
- **Done when:** a question naming an exact code from a document finds it when vector search alone did not, and a
  pasted note can be asked about.

## Task 4: More tools (PRD FR-30, FR-13)

**Goal:** the Tools section of the palette grows.

- **Files:** `api/app/tools/` (new `datetime_tool.py`, `http_tool.py`), `api/app/tools/runner.py`,
  `api/app/pipeline/graph.py`, `web/src/canvas/graphModel.js`, `web/src/canvas/ConfigPanel.jsx`.
- **Build:** a Date and time tool (Indian time zone); an HTTP request tool with allowed domains, private and internal
  addresses refused, GET only unless approval; adding your own MCP server address from the UI (HTTP), with its tools
  listed and a per-tool on/off switch.
- **Migration:** none (store MCP servers in the block's settings), or `m0007` if you need a table.
- **Done when:** "What day is it in 10 days?" uses the date tool; an agent calls an allowed public API; a second MCP
  server can be added and used.

## Task 5: Sign in with GitHub and Google, private repos

**Goal:** sign in with one click; a GitHub sign-in can also index the user's private repositories.

- **Files:** `api/app/routes/auth.py` (or a new `routes/oauth.py`), `api/app/auth.py`, `web/src/AuthPages.jsx`,
  `web/src/Knowledge.jsx` (only a "Pick from my GitHub repos" list), `.env.example`.
- **Needs first:** a GitHub OAuth app and a Google OAuth client (callback URLs
  `http://localhost:3000/api/auth/github/callback` and `http://localhost:3000/api/auth/google/callback`), with the
  four keys in `.env`.
- **Build:** the OAuth flow with a state check; link to an existing account by verified email; store the GitHub token
  encrypted (reuse `api/app/databases.py` `encrypt`); a repo picker that indexes a private repo.
- **Migration:** `m0006`.
- **Done when:** a new person signs in with Google; another signs in with GitHub and indexes one of their private repos.

## Task 6: Audit log and API tokens (PRD FR-4, FR-5)

**Goal:** admins can see who changed what, and an agent can be called from outside the app.

- **Files:** a new `api/app/audit.py`, a new `api/app/routes/tokens.py`, small calls in the routes that change things,
  a new `web/src/Audit.jsx` page, `web/src/Settings.jsx` (tokens section).
- **Build:** audit rows for database connections added, changed or deleted, approvals decided, members and roles
  changed, spend limits changed; an Audit page for owners and admins with filters; API tokens (shown once, stored
  hashed, revocable) that can run a saved agent with `Authorization: Bearer ...`.
- **Migration:** `m0007` (if task 4 needs a table, task 4 uses `m0008`).
- **Done when:** approving a write shows up in the Audit page; a `curl` call with a token gets an answer from an
  agent, and a revoked token is refused.
