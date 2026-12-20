"""Generate the ready-made NEXORA AI CodeBharat 2026 pitch deck (.pptx)."""
from __future__ import annotations

from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# Brand Palette (Midnight Black + Violet + Cyan)
BG = RGBColor(0x07, 0x0A, 0x12)
CARD = RGBColor(0x0F, 0x16, 0x29)
CARD_ALT = RGBColor(0x15, 0x1E, 0x34)
BORDER = RGBColor(0x23, 0x30, 0x4E)
VIOLET = RGBColor(0x63, 0x5B, 0xFF)
CYAN = RGBColor(0x27, 0xC7, 0xD9)
GREEN = RGBColor(0x34, 0xD3, 0x99)
AMBER = RGBColor(0xFB, 0xBF, 0x24)
ROSE = RGBColor(0xFB, 0x71, 0x85)
WHITE = RGBColor(0xF8, 0xFA, 0xFC)
MUTED = RGBColor(0x94, 0xA3, 0xB8)

FONT = "Segoe UI"


def set_bg(slide, color=BG):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, x, y, w, h, fill=CARD, line=BORDER, line_pt=1.0, radius=True):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius:
        try:
            shp.adjustments[0] = 0.06
        except Exception:
            pass
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_pt)
    else:
        shp.line.fill.background()
    return shp


def add_text(slide, x, y, w, h, text, size=14, color=WHITE, bold=False, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.03)
    tf.margin_bottom = Inches(0.03)
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.bold = bold
    return tb


def add_bullets(slide, x, y, w, h, items, size=12.5, color=WHITE, space_after=6):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.06)
    tf.margin_right = Inches(0.06)
    tf.margin_top = Inches(0.04)
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        r = p.add_run()
        r.text = f"•  {item}"
        r.font.name = FONT
        r.font.size = Pt(size)
        r.font.color.rgb = color
    return tb


def add_header(slide, kicker, title, slide_num):
    add_text(slide, 0.65, 0.35, 9.0, 0.3, kicker.upper(), size=10, color=CYAN, bold=True)
    add_text(slide, 0.65, 0.60, 11.2, 0.6, title, size=26, color=WHITE, bold=True)
    # Accent bar
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.22), Inches(1.2), Inches(0.05))
    bar.fill.solid()
    bar.fill.fore_color.rgb = VIOLET
    bar.line.fill.background()
    # Footer
    add_text(slide, 0.65, 7.05, 8.0, 0.3, "NEXORA AI  ·  Team JINGALALA (CB26-010)  ·  CodeBharat 2026  ·  IIIT Dharwad", size=9, color=MUTED)
    add_text(slide, 11.8, 7.05, 0.9, 0.3, f"{slide_num} / 12", size=9, color=MUTED, align=PP_ALIGN.RIGHT)


def draw_nexora_mark(slide, x, y, scale=1.0):
    """Draw the geometric F continuous-path NEXORA AI mark using native crisp PPT shapes."""
    # Vertical violet stem
    stem = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y + 0.12 * scale), Inches(0.24 * scale), Inches(1.42 * scale))
    stem.fill.solid(); stem.fill.fore_color.rgb = VIOLET; stem.line.fill.background()
    # Middle violet branch
    mid = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x + 0.08 * scale), Inches(y + 0.72 * scale), Inches(0.76 * scale), Inches(0.22 * scale))
    mid.fill.solid(); mid.fill.fore_color.rgb = VIOLET; mid.line.fill.background()
    # Top cyan bar
    top = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x + 0.08 * scale), Inches(y + 0.08 * scale), Inches(0.82 * scale), Inches(0.22 * scale))
    top.fill.solid(); top.fill.fore_color.rgb = CYAN; top.line.fill.background()
    # Diamond execution head
    dia = slide.shapes.add_shape(MSO_SHAPE.DIAMOND, Inches(x + 0.76 * scale), Inches(y - 0.02 * scale), Inches(0.42 * scale), Inches(0.42 * scale))
    dia.fill.solid(); dia.fill.fore_color.rgb = CYAN; dia.line.fill.background()
    # Bottom cyan node
    bnode = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x - 0.05 * scale), Inches(y + 1.32 * scale), Inches(0.34 * scale), Inches(0.34 * scale))
    bnode.fill.solid(); bnode.fill.fore_color.rgb = CYAN; bnode.line.fill.background()
    # Middle AI core node
    mnode = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x - 0.06 * scale), Inches(y + 0.65 * scale), Inches(0.36 * scale), Inches(0.36 * scale))
    mnode.fill.solid(); mnode.fill.fore_color.rgb = CYAN; mnode.line.fill.background()
    mcore = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.04 * scale), Inches(y + 0.75 * scale), Inches(0.16 * scale), Inches(0.16 * scale))
    mcore.fill.solid(); mcore.fill.fore_color.rgb = VIOLET; mcore.line.fill.background()
    # Right decision dot
    rnode = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.70 * scale), Inches(y + 0.68 * scale), Inches(0.30 * scale), Inches(0.30 * scale))
    rnode.fill.solid(); rnode.fill.fore_color.rgb = WHITE; rnode.line.fill.background()
    rcore = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.78 * scale), Inches(y + 0.76 * scale), Inches(0.14 * scale), Inches(0.14 * scale))
    rcore.fill.solid(); rcore.fill.fore_color.rgb = VIOLET; rcore.line.fill.background()


def build_deck(out_path: Path) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ── SLIDE 1: TITLE ───────────────────────────────────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    # Subtle top glow strip
    glow = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.08))
    glow.fill.solid(); glow.fill.fore_color.rgb = VIOLET; glow.line.fill.background()

    draw_nexora_mark(s, 3.65, 2.35, scale=1.25)
    add_text(s, 5.25, 2.55, 4.0, 1.0, "NEXORA", size=54, color=WHITE, bold=True)
    ai_pill = add_rect(s, 8.75, 2.70, 1.15, 0.78, fill=VIOLET, line=None)
    add_text(s, 8.75, 2.73, 1.15, 0.72, "AI", size=34, color=WHITE, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    add_text(s, 5.28, 3.62, 5.2, 0.4, "F R O M   I N T E N T   T O   E X E C U T I O N .", size=13, color=CYAN, bold=True)

    add_text(
        s, 1.8, 4.48, 9.7, 0.8,
        "Autonomous Business Workflow Platform for CodeBharat 2026\nProblem Statement Sl No. 2 — The Unseen Machinery: Where Intent Goes to Wait",
        size=15, color=MUTED, align=PP_ALIGN.CENTER,
    )

    info = add_rect(s, 3.1, 5.55, 7.1, 0.9, fill=CARD, line=BORDER)
    add_text(s, 3.2, 5.70, 6.9, 0.3, "TEAM JINGALALA  ·  TEAM ID: CB26-010  ·  IIIT DHARWAD", size=12, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    add_text(s, 3.2, 6.02, 6.9, 0.3, "Sharanukumar I B  ·  Ashwini Chandavari  ·  Anusha B Kanavi  ·  Anupama Hadapad", size=11, color=MUTED, align=PP_ALIGN.CENTER)

    # ── SLIDE 2: THE PROBLEM ─────────────────────────────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "01 · Problem Understanding", "Where Employee Intent Goes to Wait", 2)

    add_rect(s, 0.65, 1.65, 5.8, 2.45, fill=CARD, line=ROSE)
    add_text(s, 0.95, 1.85, 5.2, 0.35, "Real-Life Story (From Phase 1)", size=14, color=ROSE, bold=True)
    add_text(
        s, 0.95, 2.28, 5.2, 1.5,
        "Rahul's laptop keeps crashing. He emails his manager:\n\"Can I get a new laptop worth ₹50,000?\"\n\nHis email sits unread in the inbox. No one knows which policy applies, who must approve next, or if the vendor is even allowed.",
        size=13.5, color=WHITE,
    )

    add_rect(s, 6.85, 1.65, 5.8, 2.45, fill=CARD, line=BORDER)
    add_text(s, 7.15, 1.85, 5.2, 0.35, "Why Companies Lose Days Every Week", size=14, color=CYAN, bold=True)
    add_bullets(s, 7.15, 2.30, 5.2, 1.6, [
        "Requests arrive as messy emails or chats with missing details.",
        "Rules live in PDFs/docs — people forget budgets or vendor blacklists.",
        "Approvals stall when a manager is on leave with no delegate.",
        "Nobody sees where the delay happened until work stops.",
    ], size=12.5)

    # 3 real stats from ps2_mock_company kit
    stats = [
        ("61.8 hrs", "Median Wait at Finance Approval", "Top internal bottleneck in 300 past cases", ROSE),
        ("54.4 hrs", "Median Vendor Delivery Time", "External wait separated from internal delays", CYAN),
        ("31 Requests", "Hidden Policy Traps in One Inbox", "Blacklists, splitting, leave & budget overruns", AMBER),
    ]
    for i, (num, lbl, sub, col) in enumerate(stats):
        bx = 0.65 + i * 4.1
        add_rect(s, bx, 4.45, 3.85, 1.95, fill=CARD_ALT, line=BORDER)
        add_text(s, bx + 0.25, 4.70, 3.35, 0.65, num, size=30, color=col, bold=True)
        add_text(s, bx + 0.25, 5.38, 3.35, 0.35, lbl, size=13, color=WHITE, bold=True)
        add_text(s, bx + 0.25, 5.75, 3.35, 0.45, sub, size=10.5, color=MUTED)

    # ── SLIDE 3: WHAT IT IS & WHY IT IS USED ─────────────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "02 · Our Solution", "What Is NEXORA AI — and Why Use It?", 3)

    add_rect(s, 0.65, 1.55, 12.0, 1.15, fill=CARD_ALT, line=VIOLET, line_pt=1.5)
    add_text(s, 0.95, 1.72, 11.4, 0.3, "ONE-LINE ANSWER", size=10, color=CYAN, bold=True)
    add_text(
        s, 0.95, 2.02, 11.4, 0.55,
        "NEXORA AI turns any plain-English employee request into a rule-checked, human-approved, tracked business workflow — in seconds.",
        size=15.5, color=WHITE, bold=True,
    )

    steps = [
        ("1", "Understand", "Groq AI reads messy emails & pulls out who, what, amount, and dept. If info is missing, it asks instead of guessing.", CYAN),
        ("2", "Check Rules", "Strict P01–P10 rule engine checks budget, vendors, quotes, splitting, leave & duties. Shows exact 'Why?' proof.", VIOLET),
        ("3", "Human Approves", "Sends to the right Manager, Finance, or Delegate inbox. Never spends money automatically.", GREEN),
        ("4", "Execute & Learn", "Issues mock PO, sends alerts, logs every click to SQLite, and spots slow steps with What-if fixes.", AMBER),
    ]
    for i, (num, title, desc, col) in enumerate(steps):
        bx = 0.65 + i * 3.07
        add_rect(s, bx, 3.05, 2.82, 2.6, fill=CARD, line=BORDER)
        badge = add_rect(s, bx + 0.25, 3.28, 0.52, 0.52, fill=col, line=None)
        add_text(s, bx + 0.25, 3.30, 0.52, 0.48, num, size=18, color=BG, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_text(s, bx + 0.25, 3.98, 2.35, 0.4, title, size=15, color=WHITE, bold=True)
        add_text(s, bx + 0.25, 4.42, 2.35, 1.05, desc, size=11.5, color=MUTED)

    add_rect(s, 0.65, 5.95, 12.0, 0.78, fill=CARD, line=GREEN)
    add_text(
        s, 0.95, 6.13, 11.4, 0.45,
        "WHY IT MATTERS:  Replaces lost emails with speed, stops fraud/policy mistakes early, keeps humans in charge, and proves every decision.",
        size=12.5, color=GREEN, bold=True, align=PP_ALIGN.CENTER,
    )

    # ── SLIDE 4: HOW IT WORKS (TECH ARCHITECTURE) ────────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "03 · Architecture & Stack", "Simple, Safe & Honest AI Architecture", 4)

    layers = [
        ("Frontend UI", "React 19 + TypeScript\nTailwind CSS v4 + Vite\nMidnight Black Theme\nRecharts Visuals", CYAN),
        ("FastAPI Backend", "Python 3 REST API\nRBAC Role Checks (403)\nValidation & Safe Routing\nCSV / PDF Exports", VIOLET),
        ("AI + Rule Split", "Groq (openai/gpt-oss-20b)\nreads & summarizes only.\nDeterministic Engine\nenforces P01–P10 rules.", GREEN),
        ("Storage & Tools", "SQLite (11 live tables)\n1,812+ persisted rows\nYAML Config Workflows\ntools_log.jsonl mock tools", AMBER),
    ]
    for i, (t, d, col) in enumerate(layers):
        bx = 0.65 + i * 3.07
        add_rect(s, bx, 1.85, 2.75, 2.45, fill=CARD, line=col, line_pt=1.5)
        add_text(s, bx + 0.2, 2.05, 2.35, 0.4, t, size=14.5, color=col, bold=True, align=PP_ALIGN.CENTER)
        add_text(s, bx + 0.2, 2.55, 2.35, 1.5, d, size=12, color=WHITE, align=PP_ALIGN.CENTER)
        if i < 3:
            arr = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(bx + 2.80), Inches(2.90), Inches(0.22), Inches(0.32))
            arr.fill.solid(); arr.fill.fore_color.rgb = MUTED; arr.line.fill.background()

    add_rect(s, 0.65, 4.70, 5.8, 1.9, fill=CARD_ALT, line=BORDER)
    add_text(s, 0.95, 4.90, 5.2, 0.35, "Why We Split AI and Rules", size=13.5, color=CYAN, bold=True)
    add_bullets(s, 0.95, 5.30, 5.2, 1.15, [
        "AI (Groq LLM) = great at reading messy English text.",
        "Rule Engine = 100% accurate math, budgets & blacklists.",
        "State Machine = guarantees a human signs off on money.",
    ], size=12)

    add_rect(s, 6.85, 4.70, 5.8, 1.9, fill=CARD_ALT, line=BORDER)
    add_text(s, 7.15, 4.90, 5.2, 0.35, "Zero-Code Extensibility", size=13.5, color=VIOLET, bold=True)
    add_bullets(s, 7.15, 5.30, 5.2, 1.15, [
        "Laptop Procurement AND Vendor Onboarding work live.",
        "New workflows added using YAML files — no code rewrite.",
        "Graceful local fallback if internet or LLM key is offline.",
    ], size=12)

    # ── SLIDE 5: WORKING PRODUCT OVERVIEW ────────────────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "04 · Built & Running Live", "Key Pages Judges Can Click Right Now", 5)

    pages = [
        ("Submit Request", "Plain-English intake, 3 one-click samples, Groq extraction, Risk Score & Duplicate Detection."),
        ("Hackathon Inbox (31)", "Full Meridian Components kit (R001–R031), batch Analyze All, P01–P10 checks & Mock PO."),
        ("Approver Inbox", "Role Switcher (Employee/Manager/Finance/Procurement/Admin), required reject reason & Override."),
        ("AI Command Center", "Live event stream filtered by department, request ID & action type."),
        ("Workflow Visualizer", "Clickable step nodes showing owner, status, timestamps, SLA & policy links."),
        ("Escalation Center", "Detects overdue tasks & notifies backup approvers without bypassing human sign-off."),
        ("What-if Simulator", "Interactive sliders replaying real history — read-only, never edits real data."),
        ("Audit Log & Live DB", "Append-only UTC trail + CSV/PDF export + Supabase-style live SQLite table viewer."),
    ]
    for idx, (name, desc) in enumerate(pages):
        col = idx % 2
        row = idx // 2
        bx = 0.65 + col * 6.15
        by = 1.65 + row * 1.28
        add_rect(s, bx, by, 5.88, 1.1, fill=CARD, line=BORDER)
        add_text(s, bx + 0.25, by + 0.16, 5.4, 0.3, name, size=13.5, color=CYAN if col == 0 else VIOLET, bold=True)
        add_text(s, bx + 0.25, by + 0.48, 5.4, 0.52, desc, size=11, color=WHITE)

    # ── SLIDE 6: REAL COMPANY KIT CATCHES ────────────────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "05 · Smart Policy Protection", "Real Traps Caught in Meridian Components Kit", 6)

    cases = [
        ("R005 & R028", "Blacklisted Vendor", "Apex IT Traders blocked automatically (even after ownership change claim). Procurement E14 notified.", ROSE),
        ("R009 + R010", "Purchase Splitting", "Two ₹22,000 orders by Engineering within 7 days flagged together as ₹44,000 under P-05.", AMBER),
        ("R004", "Incomplete Onboarding", "Shree Ganesh Traders placed on hold — GST, PAN & bank proof required before any order.", AMBER),
        ("R011", "IT Security Review", "DataSafe Analytics for HR data automatically adds IT Manager E08 security review gate.", CYAN),
        ("R017", "High-Value & Leave Gap", "₹5,50,000 request triggers 4 gates, budget overrun & alerts Director E12 is on leave with no delegate.", ROSE),
        ("R014 & R031", "Not Duplicate POs", "R014 answered as a policy question; R031 linked as follow-up to R001 with zero duplicate order.", GREEN),
    ]
    for i, (rid, title, desc, col) in enumerate(cases):
        c = i % 3
        r = i // 3
        bx = 0.65 + c * 4.1
        by = 1.75 + r * 2.42
        add_rect(s, bx, by, 3.85, 2.15, fill=CARD, line=col, line_pt=1.3)
        add_text(s, bx + 0.22, by + 0.20, 3.4, 0.3, rid, size=11.5, color=col, bold=True)
        add_text(s, bx + 0.22, by + 0.52, 3.4, 0.35, title, size=14.5, color=WHITE, bold=True)
        add_text(s, bx + 0.22, by + 0.95, 3.4, 1.0, desc, size=11.5, color=MUTED)

    # ── SLIDE 7: REAL ANALYTICS (300 PAST CASES) ─────────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "06 · Process Mining (300 Real Cases)", "Where Time Is Actually Lost — Verified Data", 7)

    add_rect(s, 0.65, 1.65, 7.1, 4.85, fill=CARD, line=BORDER)
    add_text(s, 0.95, 1.88, 6.5, 0.35, "Median Waiting Time per Step (2,475 Rows · past_cases.csv)", size=13, color=WHITE, bold=True)

    bars = [
        ("Finance Approval (Internal)", 61.8, ROSE, 1.0),
        ("Vendor Delivery (External)", 54.4, CYAN, 0.88),
        ("Dept Head Approval", 28.0, VIOLET, 0.45),
        ("Quote Collection", 16.5, VIOLET, 0.27),
        ("Budget Check", 11.2, VIOLET, 0.18),
        ("Line Manager Approval", 8.4, GREEN, 0.14),
    ]
    for i, (lbl, hrs, col, pct) in enumerate(bars):
        by = 2.48 + i * 0.64
        add_text(s, 0.95, by, 2.75, 0.35, lbl, size=11, color=WHITE)
        track = add_rect(s, 3.72, by + 0.06, 3.15, 0.22, fill=CARD_ALT, line=None, radius=False)
        fill_bar = add_rect(s, 3.72, by + 0.06, max(0.2, 3.15 * pct), 0.22, fill=col, line=None, radius=False)
        add_text(s, 6.94, by, 0.72, 0.35, f"{hrs:.1f}h", size=10.5, color=col, bold=True)

    add_rect(s, 8.1, 1.65, 4.55, 2.3, fill=CARD_ALT, line=CYAN)
    add_text(s, 8.4, 1.85, 4.0, 0.35, "Key Insight (Honest Split)", size=14, color=CYAN, bold=True)
    add_text(
        s, 8.4, 2.28, 4.0, 1.4,
        "We separate INTERNAL approval delays (what the company can fix) from EXTERNAL vendor shipping delays.\n\nInternal Finance approval alone loses 61.8 hours (median) per case!",
        size=12, color=WHITE,
    )

    add_rect(s, 8.1, 4.20, 4.55, 2.3, fill=CARD_ALT, line=GREEN)
    add_text(s, 8.4, 4.40, 4.0, 0.35, "What-If Fix Impact (Sample Replay)", size=14, color=GREEN, bold=True)
    add_text(
        s, 8.4, 4.82, 4.0, 1.4,
        "Raising Finance threshold (₹30k → ₹45k tier) + delegate auto-escalation at 75% SLA:\n\n•  Breach rate drops: 86.8% → 15.8%\n•  Read-only simulation — zero fake DB edits",
        size=12, color=WHITE,
    )

    # ── SLIDE 8: PHASE 2 STARTUP 1-PAGE (SECTION P) ──────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "07 · Phase 2 Startup Brief (Section P)", "Startup 1-Page Summary (Simple & Honest)", 8)

    items = [
        ("First Paying Customer", "50–250 employee IT / manufacturing SMB in Hubballi-Dharwad or Bengaluru spending ₹10L–₹50L/month."),
        ("Proof of Problem", "Built from real inbox-stall pain; customer interviews planned right after hackathon (honestly: not yet done)."),
        ("Solution in One Line", "Turns email/chat requests into rule-checked, human-approved workflows with live bottleneck fixes."),
        ("Why Now", "Fast low-cost LLMs (Groq) finally understand messy requests; SMBs still run approvals on WhatsApp & email."),
        ("Pricing (Assumption)", "₹9,999/month per company (up to 100 staff) — much cheaper than ERP suites like SAP Ariba."),
        ("First 10 Customers", "Direct demos to local Karnataka SMEs, college incubators (IIIT-D network), and CA/finance consultants."),
        ("Competitors & Edge", "Email/WhatsApp (no rules), SAP/Zoho (heavy setup). Our edge: plain-English + YAML policies + bottleneck mining."),
        ("12-Month Plan", "M1–3: Email/Slack plugins · M4–6: 5 live SME pilots · M7–12: Multi-workflow SaaS + paid launch."),
        ("Biggest Risk", "SMEs resisting workflow change — solved by keeping WhatsApp/email intake instead of forcing new forms."),
    ]
    for idx, (k, v) in enumerate(items):
        c = idx % 3
        r = idx // 3
        bx = 0.65 + c * 4.1
        by = 1.62 + r * 1.72
        add_rect(s, bx, by, 3.85, 1.52, fill=CARD, line=BORDER)
        add_text(s, bx + 0.2, by + 0.14, 3.45, 0.3, k, size=12, color=CYAN, bold=True)
        add_text(s, bx + 0.2, by + 0.48, 3.45, 0.95, v, size=10.8, color=WHITE)

    # ── SLIDE 9: DEDICATED BUSINESS SLIDE (SECTION Q) ────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "08 · Business Model (Section Q Required)", "Market, Revenue, Break-Even & 90-Day Plan", 9)

    add_rect(s, 0.65, 1.65, 5.8, 2.35, fill=CARD, line=VIOLET)
    add_text(s, 0.95, 1.85, 5.2, 0.35, "1. Market Size (Explicit Assumptions)", size=13.5, color=VIOLET, bold=True)
    add_bullets(s, 0.95, 2.28, 5.2, 1.55, [
        "TAM: ~1,00,000+ mid-sized Indian companies × ₹1.2L/yr ≈ ₹1,200 Cr/yr (assumption).",
        "SAM: ~15,000 tech/manufacturing SMBs (50–500 staff) ≈ ₹180 Cr/yr.",
        "SOM (Year 1): 50 paying SMBs ≈ ₹60L ARR target.",
    ], size=12)

    add_rect(s, 6.85, 1.65, 5.8, 2.35, fill=CARD, line=CYAN)
    add_text(s, 7.15, 1.85, 5.2, 0.35, "2. Revenue Model", size=13.5, color=CYAN, bold=True)
    add_bullets(s, 7.15, 2.28, 5.2, 1.55, [
        "Starter: ₹4,999/mo (up to 40 employees, 2 workflows).",
        "Growth: ₹9,999/mo (up to 150 employees, unlimited YAML workflows).",
        "Optional onboarding fee: ₹15,000 one-time policy setup.",
    ], size=12)

    add_rect(s, 0.65, 4.25, 5.8, 2.3, fill=CARD_ALT, line=GREEN)
    add_text(s, 0.95, 4.45, 5.2, 0.35, "3. Break-Even Calculation (Honest Math)", size=13.5, color=GREEN, bold=True)
    add_text(
        s, 0.95, 4.88, 5.2, 1.45,
        "Est. monthly fixed cost (cloud + AI API + lean ops):\n₹1,50,000 / month  (assumption)\n\nAt ₹9,999/mo per company:\n→  Break-even = 16 paying customers\n    (₹1,59,984/mo gross revenue)",
        size=12, color=WHITE,
    )

    add_rect(s, 6.85, 4.25, 5.8, 2.3, fill=CARD_ALT, line=AMBER)
    add_text(s, 7.15, 4.45, 5.2, 0.35, "4. Next 90-Day Execution Plan", size=13.5, color=AMBER, bold=True)
    add_bullets(s, 7.15, 4.88, 5.2, 1.45, [
        "Days 1–30: Interview 15 SMB finance managers; connect Gmail & Slack.",
        "Days 31–60: Deploy free pilot with 3 local companies (real feedback).",
        "Days 61–90: Add Postgres + SSO auth; close first 2 paid annual plans.",
    ], size=12)

    # ── SLIDE 10: WHERE WE SEE NEXORA AI IN 5 YEARS ──────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "09 · 5-Year Vision", "Where Will NEXORA AI Be in 5 Years?", 10)

    roadmap = [
        ("TODAY", "Hackathon Prototype", "TRL 4 · Working End-to-End", "Procurement & Vendor Onboarding, Groq + P01–P10 rules, 300-case mining, Live SQLite Explorer.", CYAN),
        ("YEAR 1", "SME Launch (India)", "10–50 Paying Companies", "Plug into Gmail, Outlook, WhatsApp, Slack & Tally/Zoho Books. Live HR, travel & IT workflows.", VIOLET),
        ("YEARS 2–3", "Self-Improving Ops AI", "500+ Companies · Series A", "Learns delays automatically, recommends policy updates, supports regional Indian languages & voice.", AMBER),
        ("YEAR 5", "Autonomous Ops OS", "Enterprise Standard", "The invisible backbone running procurement, compliance & finance globally — with humans in final control.", GREEN),
    ]
    for i, (yr, title, sub, desc, col) in enumerate(roadmap):
        bx = 0.65 + i * 3.07
        add_rect(s, bx, 1.95, 2.82, 3.65, fill=CARD, line=col, line_pt=1.5)
        pill = add_rect(s, bx + 0.22, 2.20, 1.35, 0.36, fill=col, line=None)
        add_text(s, bx + 0.22, 2.22, 1.35, 0.32, yr, size=10.5, color=BG, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_text(s, bx + 0.22, 2.82, 2.38, 0.45, title, size=15.5, color=WHITE, bold=True)
        add_text(s, bx + 0.22, 3.28, 2.38, 0.35, sub, size=11, color=col, bold=True)
        add_text(s, bx + 0.22, 3.80, 2.38, 1.55, desc, size=11.5, color=MUTED)

    add_rect(s, 0.65, 5.95, 12.0, 0.72, fill=CARD_ALT, line=BORDER)
    add_text(
        s, 0.95, 6.13, 11.4, 0.38,
        "In 5 years, nobody should ask \"Who approved my email?\" — NEXORA AI handles the waiting while humans make the smart decisions.",
        size=12.5, color=WHITE, bold=True, align=PP_ALIGN.CENTER,
    )

    # ── SLIDE 11: RISKS, SAFETY & TRL ────────────────────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "10 · Honesty, Safety & Readiness", "Risks, Human Safety & TRL Level", 11)

    add_rect(s, 0.65, 1.70, 5.8, 2.4, fill=CARD, line=BORDER)
    add_text(s, 0.95, 1.92, 5.2, 0.35, "Top 3 Risks & Our Fallbacks", size=14, color=ROSE, bold=True)
    add_bullets(s, 0.95, 2.35, 5.2, 1.6, [
        "AI API down / rate limit → Automatic local rule-based NLP fallback.",
        "AI hallucinating a rule → Only deterministic engine enforces policies.",
        "Slow adoption → Keep email/chat input; no heavy ERP retraining.",
    ], size=12)

    add_rect(s, 6.85, 1.70, 5.8, 2.4, fill=CARD, line=GREEN)
    add_text(s, 7.15, 1.92, 5.2, 0.35, "Built-In Safety & Privacy", size=14, color=GREEN, bold=True)
    add_bullets(s, 7.15, 2.35, 5.2, 1.6, [
        "100% synthetic company data (zero real personal data used).",
        "API keys stored only in gitignored backend .env — never frontend.",
        "Self-approval blocked (403), PO needs named human, read-only DB view.",
    ], size=12)

    add_rect(s, 0.65, 4.40, 12.0, 2.1, fill=CARD_ALT, line=VIOLET)
    add_text(s, 0.95, 4.62, 11.4, 0.35, "Honest Technology Readiness Level: TRL 4 (Validated in Lab)", size=14, color=CYAN, bold=True)
    add_bullets(s, 0.95, 5.05, 11.4, 1.25, [
        "19/19 Meridian Company Kit tests PASSED (R001–R031 + 300 real past cases).",
        "20/20 Core FlowSense platform tests PASSED (live Groq, fallback, RBAC, What-if).",
        "Production React + Vite + TypeScript build PASSED with 0 errors. Next step: TRL 5 real-company pilot!",
    ], size=12)

    # ── SLIDE 12: TEAM & CLOSING ─────────────────────────────────────────────
    s = prs.slides.add_slide(blank)
    set_bg(s)
    add_header(s, "11 · Team JINGALALA (CB26-010)", "Meet the Team & Live Demo Ready", 12)

    members = [
        ("SHARANUKUMAR I B", "3rd Year", "Architecture, Backend & Live Demo"),
        ("ASHWINI CHANDAVARI", "3rd Year", "Policy Engine, Rules & Testing"),
        ("ANUSHA B KANAVI", "3rd Year", "Frontend UI, UX & Visualizer"),
        ("ANUPAMA HADAPAD", "2nd Year", "Data Analytics, Research & Pitch"),
    ]
    for i, (name, yr, role) in enumerate(members):
        bx = 0.65 + i * 3.07
        add_rect(s, bx, 1.95, 2.82, 2.15, fill=CARD, line=BORDER)
        av = add_rect(s, bx + 1.01, 2.22, 0.8, 0.8, fill=VIOLET if i % 2 == 0 else CYAN, line=None)
        add_text(s, bx + 1.01, 2.26, 0.8, 0.72, name[0], size=26, color=BG if i % 2 == 1 else WHITE, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_text(s, bx + 0.15, 3.16, 2.52, 0.35, name, size=11.5, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
        add_text(s, bx + 0.15, 3.48, 2.52, 0.25, yr, size=10, color=CYAN, align=PP_ALIGN.CENTER)
        add_text(s, bx + 0.15, 3.74, 2.52, 0.3, role, size=9.5, color=MUTED, align=PP_ALIGN.CENTER)

    add_rect(s, 0.65, 4.55, 12.0, 1.95, fill=CARD_ALT, line=VIOLET, line_pt=1.5)
    add_text(s, 0.95, 4.82, 11.4, 0.55, "Thank You! Ready for Live Demo & Questions", size=24, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    add_text(s, 0.95, 5.42, 11.4, 0.4, "NEXORA AI  —  From Intent to Execution.", size=14, color=CYAN, bold=True, align=PP_ALIGN.CENTER)
    add_text(s, 0.95, 5.88, 11.4, 0.35, "Live Demo: http://localhost:5173   ·   API Docs: http://127.0.0.1:8000/docs   ·   Team CB26-010 (JINGALALA)", size=11, color=MUTED, align=PP_ALIGN.CENTER)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    print(f"SAVED: {out_path} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    build_deck(Path(__file__).resolve().parent.parent / "NEXORA_AI_Pitch_Deck.pptx")
