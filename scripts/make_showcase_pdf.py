"""Builds the showcase deck docs/BharatAgent_Studio_Showcase.pdf from the screenshots in docs/screenshots.

  python scripts/make_showcase_pdf.py

A 16:9 landscape deck in the app's own dark look: cover, idea, how it works (pipeline diagram), the headline
features with real screenshots, free models and cost, teams, prototype vs final product, the next 48 hours, and
how to run it. Needs reportlab and Windows' Segoe UI / Consolas fonts (falls back to Helvetica elsewhere).
"""

import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
OUT = ROOT / "docs" / "BharatAgent_Studio_Showcase.pdf"
W, H = 1280, 720
M = 64
TOTAL = 13

# ---------- look ----------
def hx(v):
    return colors.HexColor(v)

BG, PANEL, PANEL2, BORDER = hx("#0A0B10"), hx("#12141C"), hx("#181B26"), hx("#262A38")
TEXT, MUTED, FAINT = hx("#F2F3F8"), hx("#A9AEC1"), hx("#6E748A")
ACCENT, ACCENT2 = hx("#8B7BFF"), hx("#C06BFF")
GREEN, AMBER, RED, BLUE = hx("#3DD9A0"), hx("#F3B450"), hx("#FF6B6B"), hx("#4C8DFF")

FONT = {"r": "Seg", "b": "SegB", "sb": "SegSB", "l": "SegL", "m": "Mono"}
try:
    fonts = Path("C:/Windows/Fonts")
    for key, name, file in (("r", "Seg", "segoeui.ttf"), ("b", "SegB", "segoeuib.ttf"), ("sb", "SegSB", "seguisb.ttf"),
                            ("l", "SegL", "segoeuisl.ttf"), ("m", "Mono", "consola.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
    pdfmetrics.registerFontFamily("Seg", normal="Seg", bold="SegB", italic="Seg", boldItalic="SegB")
except Exception:
    FONT = {k: ("Helvetica-Bold" if k in ("b", "sb") else "Courier" if k == "m" else "Helvetica") for k in FONT}


# ---------- drawing helpers ----------
def tw(s, font, size, tracking=0):
    return pdfmetrics.stringWidth(s, font, size) + tracking * len(s)


def text(c, x, y, s, f="r", size=14, color=TEXT, anchor="l", tracking=0):
    font = FONT[f]
    w = tw(s, font, size, tracking)
    if anchor == "c":
        x -= w / 2
    elif anchor == "r":
        x -= w
    c.saveState()
    t = c.beginText(x, y)
    t.setFont(font, size)
    t.setFillColor(color)
    t.setCharSpace(tracking)
    t.textOut(s)
    c.drawText(t)
    c.restoreState()
    return w


def para(c, x, ytop, w, s, size=16, color=MUTED, leading=None, f="r"):
    style = ParagraphStyle("p", fontName=FONT[f], fontSize=size, leading=leading or size * 1.42, textColor=color,
                           alignment=TA_LEFT)
    p = Paragraph(s, style)
    _, h = p.wrap(w, 2000)
    c.saveState()
    p.drawOn(c, x, ytop - h)
    c.restoreState()
    return h


def rrect(c, x, y, w, h, r, fill=None, stroke=None, lw=1, alpha=1.0):
    c.saveState()
    c.setFillAlpha(alpha)
    c.setStrokeAlpha(1)
    if fill is not None:
        c.setFillColor(fill)
    if stroke is not None:
        c.setStrokeColor(stroke)
        c.setLineWidth(lw)
    c.roundRect(x, y, w, h, r, stroke=1 if stroke is not None else 0, fill=1 if fill is not None else 0)
    c.restoreState()


def grad_round(c, x, y, w, h, r, c1=ACCENT, c2=ACCENT2):
    c.saveState()
    p = c.beginPath()
    p.roundRect(x, y, w, h, r)
    c.clipPath(p, stroke=0, fill=0)
    c.linearGradient(x, y, x + w, y + h, (c1, c2))
    c.restoreState()


def glow(c, cx, cy, r, color=ACCENT, steps=34, a=0.010):
    c.saveState()
    for i in range(steps):
        c.setFillColor(color)
        c.setFillAlpha(a)
        c.circle(cx, cy, r * (1 - i / steps), stroke=0, fill=1)
    c.restoreState()


def shadow(c, x, y, w, h, r):
    c.saveState()
    for i in range(12):
        c.setFillColor(colors.black)
        c.setFillAlpha(0.05)
        c.roundRect(x - i * 1.6, y - i * 2.4 - 6, w + i * 3.2, h + i * 3.2, r + i, stroke=0, fill=1)
    c.restoreState()


def shot(c, name, x, y, w, r=10, shadow_on=True):
    """A screenshot with rounded corners, border and shadow. (x, y) is the bottom-left corner. Returns its height."""
    img = ImageReader(str(SHOTS / name))
    iw, ih = img.getSize()
    h = w * ih / iw
    if shadow_on:
        shadow(c, x, y, w, h, r)
    c.saveState()
    p = c.beginPath()
    p.roundRect(x, y, w, h, r)
    c.clipPath(p, stroke=0, fill=0)
    c.drawImage(img, x, y, w, h, mask=None)
    c.restoreState()
    rrect(c, x, y, w, h, r, stroke=BORDER, lw=1)
    return h


def chip(c, x, y, label, fill=PANEL2, color=TEXT, border=BORDER, size=12.5, padx=13, h=28, f="sb"):
    w = tw(label, FONT[f], size) + 2 * padx
    rrect(c, x, y, w, h, h / 2, fill=fill, stroke=border, lw=0.8)
    text(c, x + padx, y + h / 2 - size * 0.33, label, f, size, color)
    return w


def check(c, cx, cy, s=8, color=GREEN, lw=2.4):
    c.saveState()
    c.setStrokeColor(color)
    c.setLineWidth(lw)
    c.setLineCap(1)
    c.setLineJoin(1)
    p = c.beginPath()
    p.moveTo(cx - s, cy)
    p.lineTo(cx - s * 0.3, cy - s * 0.7)
    p.lineTo(cx + s, cy + s * 0.75)
    c.drawPath(p, stroke=1, fill=0)
    c.restoreState()


def numdot(c, cx, cy, n, r=14, fill=ACCENT):
    c.saveState()
    c.setFillColor(fill)
    c.circle(cx, cy, r, stroke=0, fill=1)
    c.restoreState()
    text(c, cx, cy - 5, str(n), "b", 14, hx("#0A0B10"), "c")


def arrow(c, x1, y1, x2, y2, color=FAINT, lw=1.6, head=7):
    import math
    c.saveState()
    c.setStrokeColor(color)
    c.setFillColor(color)
    c.setLineWidth(lw)
    ang = math.atan2(y2 - y1, x2 - x1)
    ex, ey = x2 - head * math.cos(ang), y2 - head * math.sin(ang)
    c.line(x1, y1, ex, ey)
    p = c.beginPath()
    p.moveTo(x2, y2)
    p.lineTo(ex + head * 0.55 * math.sin(ang), ey - head * 0.55 * math.cos(ang))
    p.lineTo(ex - head * 0.55 * math.sin(ang), ey + head * 0.55 * math.cos(ang))
    p.close()
    c.drawPath(p, stroke=0, fill=1)
    c.restoreState()


def logo(c, x, y, size=34):
    grad_round(c, x, y, size, size, size * 0.28, hx("#4C8DFF"), hx("#8B7BFF"))
    text(c, x + size / 2, y + size * 0.27, "B", "b", size * 0.55, colors.white, "c")


def page(c, n, glows=((1180, 640, 520),), eyebrow=None, title=None, title_size=38):
    c.setFillColor(BG)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    for gx, gy, gr in glows:
        glow(c, gx, gy, gr)
    if eyebrow:
        text(c, M, H - 64, eyebrow.upper(), "sb", 12, ACCENT, tracking=2.4)
    if title:
        for i, line in enumerate(title.split("\n")):
            text(c, M, H - 108 - i * title_size * 1.18, line, "b", title_size, TEXT)
    c.setStrokeColor(BORDER)
    c.setLineWidth(0.6)
    c.line(M, 46, W - M, 46)
    text(c, M, 27, "BharatAgent Studio  ·  Hackathon prototype", "r", 10.5, FAINT)
    text(c, W - M, 27, f"{n:02d} / {TOTAL:02d}", "sb", 10.5, FAINT, "r")


def bullets(c, x, ytop, w, items, size=17, gap=16, color=MUTED, dot=ACCENT):
    y = ytop
    for item in items:
        c.setFillColor(dot)
        c.circle(x + 4, y - size * 0.62, 3.6, stroke=0, fill=1)
        h = para(c, x + 22, y, w - 22, item, size, color)
        y -= h + gap
    return y


def card(c, x, y, w, h, fill=PANEL, border=BORDER, r=16):
    rrect(c, x, y, w, h, r, fill=fill, stroke=border, lw=0.9)


def caption(c, x, y, label, size=13, color=MUTED, anchor="l"):
    text(c, x, y, label, "r", size, color, anchor)


# ---------- pages ----------
def p_cover(c):
    page(c, 1, glows=((1050, 420, 640), (200, 120, 380)))
    logo(c, M, H - 98, 38)
    text(c, M + 50, H - 85, "BharatAgent Studio", "b", 19)
    text(c, M, H - 190, "AI FOR BHARAT  ·  HACKATHON PROTOTYPE", "sb", 12.5, ACCENT, tracking=2.6)
    text(c, M, H - 258, "Your own AI assistant,", "b", 50, TEXT)
    text(c, M, H - 318, "built in a sentence.", "b", 50, ACCENT)
    para(c, M, H - 358, 470, "Connect your documents and tools, ask in English, Telugu or Hindi, and get answers "
         "that cite their source, on free models.", 19, MUTED)
    x = M
    for label in ("Free models", "Cited answers", "Private by choice"):
        x += chip(c, x, 150, label) + 10
    x = M
    for label in ("English", "Telugu", "Hindi"):
        x += chip(c, x, 110, label, fill=hx("#1A1730"), color=ACCENT, border=hx("#34305A")) + 10
    shot(c, "builder-run-answer.png", 700, 250, 640, 12)
    shot(c, "new-approval-card.jpg", 640, 96, 440, 12)


def p_idea(c):
    page(c, 2, eyebrow="The idea", title="Colleges, clinics and small offices\nhave documents, not AI teams.")
    cols = [("Answers must be trusted", "Every sentence names the file and page it came from, and sentences the "
             "source does not support are removed.", GREEN),
            ("Language matters", "English, Telugu and Hindi, in their own script or typed in English letters, "
             "the way people text.", BLUE),
            ("Cost and privacy matter", "Free models, the cost in rupees on every answer, and a Local only mode "
             "that keeps files on the computer.", AMBER)]
    cw = (W - 2 * M - 2 * 24) / 3
    for i, (t, body, col) in enumerate(cols):
        x = M + i * (cw + 24)
        card(c, x, 270, cw, 190)
        c.setFillColor(col)
        c.roundRect(x + 24, 424, 34, 5, 2.5, stroke=0, fill=1)
        text(c, x + 24, 392, t, "b", 20)
        para(c, x + 24, 372, cw - 48, body, 15.5, MUTED)
    text(c, M, 226, "FROM IDEA TO ANSWER, IN FOUR STEPS", "sb", 11.5, FAINT, tracking=2)
    steps = [("Describe it", "one sentence"), ("Connect knowledge", "files, links, repos"),
             ("Ask in your language", "English, Telugu, Hindi"), ("Trust the answer", "cited, approved, costed")]
    sw = (W - 2 * M - 3 * 40) / 4
    for i, (a, b) in enumerate(steps):
        x = M + i * (sw + 40)
        grad_round(c, x, 110, sw, 82, 16, hx("#2A2554") if i % 2 == 0 else hx("#23284A"), hx("#1A1D33"))
        rrect(c, x, 110, sw, 82, 16, stroke=hx("#34305A"), lw=0.9)
        numdot(c, x + 30, 151, i + 1)
        text(c, x + 56, 156, a, "b", 17)
        text(c, x + 56, 134, b, "r", 13, MUTED)
        if i < 3:
            arrow(c, x + sw + 8, 151, x + sw + 32, 151, ACCENT, 1.8)


def p_how(c):
    page(c, 3, eyebrow="How it works", title="A pipeline you can see, and trust.")
    bw, bh, gap = 168, 64, 48
    x0 = (W - (5 * bw + 4 * gap)) / 2
    cy = 300
    labels = [("Input", "detects the language"), ("Guardrails", "empty, abuse, off-topic"),
              ("Router", "search, tool or direct"), ("Agent", "writes the cited answer"),
              ("Output", "answer, citations, cost")]
    xs = []
    for i, (a, b) in enumerate(labels):
        x = x0 + i * (bw + gap)
        xs.append(x)
        if a == "Agent":
            grad_round(c, x, cy - bh / 2, bw, bh, 14, hx("#4C3FB8"), hx("#7A4BD0"))
            rrect(c, x, cy - bh / 2, bw, bh, 14, stroke=ACCENT, lw=1.2)
        else:
            card(c, x, cy - bh / 2, bw, bh, PANEL2, BORDER, 14)
        text(c, x + bw / 2, cy + 6, a, "b", 17, TEXT, "c")
        text(c, x + bw / 2, cy - 14, b, "r", 10.8, MUTED if a != "Agent" else hx("#D9D3FF"), "c")
        if i < 4:
            arrow(c, x + bw + 6, cy, x + bw + gap - 6, cy, ACCENT, 1.8)
    ax = xs[3] + bw / 2
    # sources above
    text(c, ax - 305, 482, "YOUR KNOWLEDGE", "sb", 11, GREEN, tracking=2)
    src = ["PDF, Word, Excel, CSV", "Docs web pages", "GitHub repositories"]
    sx0 = ax - 305
    for i, s in enumerate(src):
        x = sx0 + i * 210
        card(c, x, 420, 190, 46, PANEL, hx("#1F5A47"), 12)
        text(c, x + 95, 438, s, "sb", 13, TEXT, "c")
        c.setStrokeColor(GREEN)
        c.setLineWidth(1.4)
        c.line(x + 95, 420, x + 95, 392)
    c.line(sx0 + 95, 392, sx0 + 2 * 210 + 95, 392)
    arrow(c, ax, 392, ax, cy + bh / 2 + 3, GREEN, 1.4)
    # tools below
    text(c, ax - 110, 246, "YOUR TOOLS", "sb", 11, AMBER, tracking=2)
    tl = [("Calculator", "exact arithmetic"), ("Orders system (MCP)", "actions need approval")]
    for i, (a, b) in enumerate(tl):
        x = ax - 110 + i * 232 - (0 if i == 0 else 0)
        card(c, x, 168, 214, 56, PANEL, hx("#5A4620"), 12)
        text(c, x + 107, 200, a, "sb", 13.5, TEXT, "c")
        text(c, x + 107, 181, b, "r", 11, AMBER if i else MUTED, "c")
    c.setStrokeColor(AMBER)
    c.setLineWidth(1.4)
    c.line(ax - 110 + 107, 224, ax - 110 + 107, 238)
    c.line(ax - 110 + 232 + 107, 224, ax - 110 + 232 + 107, 238)
    c.line(ax - 110 + 107, 238, ax - 110 + 232 + 107, 238)
    arrow(c, ax, 238, ax, cy - bh / 2 - 3, AMBER, 1.4)
    # model chain
    text(c, x0, 224, "FREE MODELS, WITH FALLBACK", "sb", 11, ACCENT, tracking=2)
    mx = x0
    for i, (a, col) in enumerate((("Groq  GPT-OSS 120B", GREEN), ("Gemini 2.5 Flash", BLUE), ("Qwen  local", AMBER))):
        w = tw(a, FONT["sb"], 13) + 30
        rrect(c, mx, 168, w, 40, 20, fill=PANEL2, stroke=col, lw=1.1)
        text(c, mx + w / 2, 183, a, "sb", 13, TEXT, "c")
        mx += w
        if i < 2:
            arrow(c, mx + 4, 188, mx + 28, 188, FAINT, 1.6)
            mx += 32
    para(c, x0, 148, 480, "If a model fails or its free quota runs out, the next one answers, and the answer says "
         "which one did.", 12.5, MUTED)
    text(c, M, 92, "Every stage reports live events, so the canvas lights up block by block while the answer is built.",
         "r", 13.5, MUTED)


def p_generate(c):
    page(c, 4, eyebrow="Headline feature", title="Describe it.\nGet a working agent.")
    bullets(c, M, 520, 470, [
        "One sentence in, a validated agent on the canvas in about two seconds.",
        "It picks the sources, tools, language, guardrails, role and example questions.",
        "It reuses documents already in the project and lists what is still to add.",
        "The model only fills in a small design; code compiles it, so it can never invent a block, a server or a write mode.",
    ], 16.5, 15)
    chip(c, M, 112, "about 2 s to a ready agent", fill=hx("#1A1730"), color=ACCENT, border=hx("#34305A"))
    chip(c, M + 220, 112, "always valid", fill=hx("#122A24"), color=GREEN, border=hx("#1F5A47"))
    shot(c, "new-generate-agent.jpg", 600, 150, 616, 12)
    caption(c, 600, 122, "Generated in one click: the agent, why each block was chosen, and questions to try.")


def p_builder(c):
    page(c, 5, eyebrow="Visual agent builder", title="Draw the pipeline.\nWatch it run.")
    iw = 800
    x0, y0 = 416, 112
    h = shot(c, "builder-run-answer.png", x0, y0, iw, 12)
    s = iw / 1440

    def mark(n, px, py):
        numdot(c, x0 + px * s, y0 + (900 - py) * s, n, 13)

    mark(1, 440, 310)
    mark(2, 850, 480)
    mark(3, 1395, 713)
    items = [("Drag in knowledge and tools", "PDFs, docs pages, repos, a calculator or an MCP tool, then draw a line to the Agent."),
             ("Every block lights up live", "Running, done, searched and cited, straight from the real events."),
             ("An answer you can check", "Citations, the tool result, model, tokens and cost.")]
    y = 500
    for i, (a, b) in enumerate(items):
        numdot(c, M + 14, y - 8, i + 1)
        text(c, M + 40, y - 2, a, "b", 16.5)
        h2 = para(c, M + 40, y - 14, 300, b, 13.5, MUTED)
        y -= h2 + 56
    text(c, x0, 86, "Telugu, Hindi and English questions all run through the same pipeline.", "r", 12.5, MUTED)


def p_trust(c):
    page(c, 6, eyebrow="Answers you can check", title="Cited, or it says\nit does not know.")
    shot(c, "p8-11-employee-chat.png", 560, 100, 656, 12)
    bullets(c, M, 520, 440, [
        "Every sentence ends with the file, page and chunk it came from.",
        "Each sentence is checked against its source; unsupported sentences are removed.",
        "No source? It says it does not know instead of guessing.",
        "Model, tokens and estimated cost are shown on every answer.",
    ], 16.5, 15)
    x = M
    x += chip(c, x, 118, "Cited from your sources", fill=hx("#122A24"), color=GREEN, border=hx("#1F5A47")) + 10
    chip(c, x, 118, "No API cost", fill=PANEL2, color=MUTED)


def p_lang(c):
    page(c, 7, eyebrow="Built for India", title="English, Telugu, Hindi,\neven typed in English letters.")
    wd = 548
    shot(c, "new-romanized-telugu.jpg", M, 150, wd, 12)
    shot(c, "new-hindi-agent-chat.jpg", M + wd + 56, 150, wd, 12)
    caption(c, M, 118, "Telugu typed in English letters gets an answer in the same style.", 13.5)
    caption(c, M + wd + 56, 118, "A Hindi agent answers in Hindi, citing the hostel rules.", 13.5)
    para(c, M, 92, 1100, "Telugu and Hindi in their own script are answered in that script. The agent that "
         "knows what it is also answers questions about BharatAgent itself.", 12.5, FAINT)


def p_safe(c):
    page(c, 8, eyebrow="Safe by design", title="Approval before an action.\nLimits before a bill.")
    wd = 360
    x = M
    items = [("new-approval-card.jpg", "Approve first", "An action that changes data waits for a click."),
             ("new-approval-denied.jpg", "Deny or ignore", "Nothing changes, and the agent says so."),
             ("new-spend-limit.jpg", "Spend limits", "Warn at 80%, stop cloud models at 100%.")]
    gap = (W - 2 * M - 3 * wd) / 2
    for i, (img, a, b) in enumerate(items):
        xi = M + i * (wd + gap)
        shot(c, img, xi, 178, wd, 12)
        text(c, xi, 142, a, "b", 17)
        para(c, xi, 130, wd, b, 13.5, MUTED)
    text(c, M, 70, "Only the person who asked can approve, and no answer within two minutes counts as no.",
         "r", 12.5, FAINT)


def p_models(c):
    page(c, 9, eyebrow="Free models, no stalls", title="It keeps answering,\nand shows what it costs.")
    chain = [("1", "Groq", "GPT-OSS 120B", GREEN, "main model"),
             ("2", "Gemini", "2.5 Flash", BLUE, "if Groq fails or runs out"),
             ("3", "Qwen", "local with Ollama", AMBER, "also for Local only")]
    y = 470
    for i, (n, a, b, col, note) in enumerate(chain):
        card(c, M, y - 70, 420, 66, PANEL, col, 14)
        numdot(c, M + 34, y - 37, n, 15, col)
        text(c, M + 64, y - 30, a + "  " + b, "b", 18)
        text(c, M + 64, y - 52, note, "r", 12.5, MUTED)
        if i < 2:
            arrow(c, M + 210, y - 74, M + 210, y - 100, FAINT, 1.6)
        y -= 108
    para(c, M, 160, 420, "Local only keeps every question and document on the computer: no cloud model is ever called.",
         14, MUTED)
    shot(c, "p8-16-usage.png", 556, 150, 660, 12)
    caption(c, 556, 120, "Tokens and estimated cost in rupees for every answer, by day, model and person.", 13.5)


def p_teams(c):
    page(c, 10, eyebrow="Built for teams", title="Shared knowledge,\nseparate by project.")
    wd = 360
    gap = (W - 2 * M - 3 * wd) / 2
    items = [("p8-10-shared-knowledge.png", "Knowledge, added once", "Everyone on the project asks about it."),
             ("p8-07-project-dashboard.png", "Projects and roles", "Contributors add, viewers ask, owners manage."),
             ("status.png", "System status", "Five local containers, models and tools at a glance.")]
    for i, (img, a, b) in enumerate(items):
        xi = M + i * (wd + gap)
        shot(c, img, xi, 232, wd, 12)
        text(c, xi, 196, a, "b", 17)
        para(c, xi, 184, wd, b, 13.5, MUTED)
    x = M
    for label in ("Company workspaces", "Invitations", "Private conversations", "Server-side access checks"):
        x += chip(c, x, 104, label) + 10


def p_vs(c):
    page(c, 11, eyebrow="Prototype and final product", title="What exists today,\nand what is left.")
    bx, by, bw = M, 505, W - 2 * M
    text(c, bx, by + 14, "Prototype covers about 60% of the final product's 48 requirements", "sb", 14, MUTED)
    rrect(c, bx, by - 16, bw, 12, 6, fill=PANEL2)
    grad_round(c, bx, by - 16, bw * 0.60, 12, 6)
    cw = (W - 2 * M - 40) / 2
    card(c, M, 92, cw, 372, PANEL, hx("#1F5A47"))
    text(c, M + 26, 430, "PROTOTYPE TODAY", "sb", 12, GREEN, tracking=2.2)
    done = ["Describe it, get an agent", "Visual builder with a live run", "Cited answers from your own files",
            "English, Telugu, Hindi, also in English letters", "Free models with automatic fallback",
            "Human approval for risky actions", "Spend limits and cost in rupees", "Teams, roles and shared projects"]
    y = 396
    for d in done:
        check(c, M + 38, y + 5, 7)
        text(c, M + 62, y, d, "r", 15.5, TEXT)
        y -= 38
    x2 = M + cw + 40
    card(c, x2, 92, cw, 372, PANEL, hx("#34305A"))
    text(c, x2 + 26, 430, "FINAL PRODUCT: STILL TO BUILD", "sb", 12, ACCENT, tracking=2.2)
    todo = ["Database connections with authentication, permissions and approved writes",
            "Sign in with GitHub and Google, and private repositories",
            "A model-driven agent that plans over several steps",
            "Web search, HTTP and your own MCP servers",
            "Published versions with history and compare",
            "Keyword and vector search with reranking",
            "Evals, audit log, API tokens, HTTPS and monitoring"]
    y = 404
    for d in todo:
        c.setStrokeColor(ACCENT)
        c.setLineWidth(1.6)
        c.circle(x2 + 40, y - 5, 5.5, stroke=1, fill=0)
        h = para(c, x2 + 62, y + 9, cw - 88, d, 14.5, TEXT, leading=19)
        y -= max(h, 20) + 15


def p_next(c):
    page(c, 12, eyebrow="Next", title="The 48-hour build.")
    para(c, M, 560, 900, "The same pipeline stays working at every step; each block ends with a commit.", 15.5, MUTED)
    unit = (W - 2 * M) / 24

    def lane(y, label, blocks):
        text(c, M, y + 92, label, "sb", 12, FAINT, tracking=2)
        x = M
        for hrs, a, b, col in blocks:
            w = hrs * unit
            grad_round(c, x + 1.5, y, w - 3, 78, 14, col[0], col[1])
            if a:
                text(c, x + 14, y + 48, a, "b", 15 if w > 200 else 13.5, colors.white)
            if b:
                text(c, x + 14, y + 26, b, "r", 11.5, hx("#E6E2FF"))
            x += w

    V = (hx("#4C3FB8"), hx("#6A4BD0"))
    G = (hx("#1C6B55"), hx("#2A8F72"))
    B = (hx("#2D4FA0"), hx("#3F6BD0"))
    A = (hx("#8A5F1C"), hx("#B07A25"))
    S = (hx("#2A2E40"), hx("#343950"))
    lane(380, "DAY 1  ·  HOURS 0 TO 24", [(1, "", "", S), (8, "Sign in with GitHub and Google", "private repos as knowledge", V),
                                         (8, "Database connections", "auth, permissions, SQL guard", V),
                                         (7, "Model-driven agent", "search, query, calculate", V)])
    lane(230, "DAY 2  ·  HOURS 24 TO 48", [(4, "Tools and MCP", "web, HTTP, your server", G), (5, "Versions", "publish, history, diff", B),
                                         (4, "Better search", "keyword + vector", B), (7, "Polish and demo", "data, script, tests", A),
                                         (4, "Buffer", "", S)])
    text(c, M, 150, "If time allows: audit log, API tokens and an evals page in the app.", "r", 13.5, FAINT)


def p_end(c):
    page(c, 13, glows=((300, 150, 500), (1150, 600, 560)))
    logo(c, M, H - 100, 38)
    text(c, M + 50, H - 87, "BharatAgent Studio", "b", 19)
    text(c, M, H - 176, "TRY IT", "sb", 12.5, ACCENT, tracking=2.6)
    text(c, M, H - 232, "One command to run it.", "b", 42)
    card(c, M, 300, 600, 150, hx("#0E1018"), BORDER, 14)
    for i, line in enumerate(["docker compose up -d --build", "docker compose exec ollama ollama pull bge-m3",
                              "scripts\\demo-setup.ps1"]):
        text(c, M + 24, 408 - i * 38, "$", "m", 14, ACCENT)
        text(c, M + 46, 408 - i * 38, line, "m", 14, TEXT)
    para(c, M, 272, 600, "Open http://localhost:3000. The demo setup creates an account, three documents and three "
         "agents: a Telugu clinic helper, a Hindi college helper and a pharmacy desk with approvals.", 14.5, MUTED)
    text(c, 760, 430, "BUILT WITH", "sb", 11.5, FAINT, tracking=2)
    x, y = 760, 386
    for label in ("React + React Flow", "FastAPI", "Postgres + pgvector", "Ollama: Qwen, bge-m3", "MCP tool server",
                  "Groq + Gemini", "Docker Compose"):
        wlab = tw(label, FONT["sb"], 12.5) + 26
        if x + wlab > W - M:
            x, y = 760, y - 40
        x += chip(c, x, y, label) + 10
    card(c, 760, 220, 456, 118, PANEL, BORDER, 14)
    text(c, 784, 300, "383 api tests · 26 web tests", "b", 17, GREEN)
    text(c, 784, 272, "all passing, including the database tests", "r", 13, MUTED)
    text(c, 784, 244, "Costs shown are estimates. Sample data is fictional.", "r", 12, FAINT)
    text(c, M, 150, "github.com/Vibers-42/BharatAgentic-studio", "sb", 17, ACCENT)
    text(c, M, 118, "Prototype today. Final product: docs/final-product/PRD.md", "r", 13.5, MUTED)


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(OUT), pagesize=(W, H))
    c.setTitle("BharatAgent Studio: showcase")
    c.setAuthor("BharatAgent Studio team")
    c.setSubject("Hackathon prototype overview")
    for fn in (p_cover, p_idea, p_how, p_generate, p_builder, p_trust, p_lang, p_safe, p_models, p_teams, p_vs,
               p_next, p_end):
        fn(c)
        c.showPage()
    c.save()
    print("wrote", OUT, f"({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    sys.exit(main())
