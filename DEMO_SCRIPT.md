# FlowSense — 2-Minute Hackathon Demo Script

**Runtime:** 2:00  
**Setup:** Backend on `:8000`, Frontend on `:5173`, database freshly seeded (`python -m backend.seed --reset`), Role set to **Admin**.

---

### [0:00 – 0:20] Intake, Risk Score & Duplicate Detection
- **Open on:** Submit Request (`/`). Point out the **Mock Environment** badge in the top bar.
- **Say:** "FlowSense converts plain-English requests into policy-governed, risk-scored workflows — without ever letting an LLM spend money autonomously."
- **Click:** **Laptop Request** one-click sample (or **Software License** to show Low Risk **Fast-Track** that still pauses for human sign-off!).
- **Highlight:** Extracted JSON, **Risk Score** pill, **Similar Historical Request** alert (*"A similar MacBook Pro request was approved X days ago"*), and **Predicted Stall Risk**.

### [0:20 – 0:45] Run Demo & Explainable Decision Trail
- **Click:** Top-right **Run Demo** button.
- **Show:** Opens the live timeline paused **Delayed (SLA Breach)** at **Finance Controller Approval** (`TechBazaar Reseller`, `$3,899`, Engineering).
- **Click:** **Decision Trail** tab.
- **Say:** "Every single step maps to a policy ID, clause ID, verbatim clause text, and plain-English reasoning — zero black-box AI decisions."

### [0:45 – 1:10] Role Switcher, Mobile Inbox & Admin Override
- **Click:** **Approver Inbox**.
- **Switch Role dropdown:** `Employee` (0 gates) → `Manager` (Manager/IT gates) → `Finance` (only Finance gate!).
- **Resize briefly** (or show phone width) to highlight the touch-friendly cards.
- **Switch Role to `Admin`** → click **Approve** or **Reject** (point out reject requires a reason!) or **Admin Override with Justification** on one item, and watch the toast confirm it.
- **Say:** "Roles see only their own queue. Rejections require reasons, and Admin overrides are permanently logged with justification."

### [1:10 – 1:40] Bottleneck Insights, What-If Simulator & Apply Suggestion
- **Click:** **Insights**.
- **Show:** **Finance Controller Approval** highlighted in red (`~46h` avg vs `17.2h` effective SLA, `~89%` breach rate).
- **Drag the Finance Threshold slider** from `$3,000` → `$4,500` in the **What-If Policy Simulator**.
- **Say:** "Replaying real historical data shows raising the threshold cuts Finance breaches from ~89% to ~16% and saves ~40 hours per request."
- **Click:** **Apply Suggestion to Workflow Config** → toast confirms `workflows/procurement.yaml` updated live!

### [1:40 – 2:00] Immutable Audit Log & Zero-Code Config
- **Click:** **Audit Log** → filter by `admin_override` or `config_updated` → point to **Export CSV** and **Export PDF**.
- **Flash Policy Explorer → Workflow YAML (2)** to show **Vendor Onboarding** runs with zero code changes.
- **Close:** "Intent from Gemini, explainability from RAG, safety from a deterministic state machine, and continuous optimization from process mining."
