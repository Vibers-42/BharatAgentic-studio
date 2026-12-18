# Phase 2: six people, six tasks, all at once

This is the short brief. The full design (tables, endpoints, method, steps, tests, file ownership, clock timeline)
is in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). **Read Part A and your own task there first.**

Everyone starts now. No task waits for another: each has its own files, migration number and screen.

| # | Task | Requirement | Branch | Must work by |
|---|---|---|---|---|
| 1 | Share link + embed widget + per-link rate limit; NFR (lead) | R1, R3, NFR | `task-1-share` | MC-2, 19 Dec 11 AM |
| 2 | Version history and rollback | R1 | `task-2-versions` | MC-2, 19 Dec 11 AM |
| 3 | Evaluation: generated test set, accuracy, faithfulness, Telugu test, dashboard | R2 | `task-3-eval` | MC-2, 19 Dec 11 AM |
| 4 | Guardrails: phone/Aadhaar masking, injection blocking, unanswered questions, analytics | R3 | `task-4-guardrails` | MC-3, 19 Dec 9 PM |
| 5 | Roles (admin / builder / end user), 403 and 429, safe errors, audit log | R4 | `task-5-access` | MC-3, 19 Dec 9 PM |
| 6 | Telugu/Hindi UI with a switch, read aloud, 360 px + Lighthouse, onboarding | R5 | `task-6-languages` | MC-4, 20 Dec 11 AM |

## Start (everyone, now)

1. `git checkout main` → `git pull` → double-click `setup.cmd`.
2. `git switch -c <your branch>`.
3. Read `docs/IMPLEMENTATION_PLAN.md` Part A and your task. If you use an AI, tell it to read that file first.

## Rules

- Change only the files you own (Part A2 of the plan); in shared files make only the small change listed.
- Use only your migration number. Never edit older migrations.
- Commit at least every 2 hours and **before every Mentor Connect** (organiser rule). Push your branch; only the lead
  merges into `main`.
- Run `scripts\test-all.ps1` before every push. Never commit `.env`, keys, passwords or real personal data.
- You must be able to explain every line you commit.
