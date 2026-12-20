# BharatAgent Studio: setup and run

BharatAgent Studio builds cited AI assistants over your own documents, in English, Telugu and Hindi, on free
models. Describe an assistant in one sentence, upload PDFs, and share a chat link. Every answer names the file and
page it came from.

Repository: https://github.com/Vibers-42/BharatAgentic-studio

**Live demo (during judging):** https://misc-map-felt-wrapped.trycloudflare.com — runs on the team's
laptop through a free Cloudflare tunnel, so it is available only while that laptop is on. Sign in with email,
or with **Continue with GitHub**.

---

## What it does (Phase-2 requirements)

| Requirement | What is built |
|---|---|
| **R1 Agent builder and deployment** | One sentence → pipeline Input → Guardrails → Router → Agent → Output on a visual canvas; PDF/DOCX upload (50 pages ready in under 2 minutes, indexed in the background); public share link and embed widget; version history with publish and rollback |
| **R2 Grounded multilingual answers** | Every answer cites file and page; unsupported sentences are removed; uncovered questions are refused; generated test set with accuracy, faithfulness, refusal and Telugu-retrieval scores on the Evaluation page |
| **R3 Guardrails and analytics** | Phone and Aadhaar-like numbers masked in inputs and logs; prompt-injection blocking (tested on 10 crafted attacks in English, Telugu and Hindi: at least 9 must be blocked, and no normal question); unanswered questions listed for the builder; each share link limited to 30 requests a minute |
| **R4 Roles and protection** | Admin, Builder and End user roles checked on every action (403); validated inputs and rate limits (429); Argon2 password hashes, secrets only in `.env`, encrypted tokens; audit log for critical actions, visible to admins |
| **R5 Telugu, Hindi, accessibility** | Every screen in English, Telugu and Hindi with a language switch; answers read aloud in the chosen language; works on a 360 px phone; replayable 5-step onboarding |
| **NFR** | Answers in about 0.9 s (median); 667 api + 97 web automated tests, 86% backend coverage, one test command; one-command setup |

Also built: model-driven agent (plans its own steps, with subagents), hybrid search with reranking, read-only
database connections (PostgreSQL, MySQL, SQLite, MongoDB), web and HTTP tools, approval before risky tool
actions, spend limits, API tokens, and sign-in with GitHub and Google (private GitHub repositories as knowledge).

---

## 1. What you need

| Need | Notes |
|---|---|
| **Docker Desktop** (Windows, macOS or Linux) | https://www.docker.com/products/docker-desktop/ — start it once before setup |
| **Git** | to download the code |
| **8 GB RAM, about 8 GB free disk** | the first run downloads images and the embedding model |
| **Free API keys (optional)** | [Groq](https://console.groq.com/keys) and [Gemini](https://aistudio.google.com/apikey). Without them the app uses a local Qwen model only |

No paid service is needed.

---

## 2. One-command setup (Windows)

```powershell
git clone https://github.com/Vibers-42/BharatAgentic-studio.git
cd BharatAgentic-studio
.\setup.cmd
```

(or double-click `setup.cmd` in the folder)

The setup:
1. asks for the Groq and Gemini keys (press Enter to skip either),
2. creates `.env` with a random database password,
3. builds and starts all containers,
4. downloads the `bge-m3` embedding model and offers a small local chat model (about 2 GB),
5. offers a **demo account** with sample clinic documents, a clinic database and four ready agents,
6. opens **http://localhost:3000**.

The demo account's email is printed at the end; its password is in the file `.env.demo-account`.
Without the demo, click **Get started** to create your own account.

Running `setup.cmd` again is safe: finished downloads are kept, so it takes seconds.

---

## 3. Manual setup (macOS, Linux, or Windows without the script)

```bash
git clone https://github.com/Vibers-42/BharatAgentic-studio.git
cd BharatAgentic-studio
cp .env.example .env
```

Edit `.env`: set a long random `POSTGRES_PASSWORD`, and paste `GROQ_API_KEY` and `GEMINI_API_KEY` if you have them.
Then:

```bash
docker compose up -d --build
docker compose exec ollama ollama pull bge-m3        # embedding model (required)
docker compose exec ollama ollama pull qwen2.5:3b    # small local backup model (optional)
```

Open **http://localhost:3000** and click **Get started**.

---

## 4. Everyday commands

| Task | Command |
|---|---|
| Start again later | start Docker Desktop, then `docker compose up -d` |
| Stop | `docker compose stop` |
| Update to the latest code | `git pull`, then `setup.cmd` again (or `docker compose up -d --build`) |
| See logs | `docker compose logs -f api` |
| Back up everything | `powershell -ExecutionPolicy Bypass -File scripts\backup.ps1` |

| Address | What runs there |
|---|---|
| http://localhost:3000 | the web app (it forwards `/api` to the api) |
| http://localhost:8000 | the api (FastAPI) |
| localhost:11434 | Ollama, local models |

All ports listen on this computer only (127.0.0.1).

---

## 5. Environment variables

`setup.cmd` writes `.env` for you; `.env.example` explains every setting. The main ones:

| Variable | What it is |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | database login |
| `GROQ_API_KEY`, `GEMINI_API_KEY` | free cloud model keys; empty = local model only |
| `GROQ_MODEL`, `GEMINI_MODEL` | defaults `openai/gpt-oss-120b`, `gemini-2.5-flash` |
| `OLLAMA_EMBED_MODEL`, `OLLAMA_CHAT_MODEL`, `OLLAMA_BACKUP_MODEL` | `bge-m3`, `qwen3:14b`, `qwen2.5:3b` |
| `LOCAL_ONLY` | `true` = no question or document is ever sent to a cloud model |
| `RATE_ASK_PER_MIN`, `RATE_UPLOAD_PER_MIN`, `RATE_WRITE_PER_MIN` | per-person limits (20, 10, 60 a minute) |
| `PUBLIC_URL`, `GITHUB_CLIENT_ID/SECRET`, `GOOGLE_CLIENT_ID/SECRET` | optional sign-in with GitHub and Google |

Never commit `.env` (it is git-ignored).

### Optional: sign in with GitHub and Google

How it works and what each message means: [docs/explain/sign-in-github-google.md](../explain/sign-in-github-google.md).

Email and password sign-in always works without any keys. The **Continue with GitHub / Google** buttons are always
shown; on a server without that provider's keys they answer *"This sign-in option is not set up on this server."*
(the designed behaviour, not a failure). To turn them on, `PUBLIC_URL` must be the address people open
(`http://localhost:3000` on your own computer):

1. **GitHub:** github.com → Settings → Developer settings → OAuth Apps → New OAuth App.
   Homepage `{PUBLIC_URL}`, callback `{PUBLIC_URL}/api/auth/oauth/github/callback`; leave "Expire user access tokens"
   off. Put the client ID and secret in `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`.
2. **Google:** console.cloud.google.com → APIs & Services → Credentials → OAuth client ID → Web application.
   Redirect URI `{PUBLIC_URL}/api/auth/oauth/google/callback`. Put the values in `GOOGLE_CLIENT_ID` and
   `GOOGLE_CLIENT_SECRET` (while the consent screen is in "Testing", only the test users you add can sign in).
3. Restart the api: `docker compose up -d api`, and start sign-in from the `PUBLIC_URL` address.

The live demo has GitHub sign-in turned on.

With GitHub sign-in, **Settings → Connected accounts → Allow private repositories** lets Knowledge read your
private repositories (the token is stored encrypted).

---

## 6. First steps in the app

1. **Knowledge** → upload a PDF (try `samples/knowledge/clinic-patient-handbook.pdf`). It turns **ready** in seconds.
2. **Agents** → **Generate** → type *"Answer patient questions about our clinic in Telugu"*. The pipeline
   Input → Guardrails → Router → Agent → Output appears on the canvas.
3. Ask in the **Run** panel: *"CT scan ki entha kharchu avutundi?"* → *"Rs 3,500 [1]"* with the cited page.
4. **Publish** → **Share** → open the public link (works on a 360 px phone screen).
5. **Evaluation** → **Run evaluation** for accuracy, faithfulness, refusals and Telugu retrieval scores.

---

## 7. Tests and speed check

| What | Command (in the project folder) | Result |
|---|---|---|
| Every test, with backend coverage | `powershell -ExecutionPolicy Bypass -File scripts\test-all.ps1` | 667 api + 97 web tests, 86% coverage |
| Answer speed | `python scripts\perf.py` | median about 0.9 s (target under 5 s) |

Results are saved in `docs/results/`.

---

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| "Docker is not running" | start Docker Desktop, wait until it says *running*, run setup again |
| Setup stopped on a slow connection | run it again; finished downloads are kept |
| Answers say "local model" or are slow | add a Groq or Gemini key in `.env`, then `docker compose up -d api` |
| Port 3000 already in use | stop the other program, or change `"127.0.0.1:3000:80"` in `docker-compose.yml` |
| Blank page after an update | press **Ctrl+Shift+R** once |
| "Read aloud" says no Telugu voice | use Microsoft Edge (it has free Telugu and Hindi voices) |

| "This sign-in option is not set up on this server." | that provider has no keys in `.env`; use email sign-in, or see section 5 |
| "That sign-in link expired" | start GitHub/Google sign-in from the same address as `PUBLIC_URL`, within 10 minutes |

---

## 9. Where to read more

| Document | What it covers |
|---|---|
| [README](../../README.md) | full overview, architecture diagram, features and requirement map |
| [docs/TECHNICAL_DETAILS.md](../TECHNICAL_DETAILS.md) | how each part works in the code |
| [docs/explain/](../explain/) | one short guide per area: agentic, versions and sharing, evaluation, guardrails, access, languages and UI, sign-in |
| [docs/ROLES.md](../ROLES.md) | what Admin, Builder and End user can do |
| [docs/results/](../results/) | test, coverage and performance results |
| [docs/final-product/](../final-product/) | the full product plan this prototype is built towards |

