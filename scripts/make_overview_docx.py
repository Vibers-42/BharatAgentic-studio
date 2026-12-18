"""Builds docs/BharatAgent_Studio_Overview.docx: a text-only overview of the application (no screenshots).

  python scripts/make_overview_docx.py
"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

OUT = Path(__file__).resolve().parent.parent / "docs" / "BharatAgent_Studio_Overview.docx"
ACCENT = RGBColor(0x4B, 0x3F, 0xB8)

doc = Document()
for section in doc.sections:
    section.left_margin = section.right_margin = Pt(72)
    section.top_margin = section.bottom_margin = Pt(64)

normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(11)
normal.paragraph_format.space_after = Pt(6)
for name, size in (("Heading 1", 16), ("Heading 2", 13)):
    st = doc.styles[name]
    st.font.name = "Calibri"
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = ACCENT
    st.paragraph_format.space_before = Pt(16 if name == "Heading 1" else 10)
    st.paragraph_format.space_after = Pt(4)


def h1(t):
    doc.add_heading(t, level=1)


def h2(t):
    doc.add_heading(t, level=2)


def p(t, bold_lead=None):
    para = doc.add_paragraph()
    if bold_lead:
        para.add_run(bold_lead).bold = True
    para.add_run(t)
    return para


def bullets(items):
    for item in items:
        if isinstance(item, tuple):
            para = doc.add_paragraph(style="List Bullet")
            para.add_run(item[0]).bold = True
            para.add_run(item[1])
        else:
            doc.add_paragraph(item, style="List Bullet")


# ---------- title ----------
title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.LEFT
run = title.add_run("BharatAgent Studio")
run.bold = True
run.font.size = Pt(28)
run.font.color.rgb = ACCENT
sub = doc.add_paragraph()
r = sub.add_run("Build your own AI assistant over your own documents and tools, in English, Telugu or Hindi, on free models.")
r.font.size = Pt(13)
r.italic = True
p("Hackathon prototype overview", None).runs[0].font.color.rgb = RGBColor(0x6E, 0x74, 0x8A)

# ---------- 1 ----------
h1("1. What it is")
p("BharatAgent Studio is a local, ChatGPT-style assistant builder made for AI for Bharat: colleges, clinics and small "
  "offices that want an assistant over their own files, with control over privacy and spending. People draw an AI "
  "agent as a pipeline on a visual canvas, or simply describe what they need in one sentence and the app builds it. "
  "They connect their own knowledge (documents, web pages, GitHub repositories) and tools, then ask questions in "
  "English, Telugu or Hindi. Every answer cites the exact source it came from, and shows the model used and its "
  "estimated cost in rupees.")
p("This repository is the hackathon prototype. The full product it leads to is specified in the Product "
  "Requirements Document (docs/final-product/PRD.md) and its README (docs/final-product/README.md).")

# ---------- 2 ----------
h1("2. The idea")
p("Colleges, clinics and small offices have documents, not AI teams. Three things matter to them:")
bullets([
    ("Answers must be trusted. ", "Every sentence names the file and page it came from, and sentences the source does not support are removed."),
    ("Language matters. ", "English, Telugu and Hindi, in their own script or typed in English letters, the way people text."),
    ("Cost and privacy matter. ", "Free models, the cost in rupees on every answer, and a Local only mode that keeps files on the computer."),
])
p("From idea to answer in four steps: describe the assistant, connect knowledge, ask in your language, and trust "
  "the answer because it is cited, approved and costed.")

# ---------- 3 ----------
h1("3. Main features of the prototype")
bullets([
    ("Describe it, get an agent. ", "One sentence such as \"Answer patient questions about our refund policy in Telugu\" "
     "becomes a validated agent on the canvas in about two seconds: sources, tools, language, guardrails, role and "
     "example questions. It reuses documents already in the project and lists what is still to add. The model only "
     "fills in a small design and code compiles it, so it can never invent a block, a server or a write mode."),
    ("Visual agent builder. ", "Input, Guardrails, Router, Agent, Output. Drag in PDFs, documentation pages, GitHub "
     "repositories, a calculator or an MCP tool and draw a line to the Agent. Every block lights up live while the "
     "agent runs, and a Stop button cancels a run."),
    ("Answers only from your knowledge, with citations. ", "PDF, Word, Excel, CSV, Markdown, text files, documentation "
     "pages and GitHub repositories. Every sentence must cite its source, each sentence is checked against that "
     "source, and unsupported sentences are removed. With no source, the assistant says it does not know."),
    ("Indian languages. ", "English, Telugu and Hindi, in their own script or typed in English letters (for example "
     "\"refund enta vastundi?\" or \"refund kitna milega?\"). The answer follows the style of the question."),
    ("Free models that do not stall. ", "Groq (GPT-OSS 120B), Gemini 2.5 Flash and a local Qwen model through Ollama. "
     "If one model fails or its free quota runs out, the next one answers, and the answer says which model did. "
     "Local only mode keeps every question and document on the computer."),
    ("Tools with human approval. ", "A calculator and an orders system (an MCP tool server). An action that changes "
     "data, such as cancelling an order, waits for the person who asked to click Approve. Deny, or no answer within "
     "two minutes, changes nothing."),
    ("Cost control. ", "Tokens and estimated cost in rupees on every answer, a usage dashboard by day, model and "
     "person, and spend limits per project (monthly) and per conversation. At 80% the answer carries a warning; at "
     "100% cloud models are refused while local models still work."),
    ("Teams. ", "Accounts, company workspaces, roles (owner, admin, member), invitations, shared projects with "
     "contributor and viewer roles, and private conversations. Every request is checked on the server."),
])

# ---------- 4 ----------
h1("4. How it works")
p("Every question travels through the same visible pipeline:")
bullets([
    ("Input: ", "cleans the question and detects its language."),
    ("Guardrails: ", "blocks empty, abusive or off-topic questions before any model is called."),
    ("Router: ", "decides whether to search the knowledge, call a tool, or answer directly."),
    ("Agent: ", "searches only the sources drawn into it, plans any tool calls, and writes the cited answer."),
    ("Output: ", "returns the answer with its citations, the model used, tokens, cost and time."),
])
p("Knowledge sources feed the Agent from one side and tools from the other. Each stage reports live events, so the "
  "canvas lights up block by block while the answer is built. Documents are split into chunks, embedded with the "
  "bge-m3 model and stored in Postgres with pgvector, tagged by project so one project never sees another's files.")

# ---------- 5 ----------
h1("5. Free models and fallback")
p("The prototype uses free models only: Groq GPT-OSS 120B as the main model, Gemini 2.5 Flash as the backup and "
  "local Qwen models for privacy and offline use. The fallback order is the chosen model, then the other cloud model, "
  "then the local models. A local model falls back to the other local model and then to the cloud models, unless "
  "Local only is on. A safety refusal is never sent to another model.")

# ---------- 6 ----------
h1("6. Safe by design")
bullets([
    "Approval before any action that changes data; only the person who asked can approve, and silence counts as no.",
    "Spend limits with a warning at 80% and a stop at 100%.",
    "Local only mode per question, per agent, per project or for the whole server.",
    "Server-side access checks on every request; a person removed from a project loses access on their next request.",
    "Links added as knowledge are fetched safely: private and internal addresses are refused.",
])

# ---------- 7 ----------
h1("7. Prototype and final product")
p("The prototype covers about 60% of the final product's 48 functional requirements (partly done items counted as "
  "half). It proves the core loop end to end: build an agent, connect knowledge, ask, get a cited answer, with "
  "safety and cost control.")
h2("What the prototype already has")
bullets([
    "Describe it, get an agent",
    "Visual builder with a live run",
    "Cited answers from your own files",
    "English, Telugu and Hindi, also in English letters",
    "Free models with automatic fallback",
    "Human approval for risky actions",
    "Spend limits and cost in rupees",
    "Teams, roles and shared projects",
])
h2("What is left for the final product")
bullets([
    ("Database connections: ", "Postgres, MySQL, SQLite and MongoDB, with tested and encrypted credentials, rules for "
     "who may add and use a connection, read-only by default, a SQL guard, and approval before any write."),
    ("Sign in with GitHub and Google: ", "and private GitHub repositories as knowledge through the GitHub sign-in."),
    ("A model-driven agent: ", "the model plans over several steps (search, query a database, calculate, answer) "
     "instead of the prototype's fixed router, with subagents and turn limits."),
    ("Open tools and MCP: ", "web search, HTTP requests, date and time, and any MCP server added from the interface."),
    ("Versions: ", "publish an agent, keep its history and compare versions."),
    ("Better retrieval: ", "keyword and vector search together with reranking, background ingestion and object storage."),
    ("Operations: ", "evals in the app, audit log, API tokens, rate limits, HTTPS and monitoring."),
])

# ---------- 8 ----------
h1("8. The next 48 hours")
p("The same pipeline stays working at every step, and each block ends with a commit.")
h2("Day 1 (hours 0 to 24)")
bullets([
    "Sign in with GitHub and Google, with private repositories as knowledge.",
    "Database connections with authentication, permissions, a SQL guard and approved writes.",
    "The model-driven agent loop: search, query, calculate, answer.",
])
h2("Day 2 (hours 24 to 48)")
bullets([
    "More tools and MCP: web search, HTTP and your own MCP server.",
    "Versions: publish, history and compare.",
    "Better search: keyword and vector together.",
    "Polish, demo data, demo script and a full test run.",
])
p("If time allows: audit log, API tokens and an evals page in the app.")

# ---------- 9 ----------
h1("9. Run it")
p("With Docker Desktop on Windows (PowerShell):")
for line in ("docker compose up -d --build",
             "docker compose exec ollama ollama pull bge-m3",
             "powershell -ExecutionPolicy Bypass -File scripts\\demo-setup.ps1"):
    para = doc.add_paragraph()
    run = para.add_run(line)
    run.font.name = "Consolas"
    run.font.size = Pt(10)
    para.paragraph_format.left_indent = Pt(18)
    para.paragraph_format.space_after = Pt(2)
p("Open http://localhost:3000. The demo setup creates an account, three documents and three agents: a Telugu clinic "
  "helper, a Hindi college helper and a pharmacy desk with approvals. Run every test with scripts\\test-all.ps1.")

# ---------- 10 ----------
h1("10. Built with")
bullets([
    "Web app: React with React Flow, served by nginx",
    "API: FastAPI (Python)",
    "Database: Postgres with pgvector",
    "Local models and embeddings: Ollama (Qwen, bge-m3)",
    "Tools: an MCP tool server in its own container",
    "Cloud models: Groq and Gemini free tiers",
    "Packaging: Docker Compose, five containers",
])
p("Costs shown in the application are estimates from a price table, not a bill. The clinic orders and sample "
  "documents are fictional. Team repository: github.com/Vibers-42/BharatAgentic-studio.")

OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print("wrote", OUT)
