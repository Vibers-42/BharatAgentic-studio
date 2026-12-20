# BharatAgent Studio

**Build your own AI assistant over your own documents and tools, in English, Telugu or Hindi, on free models.**

> **This repository is the hackathon prototype.** The full product it leads to is specified in
> [docs/final-product/PRD.md](docs/final-product/PRD.md) (product requirements) and
> [docs/final-product/README.md](docs/final-product/README.md) (the final product's README). This page shows what
> the prototype already does and what is left for the final product.

Built for **AI for Bharat**: colleges, clinics and small offices that want an assistant over their own files,
with control over privacy and spending.

![The builder after a run: the calculator and the PDF were cited](docs/screenshots/builder-run-answer.png)

## Prototype and final product

| | Prototype (this repository) | Final product ([PRD](docs/final-product/PRD.md)) |
|---|---|---|
| Goal | Prove the core idea end to end: build an agent, connect knowledge, ask, get a cited answer, with safety and cost control | A complete, self-hostable platform for dynamic agentic assistants |
| Coverage | About 60% of the 48 functional requirements of the PRD | All of them |
| Models | Free only: Groq (GPT-OSS 120B), Gemini Flash, local Qwen through Ollama | As specified in the PRD |
| Status | Runs today with one command (`docker compose up`) | Planned; see [What is left](#what-is-left-for-the-final-product) |

## Main features of the prototype

1. **Describe it, get an agent.** One sentence ("Answer patient questions about our refund policy in Telugu")
   becomes a validated agent on the canvas in about 2 seconds: sources, tools, language, guardrails, role and
   example questions. It reuses documents already in the project.
2. **Visual agent builder.** Input → Guardrails → Router → Agent → Output; drag in PDFs, docs links, GitHub
   repos, a calculator or an MCP tool and draw a line to the Agent. Every block lights up live while it runs.
3. **Answers only from your knowledge, with citations.** PDF, Word, Excel, CSV, Markdown, text, docs pages and
   GitHub repos. Every sentence must cite its source, and sentences the source does not support are removed.
4. **Indian languages.** English, Telugu and Hindi, in their own script or typed in English letters
   ("refund enta vastundi?", "refund kitna milega?"), answered the same way.
5. **Free models that do not stall.** Groq ↔ Gemini → local Qwen: if one model fails or runs out of free quota,
   the next answers, and the answer says so. **Local only** keeps every question and document on the computer.
6. **Tools with human approval.** A calculator and an orders system (MCP). An action that changes data, such as
   cancelling an order, waits for the user to click **Approve**; Deny or no answer changes nothing.
7. **Cost control.** Tokens and estimated cost in rupees on every answer, a usage dashboard, and spend limits per
   project and per conversation (warning at 80%, stop at 100%).
8. **Teams.** Accounts, company workspaces, roles, invitations, shared projects and private conversations, with
   every request checked on the server.
9. **The model can plan the steps.** Set the Router to *The model plans the steps*: the model writes its own
   searches (in English, even for a Telugu question), splits a question with several parts, calls the calculator
   with the numbers it found, and stops when it can answer, at most 4 steps. Each step is shown under the answer
   ("How the agent worked"), and the answer still has to cite the documents.

| Generate an agent | Approval before an action | Spend limit |
|---|---|---|
| ![Generated clinic agent](docs/screenshots/new-generate-agent.jpg) | ![Approval card](docs/screenshots/new-approval-card.jpg) | ![Spend limit reached](docs/screenshots/new-spend-limit.jpg) |
| **Telugu in English letters** | **Hindi agent, cited** | **Denied action** |
| ![Romanized Telugu answer](docs/screenshots/new-romanized-telugu.jpg) | ![Hindi hostel agent](docs/screenshots/new-hindi-agent-chat.jpg) | ![Denied action](docs/screenshots/new-approval-denied.jpg) |

## What is left for the final product

The main pieces of the [PRD](docs/final-product/PRD.md) that the prototype does not have yet:

- **Retrieval**: contextual retrieval (a short summary before each chunk), a learned (cross-encoder) reranker and
  object storage for files. Done: hybrid search, a local reranking step, background indexing, HTML files and pasted text.
- **Databases**: approved table changes (DDL) and approved MongoDB writes. Done: SQLite, PostgreSQL and MySQL with a
  SQL guard and approved writes, read-only MongoDB.
- **Tools and MCP**: MCP servers run on this machine (stdio, sandboxed) or over SSE, and choosing which of a
  server's tools are allowed. Done: calculator, date & time, web, HTTP API blocks, MCP servers over HTTP, and an
  approval rule per tool block.
- **Builder**: a side-by-side preview chat, a "view compiled config" button, a visual diff between versions and a
  different model per role. Done: duplicate and archive agents, versions with rollback, a planning agent with
  subagents.
- **Spend and monitoring**: a spend dashboard with an 80% warning, tracing export (OpenTelemetry), HTTPS and ARM
  images for a hosted deployment. Done: spend limits, personal API tokens, backup and restore scripts, evaluation
  with run-to-run comparison, a running summary for long chats.

## Phase 2 (hackathon) requirements

| Requirement | What is in the app | Evidence |
|---|---|---|
| **R1** Agent builder and deployment | One sentence → validated five-block pipeline on the canvas; PDF/DOCX upload (50 pages ready in about 1 minute); share link and website widget; version history, compare and rollback | `tests/test_share*.py`, `tests/test_versions*.py`, `tests/test_e2e_main_flow_db.py` |
| **R2** Grounded multilingual answers with evaluation | Every sentence cites its passage; unsupported sentences removed; questions outside the documents refused; Evaluation page generates a test set and reports accuracy, faithfulness, refusals and Telugu → English retrieval | Evaluation page (accuracy 100%, faithfulness 1.00, refused 4/4, Telugu 15/15 on the clinic handbook), `tests/test_evals*.py` |
| **R3** Guardrails and usage analytics | Phone, Aadhaar, email and PAN masked before the model and in logs; prompt injection blocked in English, Telugu and Hindi (10/10 attacks, 0/10 false alarms); Analytics page with unanswered questions; 30 questions a minute per share link | `tests/test_guardrails_r3.py`, `tests/data/injection_attacks.json`, `tests/test_analytics_db.py` |
| **R4** Roles and protection of documents | Admin, Builder and End user; every action checked on the server (403); rate limits (429); input validation; safe errors; argon2 password hashes; secrets only in `.env`; Audit log page for admins | [docs/ROLES.md](docs/ROLES.md), `tests/test_roles_r4_db.py` |
| **R5** Telugu, Hindi and small phones | Every main screen in English, తెలుగు and हिन्दी with a switch; answers read aloud (te-IN, hi-IN, en-IN); no sideways scrolling at 360 px; 5-step tour, replayable from Settings | [Lighthouse accessibility 100](docs/results/lighthouse/README.md), `web/src/i18n/i18n.test.js` |
| **NFR** Speed, tests, setup | Answers in about 1 second (95th percentile 1.3 s, target 5 s); 667 api + 97 web tests, backend coverage 86%; one end-to-end test of the main flow; one-command setup | [docs/results/performance.md](docs/results/performance.md), [docs/results/coverage.txt](docs/results/coverage.txt) |

## Architecture

```mermaid
flowchart LR
  user["Browser or phone<br/>(builder, end user, admin)"] --> web
  visitor["Visitor with a share link<br/>or website widget"] --> web
  subgraph docker["docker compose up (one laptop or server)"]
    web["web: React + React Flow<br/>served by nginx :3000"] -->|/api| api
    api["api: FastAPI :8000<br/>auth, roles, rate limits, audit,<br/>versions, share links, evaluation, analytics"] --> pipe
    subgraph pipe["Agent pipeline (every question)"]
      direction LR
      i["Input<br/>language"] --> g["Guardrails<br/>mask PII, block injection"] --> r["Router<br/>rules, or the model plans"] --> a["Agent<br/>search + tools + SQL + model"] --> o["Output<br/>check citations"]
    end
    api --> db[("db: Postgres 16 + pgvector<br/>users, projects, agents, versions,<br/>chunks + vectors, analytics, audit")]
    a --> ollama["ollama<br/>bge-m3 embeddings, local Qwen"]
    a --> mcp["mcp-runner<br/>orders tool (approval for writes)"]
  end
  a -->|"free tier, with fallback"| cloud["Groq GPT-OSS 120B<br/>Gemini 2.5 Flash"]
  a -->|"read-only by default,<br/>writes need Approve"| extdb[("Your databases<br/>SQLite, PostgreSQL, MySQL")]
  api -->|"sign in, private repos"| oauth["GitHub / Google"]
  api -->|"download"| repos["Docs pages,<br/>GitHub repositories"]
```

A question goes through the five stages: the input stage detects the language (including Telugu and Hindi in
English letters), guardrails hide personal data and stop prompt injection before any model sees the question,
the router decides whether to search the documents or use a tool, the agent searches pgvector with multilingual
bge-m3 embeddings and asks the model (Groq first, then Gemini, then local Qwen), and the output stage keeps only
sentences their cited passage supports (or answers only the part the documents cover). Details, including how
each Phase-2 feature works: [docs/TECHNICAL_DETAILS.md](docs/TECHNICAL_DETAILS.md#phase-2-hackathon-additions).

## Run it (Windows)

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and start it once.
2. Get the code: `git clone https://github.com/Vibers-42/BharatAgentic-studio.git`
3. Open the folder and **double-click `setup.cmd`**.

The setup asks for two free API keys, [Groq](https://console.groq.com/keys) and
[Gemini](https://aistudio.google.com/apikey); press Enter to skip either. It then creates `.env` with a random
database password, builds and starts the app, downloads the embedding model, offers a small local model (about
2 GB), and offers a demo account with documents, a clinic database and four agents. When it finishes it opens
http://localhost:3000. The first run downloads a few GB; running it again is safe and takes seconds.

The demo account's email is printed at the end; its password is in `.env.demo-account`. Without the demo, click
**Get started** to create your own account.

| Task | Command (PowerShell, in this folder) |
|---|---|
| Start again later | start Docker Desktop, then `docker compose up -d` (or run `setup.cmd`) |
| Stop | `docker compose stop` |
| Pull the latest code | `git pull`, then run `setup.cmd` again (it rebuilds) |
| Setup without questions | `powershell -ExecutionPolicy Bypass -File setup.ps1 -Yes` |

If the setup stops on a slow connection, run it again; finished downloads are kept.

### Environment variables

`setup.cmd` writes `.env` for you; [.env.example](.env.example) lists every setting with comments. The main ones:

| Variable | What it is |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Database login (the setup picks a random password) |
| `GROQ_API_KEY`, `GEMINI_API_KEY` | Free API keys; leave empty to use only the local model |
| `GROQ_MODEL`, `GEMINI_MODEL` | Cloud models (defaults: `openai/gpt-oss-120b`, `gemini-2.5-flash`) |
| `OLLAMA_CHAT_MODEL`, `OLLAMA_BACKUP_MODEL`, `OLLAMA_EMBED_MODEL` | Local models (Qwen) and the embedding model (`bge-m3`) |
| `LOCAL_ONLY` | `true` sends no question or document to a cloud model |
| `RATE_ASK_PER_MIN`, `RATE_UPLOAD_PER_MIN`, `RATE_WRITE_PER_MIN` | Per-person limits (defaults 20, 10, 60 a minute) |
| `SESSION_HOURS`, `COOKIE_SECURE`, `INVITATION_DAYS` | Sign-in length, HTTPS-only cookie, invitation validity |
| `GITHUB_TOKEN` | Optional, a server-wide token for higher GitHub download limits |
| `PUBLIC_URL`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional, sign in with GitHub / Google (below) |

Never commit `.env`; it is git-ignored.

### Sign in with GitHub and Google (optional)

How it works in the code, what each message means and how to check it: [docs/explain/sign-in-github-google.md](docs/explain/sign-in-github-google.md).

The sign-in page shows "Continue with GitHub / Google" only for a provider whose two values are set in `.env`.

1. **GitHub:** github.com → Settings → Developer settings → OAuth Apps → New OAuth App. Homepage URL
   `http://localhost:3000`; callback URL `http://localhost:3000/api/auth/oauth/github/callback`. Copy the client ID,
   generate a client secret, and put both in `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`.
2. **Google:** console.cloud.google.com → APIs & Services → Credentials → Create credentials → OAuth client ID →
   Web application. Authorised redirect URI `http://localhost:3000/api/auth/oauth/google/callback`. Put the values in
   `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` (the consent screen can stay in "Testing" with your team as test users).
3. Restart the api: `docker compose up -d api`.

If the app runs at another address, set `PUBLIC_URL` to it and use that address in both callback URLs.

How it behaves: a new person gets an account and a personal workspace; an existing account is linked only when the
provider says the email is verified. Signing in asks GitHub only for the profile and email. **Private repositories:**
in Settings → Connected accounts, "Allow private repositories" asks GitHub for repository access; Knowledge then reads
the private repositories that person can open (the token is stored encrypted and never shown).

### Use the api from a program (API tokens)

In **Settings > API tokens**, create a token (shown once; it expires after 30, 90 or 365 days, or never). A program
sends it as a Bearer token and acts as you, with your roles; it needs no CSRF token. A token cannot create or revoke
tokens, change your password, sign out or unlink accounts, and revoking it stops it at once. Only a SHA-256 digest is
stored, and creating or revoking one is in the audit log.

```powershell
$h = @{ Authorization = "Bearer ba_..." }
Invoke-RestMethod http://localhost:3000/api/projects?org_id=6 -Headers $h
Invoke-RestMethod -Method Post "http://localhost:3000/api/pipeline/run?stream=false" -Headers $h -ContentType "application/json" `
  -Body '{"question": "How much does a CT scan cost?", "graph_id": 5, "project_id": 8}'
```

The answer is the `result` event in the returned `events` list.

### Back up and restore

`scripts\backup.ps1` saves everything the app stores into `backups\<date-time>\`: the database (accounts, agents,
chats, the search index, the audit log) and the uploaded files, including the key that encrypts saved database
passwords and GitHub tokens. Keep backups private, and keep a copy of `.env` with them: a restore on another machine
needs the same `.env`. `backups\` is never committed.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 -From backups\2026-12-20_10-00-00
```

A restore **replaces all current data** with the backup's. It asks you to type `RESTORE` first and makes a safety
backup of the current state in `backups\before-restore\` before changing anything. After a restore the app applies
any newer database migrations on its own when it starts, so a backup from an older version still works.

### Tests and checks

| Check | Command (PowerShell, app running) | Result |
|---|---|---|
| Every test, with backend coverage | `powershell -ExecutionPolicy Bypass -File scripts\test-all.ps1` | 667 api + 97 web tests; coverage report in `docs/results/coverage.txt` (fails under 60%) |
| End-to-end main flow | included above: `tests/test_e2e_main_flow_db.py` | company → roles → upload → generate agent → publish → cited answer → share link → blocked attack → analytics → audit log |
| Answer speed | `python scripts\perf.py` (uses about 12 free Groq requests) | `docs/results/performance.md` |
| Accessibility at 360 px | see [docs/results/lighthouse](docs/results/lighthouse/README.md) | Lighthouse 100 |

The tests never call Groq or Gemini (keys are blanked and models are faked) and use a separate `bharat_test`
database, so they cost nothing and never touch your data.

## Learn more

- [docs/TECHNICAL_DETAILS.md](docs/TECHNICAL_DETAILS.md): how every part works, the API, models, tests and backups
- [docs/DEMO.md](docs/DEMO.md): a step-by-step demo
- [docs/final-product/PRD.md](docs/final-product/PRD.md) and [docs/final-product/README.md](docs/final-product/README.md): the final product
- [PHASES.md](PHASES.md): how the prototype was built, phase by phase

Costs shown are estimates from a price table, not a bill. The clinic orders and sample documents are fictional.
