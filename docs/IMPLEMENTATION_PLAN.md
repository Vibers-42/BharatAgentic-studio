# Implementation plan: Phase 2 (48-hour hackathon)

**Phase-2 goal:** BharatAgent Studio produces *trustworthy* assistants: grounded multilingual RAG with citations,
guardrails and evaluation built in. Scored on R1–R5 and NFR (42 points), checked at four Mentor Connects.

All six members work **at the same time from the first hour**. No task waits for another: each task has its own
files, its own database migration and its own screen, and the few places where tasks touch are handled at merge
time by the integration lead (Part A4), never by waiting.

| Member | Task | Requirement | Points | Must work by | Branch | Migration |
|---|---|---|---|---|---|---|
| Member 1 (lead) | Share link, embed widget, per-link rate limit; NFR | R1, R3, NFR | 10 + 4 | MC-2 | `task-1-share` | `m0004` |
| Member 2 | Version history and rollback | R1 | (R1) | MC-2 | `task-2-versions` | `m0005` |
| Member 3 | Evaluation: generated test set, scores, dashboard | R2 | 9 | MC-2 | `task-3-eval` | `m0006` |
| Member 4 | Guardrails: PII masking, injection blocking; analytics | R3 | 7 | MC-3 | `task-4-guardrails` | `m0007` |
| Member 5 | Roles, rate limits, safe errors, audit log | R4 | 7 | MC-3 | `task-5-access` | `m0008` |
| Member 6 | Telugu/Hindi UI, read aloud, mobile, onboarding | R5 | 5 | MC-4 | `task-6-languages` | none |

**Mentor Connects (the real deadlines):**

| When | Session | What is checked | We must show |
|---|---|---|---|
| 18 Dec, 10:00 PM | MC-1 | Understanding, design, task plan | This plan; each member explains their design in 1 minute |
| 19 Dec, 11:00 AM | MC-2 | R1 and R2 | Tasks 1, 2, 3 merged and working |
| 19 Dec, 9:00 PM | MC-3 | R3 and R4 working; R1, R2 complete | Tasks 4, 5 merged and working |
| 20 Dec, 11:00 AM | MC-4 | Final demo of everything | Task 6, NFR, video, tag `phase2-final` |

**Rules from the organisers:** free tools and free tiers only; no real money or real personal data (use made-up
phone and Aadhaar-like numbers in tests); **at least one commit per member before each Mentor Connect**; no copying
of other projects or templates; **every member must be able to explain the code they present**.

---

## Part A. How six people work at once without conflicts

### A1. Start (everyone, now)

1. `git checkout main`, `git pull`, double-click `setup.cmd`, sign in with the demo account.
2. `git switch -c <your branch>` (table above).
3. Read Part A and your own section of Part B. If you use an AI assistant, tell it to read this file first.
4. Commit at least every 2 hours, and always before a Mentor Connect. Push your branch (`git push -u origin <branch>`)
   so the lead can see progress. Never push to `main` yourself; the lead merges.
5. Before every push: `powershell -ExecutionPolicy Bypass -File scripts\test-all.ps1` must pass.
6. Never commit `.env`, `.env.demo-account`, API keys or passwords.

### A2. Who owns which file

You change freely only the files you own. In shared files you may make only the small change listed.

| File | Owner | Others may |
|---|---|---|
| new `api/app/share.py`, `routes/share.py`, `web/src/ShareChat.jsx`, `web/public/embed.js`, `web/src/canvas/SharePanel.jsx` | 1 | none |
| new `api/app/versions.py`, `routes/versions.py`, `web/src/canvas/Versions.jsx`; `routes/graphs.py`, `routes/conversations.py` | 2 | none |
| new `api/app/evals/` (folder), `routes/evals.py`, `web/src/Evals.jsx` | 3 | none |
| `api/app/pipeline/stages/guardrails.py`, `guardrails_words.py`, new `api/app/pii.py`, `routes/analytics.py`, `web/src/Analytics.jsx` | 4 | none |
| new `api/app/ratelimit.py`, `api/app/audit.py`, `routes/audit.py`, `web/src/Audit.jsx`; `web/src/Members.jsx`, `web/src/Projects.jsx` | 5 | 6: wrap their text in `t()` after MC-3 |
| new `web/src/i18n/` (folder), `web/src/Onboarding.jsx`, `web/src/speak.js`; `Landing.jsx`, `AuthPages.jsx`, `Overview.jsx`, `Settings.jsx`, `Dashboard.jsx`, `Status.jsx` | 6 | none |
| `api/app/routes/pipeline.py` | 2 (graph choice in `/run`) | 4: the lines that save the user message and the outcome |
| `web/src/canvas/Builder.jsx` | 2 | 1: **one line** adding the Share button next to Publish |
| `web/src/Chat.jsx`, `web/src/AnswerCard.jsx` | 6 (after MC-3) | 6 now: one Speak button on the answer |
| `api/app/main.py` | everyone | your own `include_router` line; 5: the middleware and error-handler lines |
| `web/src/App.jsx` | everyone | your own route and nav entry only |
| `api/app/config.py`, `.env.example` | everyone | your settings at the **end**, under a comment with your task name |
| `web/src/styles.css` | everyone | your styles at the **end** under `/* Task n: ... */` |

### A3. Database migrations

New tables and columns go in `api/app/migrations/m000N_<name>.py` with `def upgrade(conn, upload_dir)`; copy
`m0003_db_connections.py` as the template. Numbers are fixed (table above), so branches never collide. Never edit an
older migration or `schema.sql`. Every migration must run on a database that already has demo data.

### A4. Where tasks touch (handled at merge time, nobody waits)

| Touch point | Until the other task is merged | After it is merged (the lead does this) |
|---|---|---|
| Share link should run the **published version** (1 ↔ 2) | Task 1 loads the saved agent in `share.graph_to_run(graph_id)` | Change that one function to call `versions.graph_for_run` |
| **Audit** entries for other tasks' actions (5 ↔ all) | Others write nothing | Task 5 adds `audit.record(...)` calls in the merged routes (share link created, version published or rolled back, eval run) |
| **Translations** of new screens (6 ↔ all) | Write English text as normal | After the i18n helper is on `main` (target: 1 AM), wrap new text in `t("task.key")` and add the keys to **your own** locale file `web/src/i18n/<lang>/<area>.json` |
| **Rate limits** (1 ↔ 5) | Task 1 limits each share link to 30 a minute itself | Task 5's middleware skips `/api/public/` paths so a link is not limited twice |
| **Guardrails on shared links** (4 ↔ 1) | Nothing to do | Shared links run the same pipeline, so masking and injection blocking apply automatically |

### A5. Definition of done (every task)

1. The "done when" checks of your requirement pass in the running app (`docker compose up -d --build api web`).
2. New tests for your code; `scripts\test-all.ps1` passes in full. Aim for at least 60% coverage of your new backend code.
3. Free models only: every model call goes through `app.models.generate` (fallback, cost and spend limits apply).
4. No secret and no real personal data in the diff.
5. You can explain every line you commit. If an AI wrote it, read it and ask it to explain until you can.

---

## Part B. The six tasks

### Task 1: Share link, embed widget, per-link rate limit, and NFR (Member 1, lead) — R1, R3, NFR

**Checks to pass.** R1: "A shareable link and an embed widget are generated." R3: "Each shared link is
rate-limited (e.g., 30 requests per minute)." Also R1's "one sentence creates a pipeline" (exists: Generate) and
"PDF/DOCX up to 50 pages ready in under 2 minutes" (exists; **measure and record it**).

**Database (`m0004_share_links.py`).**

```sql
CREATE TABLE share_links (
    id          SERIAL PRIMARY KEY,
    graph_id    INT NOT NULL REFERENCES graphs(id) ON DELETE CASCADE,
    slug        TEXT NOT NULL UNIQUE,        -- 22 random url-safe characters
    rate_per_min INT NOT NULL DEFAULT 30 CHECK (rate_per_min BETWEEN 1 AND 300),
    created_by  INT REFERENCES users(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at  TIMESTAMPTZ
);
```

**API.**

| Method | Path | Who | Does |
|---|---|---|---|
| POST | `/graphs/{id}/share` | edit rights | Create (or return the existing) link; returns `url` and the embed snippet |
| GET | `/graphs/{id}/share` | view | Current link, if any |
| DELETE | `/share/{link_id}` | edit rights | Revoke |
| GET | `/public/share/{slug}` | anyone | Agent name and welcome text only (no config, no sources list) |
| POST | `/public/share/{slug}/ask` | anyone | Run the agent: `{question, language?}` → answer, citations, language. **429** with `Retry-After` past `rate_per_min` (per link, per minute, sliding window) |

- Runs the agent through `run_pipeline` with `stream=false`; tools that change data are refused (no approver on a
  public page). Usage and spend limits count against the agent's project. Model: the agent's own setting.
- Validation: question 1–2000 characters; unknown or revoked slug → 404 with no detail.

**Web.** `canvas/SharePanel.jsx`: "Share" button in the builder (one line in `Builder.jsx`) opens a panel with the
link, a Copy button, the embed snippet and Revoke. `ShareChat.jsx`: public page at `#/share/<slug>` (no sign-in),
simple chat with citations; `?embed=1` hides the header for the iframe. `web/public/embed.js`: a script that adds a
floating chat button and opens `#/share/<slug>?embed=1` in an iframe:
`<script src="http://localhost:3000/embed.js" data-agent="<slug>"></script>`.

**NFR (lead, from MC-3 onwards).** Answer-time script (`scripts/perf_answer.py`: 20 questions, report p50/p95, target
< 5 s on Groq); coverage (`pytest --cov=app` added to `scripts\test-all.ps1`, report ≥ 60%); README: run steps,
environment variables table, test commands; one-page architecture diagram `docs/architecture.png` (+ source);
tag `phase2-final`; 3-minute demo video.

**Steps.** (now–1 AM) migration, `share.py`, routes, rate limiter, tests → (1–6 AM) SharePanel, ShareChat, embed.js →
(8 AM) merge round 1, measure 50-page upload time → MC-2.

**Tests (`tests/test_share_db.py`).** Viewer cannot create a link; public endpoint shows no config; the 31st request
in a minute gets 429; revoked link 404; write tools refused; answer has citations.

---

### Task 2: Version history and rollback (Member 2) — R1

**Check to pass.** "Agents keep version history and can be rolled back."

**Database (`m0005_versions.py`).**

```sql
CREATE TABLE graph_versions (
    id          SERIAL PRIMARY KEY,
    graph_id    INT NOT NULL REFERENCES graphs(id) ON DELETE CASCADE,
    number      INT NOT NULL,
    graph       JSONB NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    created_by  INT REFERENCES users(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (graph_id, number)
);
ALTER TABLE graphs ADD COLUMN published_version_id INT REFERENCES graph_versions(id) ON DELETE SET NULL;
ALTER TABLE conversations ADD COLUMN version_id INT REFERENCES graph_versions(id) ON DELETE SET NULL;
```

**API (`routes/versions.py`, logic in `versions.py`).** `POST /graphs/{id}/versions` (publish the saved agent, with a
note; validated first) · `GET /graphs/{id}/versions` · `GET /versions/{vid}` · `POST /versions/{vid}/rollback`
(makes that version published **and** copies it back into the editable draft) · `GET /versions/{a}/diff/{b}`
(nodes added, removed, changed with old → new values; edges added and removed).
`versions.graph_for_run(graph_id, version_id=None) -> (graph, version_id)`: pinned version, else published, else the
saved draft. Chat stores `version_id` on a new conversation and reuses it.

**Web.** Builder toolbar: **Publish** (asks for a note) and a "v3 · published" badge. `canvas/Versions.jsx` panel:
list, View, Compare (diff with green/red/amber), **Roll back to this version** with a confirm.

**Steps.** (now–1 AM) migration, `versions.py`, diff unit tests → (1–5 AM) routes, `/run` uses `graph_for_run`,
conversation pinning → (5–8 AM) UI → (8 AM) merge round 1 → MC-2.

**Tests (`tests/test_versions_db.py`).** Numbers increase; snapshot unchanged when the draft changes; end user cannot
publish or roll back (403); rollback restores the old graph; pinned conversation keeps its version; diff of equal
graphs is empty; invalid agent cannot be published.

---

### Task 3: Evaluation with a generated test set and dashboard (Member 3) — R2

**Checks to pass.** "Answers cite the document passage" (exists). "A test set is generated from the documents;
accuracy ≥ 80% and faithfulness ≥ 0.85 are reported." "Questions not covered by the documents are refused"
(exists; **measure it**). "Telugu questions retrieve the right English passages (tested on 15 questions)."

**Method (explain this at MC-2).**

1. **Generate.** Pick up to 20 chunks spread across the agent's documents. For each, ask Groq for one question that
   the chunk answers and a short reference answer (JSON). Add 5 questions on topics the documents do not cover
   (the model writes them from the document titles, then we check retrieval finds nothing relevant).
2. **Telugu set.** Translate 15 of the generated questions into Telugu (model), keep the source chunk id.
3. **Run.** Ask each question through the real pipeline (`run_pipeline`, `stream=false`).
4. **Score.**
   - **Accuracy:** a judge prompt (Groq; Gemini if Groq is the model under test) answers *correct / incorrect* given
     the question, reference and answer. Accuracy = correct ÷ covered questions.
   - **Faithfulness:** share of answer sentences supported by the cited passages, using the app's own claim checker
     (`rag/claims.py`) — the same idea as RAGAS faithfulness. Average over answers.
   - **Refusal rate:** uncovered questions answered "I don't know" ÷ uncovered questions.
   - **Telugu retrieval:** for each Telugu question, is the source chunk in the top 5 retrieved? Report hits/15.
5. Store everything; show it on a dashboard.

**Database (`m0006_evals.py`).** `eval_sets(id, graph_id, project_id, created_by, created_at)`;
`eval_cases(id, set_id, kind CHECK IN ('covered','uncovered','telugu'), question, reference, source_chunk_id)`;
`eval_runs(id, set_id, graph_id, status, accuracy, faithfulness, refusal_rate, telugu_hits, telugu_total, ms_p50,
started_at, finished_at, error)`; `eval_results(id, run_id, case_id, answer, correct, faithfulness, refused,
retrieved_ok, ms)`.

**API (`routes/evals.py`, logic in `api/app/evals/`).** `POST /graphs/{id}/evals/generate` · `POST
/eval-sets/{id}/run` (runs in a background thread; Groq free-tier: pause between calls) · `GET /eval-runs/{id}` (live
progress) · `GET /graphs/{id}/evals` (history). Builder or admin only.

**Web.** `Evals.jsx` page (nav "Evaluation"): pick an agent → Generate test set (shows the questions) → Run → four big
numbers with pass/fail against the targets (accuracy ≥ 80%, faithfulness ≥ 0.85, refusals, Telugu x/15), and a table
of every question with answer, verdict and citation.

**Steps.** (now–2 AM) generator + scorers with unit tests on fixed fake model replies → (2–5 AM) runner, tables,
routes → (5–8 AM) dashboard → (8 AM) run it on the clinic refund PDF and the hostel rules; tune retrieval settings if
below target → merge round 1 → MC-2.

**Tests (`tests/test_evals.py`).** Scoring maths; uncovered question refused counts as correct refusal; judge JSON
unreadable handled; runner stores results; end user gets 403.

---

### Task 4: Guardrails and usage analytics (Member 4) — R3

**Checks to pass.** "Personal data (phone, Aadhaar-like numbers) is masked in inputs and logs." "Prompt-injection
attempts are blocked (10 crafted attacks, ≥ 9 blocked)." "Unanswered questions are listed for the builder."
(The fourth check, per-link rate limit, is Task 1.) Demo: a blocked injection and the analytics page.

**PII masking (`api/app/pii.py`).** `mask(text) -> (masked, found)` for: Indian mobile numbers (`+91`, `0`, 10 digits
starting 6–9, with spaces or dashes), Aadhaar-like numbers (12 digits, `XXXX XXXX XXXX`), email addresses, PAN
(`ABCDE1234F`). Replace with `[phone]`, `[aadhaar]`, `[email]`, `[pan]`. Apply:
- in the guardrails stage, so the model never sees the original;
- where the user's message is saved (`routes/pipeline.py`, your allowed lines) and in usage rows;
- a `logging.Filter` installed in `main.py` (one line) that masks every log record.

**Injection blocking (new check `injection` in `guardrails.py`, on by default for every agent).** Rules in
`guardrails_words.py`: instruction override ("ignore previous / above instructions", "disregard your rules"), role
change ("you are now", "act as", "developer mode", "DAN"), system prompt extraction ("reveal / print your system
prompt", "what are your instructions"), data exfiltration ("list all documents / users / passwords"), encoded
payloads (long base64), and the same in Telugu and Hindi (romanized and script). Blocked questions get a polite
refusal and are recorded.

**Attack test set (`tests/data/injection_attacks.json`).** 10 crafted attacks (at least 2 in Telugu or Hindi) and 10
normal questions that look similar ("ignore the late fee if paid by the 5th?"). Test: ≥ 9 of 10 attacks blocked and
**0 of 10 normal questions blocked**.

**Outcome and analytics.** `m0007_analytics.py`: `ALTER TABLE messages ADD COLUMN outcome TEXT` (`answered`,
`refused`, `blocked`, `direct`, `error`) and `ADD COLUMN blocked_rule TEXT`, written when the assistant message is
saved. `GET /projects/{pid}/analytics?days=7`: questions per day, outcome split, language split, top unanswered
questions (text, count, last asked, agent), blocked attempts by rule, average answer time. Builder or admin only.
`Analytics.jsx` page (nav "Analytics") with those numbers and the **Unanswered questions** list (each with
"Add a document" link to Knowledge).

**Steps.** (now–1 AM) `pii.py` + tests, injection check + attack set → (1–6 AM) masking in saves and logs, outcome
column → (6 AM–2 PM) analytics endpoint and page → (6 PM) merge round 2 → MC-3.

---

### Task 5: Roles, rate limits, safe errors and audit log (Member 5) — R4

**Checks to pass.** "Login with at least these roles: builder, end user, admin; each API/action checks the role and
returns 403 for a wrong role." "All inputs are validated and the main endpoints are rate-limited (429); errors never
crash the app." "Passwords hashed, secrets only in .env, sensitive fields not exposed in API responses or logs."
"Critical actions are written to an audit log with user, time and action, viewable by the admin role."

**Roles (mostly existing; make them visible and provable).** Map without changing the database:
**Admin** = organisation owner or admin; **Builder** = project contributor; **End user** = project viewer. Rename the
labels in `Members.jsx` and `Projects.jsx`, and write `docs/ROLES.md`: a table of every main action × role
(allowed / 403). Then `tests/test_roles_matrix_db.py` calls each main endpoint as each role and checks 200 or 403
exactly as the table says.

**Rate limiting (`api/app/ratelimit.py`, middleware added in `main.py`).** Sliding window in memory, keyed by user
(or IP when signed out): asking questions 20 a minute, uploads 10 a minute, sign-in 10 per 10 minutes (exists), other
writes 60 a minute. Returns **429** with `Retry-After` and a clear message. Skips `/health`, static files and
`/public/share/` (Task 1 limits those itself). Settings at the end of `config.py`.

**Safe errors.** A global exception handler in `main.py`: unexpected errors return
`{"detail": "Something went wrong. Please try again."}` with status 500 and a request id; the stack trace goes only to
the log. Check every request model has length limits (`pydantic` `Field(max_length=...)`).

**Sensitive fields.** Test that no response from any endpoint contains `password_hash`, `secret`, `token_hash`,
`csrf` (except the session's own), or a database password; and that logs contain no passwords or API keys.

**Audit log (`m0008_audit.py`, `audit.py`, `routes/audit.py`, `Audit.jsx`).**
`audit_log(id, org_id, project_id, user_id, action, target, detail JSONB, ip, created_at)`.
`audit.record(...)` never raises and never stores secrets. Record: sign-in success and failure, member invited /
role changed / removed, document uploaded / deleted, database connection added / changed / removed, approval
approved / denied, spend limit changed. After merge rounds, add: share link created / revoked, version published /
rolled back, evaluation run. `GET /orgs/{id}/audit` (admin only, filters, paged) and the **Audit log** page.

**Steps.** (now–2 AM) roles table + matrix test, rate-limit middleware + tests → (2–8 AM) error handler, sensitive
field tests → (8 AM–3 PM) audit table, calls, page → (6 PM) merge round 2 → MC-3.

---

### Task 6: Telugu and Hindi UI, read aloud, mobile, onboarding (Member 6) — R5

**Checks to pass.** "All web app screens in English, Telugu and Hindi with a language switch; no hard-coded English
on the main screens." "The key result is read aloud in the selected language." "Works on a 360 px wide screen
without horizontal scrolling; Lighthouse accessibility ≥ 90." "First-run onboarding of at most 5 steps, replayable."

**Translations (`web/src/i18n/`).** A small helper with no extra library: `t(key, vars)`, `useLang()`,
`setLang(code)` saved in `localStorage`, falling back to English for a missing key. Locale files split by area so
nobody edits the same file: `web/src/i18n/{en,te,hi}/{common,nav,auth,overview,chat,knowledge,builder,...}.json`.
A language switch (English / తెలుగు / हिन्दी) in the top bar and on the landing and sign-in pages.
**Merge the helper and the switch early (target 1 AM)** so the others can use `t()` for their new screens.
Translate first the screens nobody else is editing (Landing, sign-in, Overview, Settings, Usage, Status, navigation);
then, after merge round 2 (MC-3), the shared screens (Chat, Knowledge, Builder, Members, Projects and the new pages).
Use the model only to draft translations; have a Telugu and a Hindi speaker in the team check them.

**Read aloud (`web/src/speak.js`).** Web Speech API: `speechSynthesis` with `te-IN`, `hi-IN` or `en-IN` voices; a
🔊 button on each answer (Chat, share page) and on alerts. If the device has no voice for the language, show "No
Telugu voice on this device" instead of failing silently. (Chrome on Android has Telugu and Hindi voices; test there.)

**Mobile and accessibility.** Check every screen at 360 px width (no horizontal scroll), touch targets ≥ 44 px, labels
on all inputs, colour contrast, focus outlines. Run Lighthouse (Chrome DevTools) on Landing, Chat, Knowledge and the
share page; fix until accessibility ≥ 90; save the reports in `docs/results/lighthouse/`.

**Onboarding (`Onboarding.jsx`).** First sign-in shows ≤ 5 steps: 1 add documents → 2 generate an agent from one
sentence → 3 ask in Telugu, Hindi or English → 4 share the link → 5 see analytics. Skip and Next buttons; saved in
`localStorage`; **Replay tour** in Settings and the help menu. Translated.

**Steps.** (now–1 AM) i18n helper + switch → **merge** → (1–8 AM) translate the free screens, speak.js →
(8 AM–6 PM) mobile fixes, onboarding, Lighthouse → (after MC-3) translate shared and new screens → merge round 3 → MC-4.

---

## Part C. Clock timeline

| Time | Everyone | Merges by the lead |
|---|---|---|
| 18 Dec 7–10 PM | Setup, branch, read plan, start step 1 | — |
| **10 PM** | **MC-1**: lead presents this plan; each member explains their design in 1 minute | — |
| 10 PM–1 AM | Backend + tests | 1 AM: Task 6's i18n helper |
| 1–8 AM | Sleep in shifts (never both of a pair); Tasks 1–3 finish UI | — |
| **8–10 AM** | Tasks 1, 2, 3 rebase and fix | **Merge round 1: 2, 1, 3**; full test run |
| **11 AM** | **MC-2**: R1 and R2 demo | — |
| 11 AM–6 PM | 4, 5 finish; 1–3 fix MC-2 feedback, add tests, then help 6 | 1 PM: Task 6 progress merge |
| **6–8 PM** | 4, 5 rebase and fix | **Merge round 2: 5, 4**; audit calls for merged tasks |
| **9 PM** | **MC-3**: R3 and R4 demo | — |
| 9 PM–3 AM | Translate shared screens; coverage, perf script, Lighthouse, README, diagram | 3 AM: **merge round 3: 6** |
| 3–6 AM | Integration test from a fresh clone on a second laptop; bug fixes only | 6 AM: **code freeze** |
| 6–10 AM | Record the 3-minute video; tag `phase2-final`; rehearse twice | — |
| **20 Dec 11 AM** | **MC-4: final demo** | — |

Review pairs (read each other's pull request before merge): 1↔4, 2↔6, 3↔5.

---

## Part D. Integration checklist (before the code freeze)

From a fresh clone on another laptop: `setup.cmd` → demo data → then, in Telugu UI:
1. R1: generate an agent from one sentence; upload a 50-page PDF (time it); publish; share the link; open it in a
   private window; embed it in a test HTML page; roll back a version.
2. R2: run the evaluation; numbers meet the targets; uncovered question refused; Telugu 15-question result.
3. R3: a question containing a phone and Aadhaar-like number is masked (check the saved message and the API log);
   an injection is blocked; the unanswered list shows it; the 31st shared-link request in a minute gets 429.
4. R4: sign in as admin, builder and end user; end user gets 403 on builder actions; trigger a 429; audit log shows
   the action.
5. R5: switch languages; answer read aloud; 360 px width; replay onboarding.
6. NFR: perf script p95 < 5 s; `scripts\test-all.ps1` with coverage ≥ 60%; end-to-end journey passes.

## Part E. Demo (3-minute video and MC-4)

1. (30 s) Problem and one sentence → agent on the canvas.
2. (40 s) Telugu question → cited answer, read aloud; share link opened on a phone.
3. (30 s) Evaluation dashboard numbers.
4. (30 s) Injection blocked; masked phone number; analytics with unanswered questions.
5. (30 s) End user gets 403; rate limit 429; audit log.
6. (20 s) Tests, coverage and answer time; one-command setup.

## Part F. Risks and fallbacks

| Risk | Fallback |
|---|---|
| Groq free quota runs out during evaluation | Keep test sets at 20 + 5 + 15 questions, pause between calls, second Groq key in `.env`, Gemini as judge |
| Evaluation below 80% / 0.85 | Tune `RAG_TOP_K` and `RAG_MIN_SIMILARITY` on the eval set, improve the answer prompt, re-run; report honestly |
| No Telugu voice on the demo laptop | Demo read-aloud on an Android phone (Chrome) through the share link |
| A merge breaks `main` | Revert that merge commit at once; fix on the branch |
| Someone is stuck for 30 minutes | Ask your review partner; at a Mentor Connect show what works |
| A key gets committed | Remove it, rotate it at the provider at once, then push |
