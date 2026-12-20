# FlowSense — Autonomous Business Workflow Platform

FlowSense turns plain-English employee requests into **policy-checked, risk-scored, human-governed, and fully auditable** business workflows — complete with bottleneck process mining and a live What-If policy simulator.

> **Mock Environment:** Email, Slack notifications, ERP purchase orders, and vendor registry tools are simulated locally and persisted in SQLite with UTC timestamps.

---

## Architecture

```mermaid
flowchart LR
    U["User / Approver (React + Vite + Tailwind)"] --> API["FastAPI Backend"]
    API --> LLM["Gemini 3.8 Flash (Intent & JSON Extraction)"]
    API --> RAG["Policy RAG Engine (Embeddings + BM25/TF-IDF)"]
    RAG --> POL["/policies/*.json (POL-001 to POL-008)"]
    API --> SMART["Smart Layer (Risk Score · Duplicate Detection · Delay Prediction)"]
    API --> WF["Workflow Compiler (Safe AST)"]
    WF --> CFG["/workflows/*.yaml (Zero-Code Configs)"]
    API --> SM["Deterministic State Machine (Strict HITL Pause)"]
    SM --> TOOLS["Mock Tools (Email · Slack · ERP PO · Budget · Security)"]
    SM --> DB[("SQLite (requests, steps, decisions, events, tool_logs)")]
    DB --> PM["Process Mining & What-If Simulator"]
    PM --> UI2["Insights · Decision Trail · Audit Log (CSV/PDF)"]
```

---

## Why Each Technology Was Chosen

| Layer | Choice | Justification |
|---|---|---|
| **Intent Extraction** | **Gemini 3.8 Flash (`google-genai`)** | LLMs excel at messy natural-language requests, identifying missing fields, and drafting natural follow-up questions — with a deterministic regex fallback so demos never break offline. |
| **Policy Evaluation** | **Hybrid RAG (Embeddings + TF-IDF) + Rule Evaluator** | Retrieving exact policy clauses grounds every decision in auditable text (`policy_id`, `clause_id`, verbatim quote) rather than hallucinated rules. |
| **Execution** | **Deterministic State Machine + YAML Configs** | Financial commitments **must never rely on LLM autonomy**. A strict state machine guarantees HITL pauses (`POL-006`), repeatable tool calls, and safe Admin overrides. |
| **Optimization** | **Process Mining on SQLite Event Logs** | Timestamped transitions let us compute real avg/p90 wait times, SLA breach rates, similarity-weighted delay prediction, and live **What-If policy replay** directly on historical data. |

---

## Key Features

### Trust & Explainability
- **Decision Trail Panel** on every workflow timeline linking each step to `policy_id`, `clause_id`, exact clause text, and plain-English reasoning.
- **Full Audit Log Page (`/audit`)** filterable by request ID, actor, action, and keyword search, with **CSV Export** and **Print-to-PDF Export**.
- **"Why?" Modal** on every decision and step showing matched policy evidence and RAG retrieval score.

### Human Oversight & Role-Based Governance
- **Navbar Role Switcher** (`Employee`, `Manager`, `Finance`, `Admin`) — Inbox dynamically filters to show only gates owned by that role.
- **Approval / Reject / Admin Override Modal** — Optional comment for approvals, **mandatory reason** for rejections (enforced client + server side), and an Admin-only **Override with Justification** logged permanently as `admin_override`.
- **POL-006 Guarantee** — Financial commitments always pause for human sign-off; low-risk requests are fast-tracked for SLA priority but never auto-approved.

### Smart Features
- **Risk Score (Low / Medium / High)** based on amount, urgency, vendor approval status, and department budget utilization.
- **Duplicate / Similar Request Detection** surfacing past matches (e.g., *"A similar MacBook Pro request was approved 5 days ago"*).
- **Auto-Escalation Simulation** — Simulates SLA breach, notifies the configured delegate approver via mock Slack + Email, and logs `auto_escalated`.
- **What-If Policy Simulator** on Insights — Slide Finance threshold, target SLA, and auto-escalation % to replay historical requests and see time saved + new breach rate live.
- **Bottleneck Cards + "Apply Suggestion"** — Updates `workflows/procurement.yaml` (and aligns `POL-001`) directly from the UI and logs `config_updated` to the Audit Log.

### Polish
- Global **Mock Environment** badge in the header.
- Global error/success **Toast notifications**, loading skeletons, and empty states across all pages.
- Mobile-first touch-friendly **Approver Inbox**.
- **3 One-Click Sample Requests** on Submit Request: **Laptop**, **Software License**, and **Vendor Onboarding**.

---

## Local Setup (One Command Each)

### Prerequisites
- Python 3.11+
- Node.js 20+

### 1. Backend
```bash
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
```
SQLite (`backend/flowsense.db`) is automatically created and seeded with 52 historical requests + 3 live Inbox items on startup.

Useful commands:
```bash
python -m backend.seed --reset   # Reset & re-seed fresh demo data
python -m backend.smoke_test     # Verify all API routes, roles, risk, audit & what-if
```

### 2. Frontend
```bash
cd frontend && npm install && npm run dev
```
Open **http://localhost:5173** and click **Run Demo**.

---

## Deployment (Render + Vercel)

- **Backend (`render.yaml`)**: Blueprint deploys `flowsense-api` with `pip install -r backend/requirements.txt` and `uvicorn backend.main:app --host 0.0.0.0 --port $PORT` (health check: `/health`).
- **Frontend (`frontend/vercel.json`)**: SPA rewrite configured for React Router. Set Vercel **Root Directory** to `frontend`, build command `npm run build`, output directory `dist`.

### Environment Variables

| Scope | Variable | Default | Purpose |
|---|---|---|---|
| Backend | `GEMINI_API_KEY` | *(empty)* | Live Gemini extraction & embeddings (falls back gracefully if unset) |
| Backend | `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model ID |
| Backend | `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Embedding model for RAG policy search |
| Backend | `FLOWSENSE_DB_PATH` | `backend/flowsense.db` | SQLite database file path |
| Backend | `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| Backend | `ALLOW_VERCEL_PREVIEWS` | `true` | Allows `https://*.vercel.app` preview origins |
| Frontend | `VITE_API_BASE_URL` | `/api` | Deployed Render API URL in production |

---

## Demo Script
See [DEMO_SCRIPT.md](./DEMO_SCRIPT.md) for the crisp 2-minute hackathon judging walkthrough.
