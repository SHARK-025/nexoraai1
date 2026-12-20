from __future__ import annotations

import csv
import io
import json
import uuid
from contextlib import asynccontextmanager
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from backend.analytics import compute_insights, predict_delay
from backend.config import ALLOW_VERCEL_PREVIEWS, CORS_ORIGINS, GEMINI_API_KEY, GEMINI_MODEL, GROQ_API_KEY, GROQ_MODEL, POLICIES_DIR, WORKFLOWS_DIR
from backend.database import db_session, init_db, log_event, utc_now_iso
from backend.employee_directory import EMPLOYEES
from backend.groq_client import get_groq_status, groq_chat
from backend.kit_routes import router as kit_router
from backend.db_explorer_routes import router as db_router
from backend.execution_engine import (
    admin_override_step,
    advance_workflow,
    approve_step,
    reject_step,
    request_more_info_step,
    simulate_step_delay,
)
from backend.llm_extractor import extract_request_fields
from backend.models import (
    AdminOverridePayload,
    ApplySuggestionPayload,
    ApprovalActionPayload,
    CreateRequestPayload,
    PredictDelayPayload,
    ReplyRequestPayload,
    RequestInfoPayload,
    SimulateDelayPayload,
    WhatIfPayload,
)
from backend.policy_engine import policy_engine
from backend.seed import seed_database
from backend.smart_features import (
    build_decision_trail,
    compute_risk_score,
    compute_what_if_simulation,
    detect_similar_requests,
    get_budget_for_request,
    role_matches_step,
)
from backend.workflow_generator import generate_workflow_steps
from backend.workflow_loader import get_workflow, load_all_workflows


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    seed_database(reset=False)
    yield


app = FastAPI(
    title="NEXORA AI API",
    description="Autonomous Business Workflow Platform with Gemini Extraction, Policy RAG, HITL Approvals, and Bottleneck Insights",
    version="1.0.0",
    lifespan=lifespan,
)

cors_kwargs: dict[str, Any] = {
    "allow_origins": CORS_ORIGINS,
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
}
if ALLOW_VERCEL_PREVIEWS:
    cors_kwargs["allow_origin_regex"] = r"https://.*\.vercel\.app$"

app.add_middleware(CORSMiddleware, **cors_kwargs)
app.include_router(kit_router)
app.include_router(db_router)


def _serialize_request_summary(row: Any) -> dict[str, Any]:
    r = dict(row)
    return {
        "id": r["id"],
        "workflow_id": r["workflow_id"],
        "workflow_name": r["workflow_name"],
        "raw_text": r["raw_text"],
        "status": r["status"],
        "item": r["item"],
        "vendor": r["vendor"],
        "amount": r["amount"],
        "urgency": r["urgency"],
        "requester": r["requester"],
        "department": r["department"],
        "justification": r["justification"],
        "extraction_mode": r["extraction_mode"],
        "missing_fields": json.loads(r["missing_fields_json"] or "[]"),
        "follow_up_question": r["follow_up_question"],
        "is_demo": bool(r["is_demo"]),
        "is_historical": bool(r["is_historical"]),
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
        "completed_at": r["completed_at"],
    }


def _fetch_request_detail(request_id: str) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Request '{request_id}' not found")
        base = _serialize_request_summary(row)
        base["extracted"] = json.loads(row["extracted_json"] or "{}")
        base["delay_prediction"] = json.loads(row["delay_prediction_json"]) if row["delay_prediction_json"] else None

        from datetime import datetime, timedelta, timezone

        steps = []
        for s in conn.execute(
            "SELECT * FROM workflow_steps WHERE request_id = ? ORDER BY step_order ASC",
            (request_id,),
        ).fetchall():
            sd = dict(s)
            sd["sensitive"] = bool(sd["sensitive"])
            sd["requires_human"] = bool(sd["requires_human"])
            sd["sla_breached"] = bool(sd["sla_breached"])
            sd["policy_ids"] = json.loads(sd.pop("policy_ids_json") or "[]")
            sd["task_id"] = f"TSK-{request_id}-{sd['step_order']:02d}"
            deadline_iso = None
            if sd.get("started_at"):
                try:
                    dt_s = datetime.fromisoformat(str(sd["started_at"]).replace("Z", "+00:00"))
                    if not dt_s.tzinfo:
                        dt_s = dt_s.replace(tzinfo=timezone.utc)
                    deadline_iso = (dt_s + timedelta(hours=float(sd["sla_hours"]))).replace(microsecond=0).isoformat()
                except Exception:
                    deadline_iso = None
            sd["deadline"] = deadline_iso
            sd["escalation_status"] = (
                "escalated"
                if (sd["status"] == "delayed" or sd["sla_breached"])
                else ("at_risk" if sd["status"] == "waiting_for_human" and base.get("urgency") in ("high", "critical") else "none")
            )
            steps.append(sd)

        decisions = []
        for d in conn.execute(
            "SELECT * FROM policy_decisions WHERE request_id = ? ORDER BY id ASC",
            (request_id,),
        ).fetchall():
            dd = dict(d)
            dd["step_ids"] = json.loads(dd.pop("step_ids_json") or "[]")
            decisions.append(dd)

        events = []
        for e in conn.execute(
            "SELECT * FROM events WHERE request_id = ? ORDER BY timestamp ASC, id ASC",
            (request_id,),
        ).fetchall():
            ed = dict(e)
            ed["metadata"] = json.loads(ed.pop("metadata_json") or "{}")
            events.append(ed)

        tool_logs = []
        for t in conn.execute(
            "SELECT * FROM tool_logs WHERE request_id = ? ORDER BY timestamp ASC, id ASC",
            (request_id,),
        ).fetchall():
            td = dict(t)
            td["payload"] = json.loads(td.pop("payload_json") or "{}")
            td["result"] = json.loads(td.pop("result_json") or "{}")
            tool_logs.append(td)

        pos = []
        for p in conn.execute(
            "SELECT * FROM purchase_orders WHERE request_id = ? ORDER BY created_at DESC",
            (request_id,),
        ).fetchall():
            pd = dict(p)
            pd["approved_by"] = json.loads(pd.pop("approved_by_json") or "[]")
            pos.append(pd)

        base["steps"] = steps
        base["decisions"] = decisions
        base["events"] = events
        base["tool_logs"] = tool_logs
        base["purchase_orders"] = pos

        # Compute Risk Score, Similar Requests & plain-English Decision Trail
        vendor_ok = policy_engine.is_vendor_approved(base.get("vendor"))
        budget_util = get_budget_for_request(str(base.get("department") or "Engineering"), float(base.get("amount") or 0.0))
        base["risk_score"] = compute_risk_score(
            base["workflow_id"],
            base["extracted"],
            vendor_approved=vendor_ok,
            budget_utilization=budget_util,
        )
        base["similar_requests"] = detect_similar_requests(
            conn,
            exclude_id=request_id,
            workflow_id=base["workflow_id"],
            item=base.get("item"),
            vendor=base.get("vendor"),
            department=base.get("department"),
            amount=base.get("amount"),
        )
        base["decision_trail"] = build_decision_trail(steps, decisions)
        return base


def _finalize_and_start_request(
    conn: Any,
    request_id: str,
    workflow: dict[str, Any],
    raw_text: str,
    extracted: dict[str, Any],
    extraction_mode: str,
    is_demo: bool = False,
) -> None:
    now = utc_now_iso()
    policy_result = policy_engine.evaluate(workflow["id"], extracted, raw_text)
    steps = generate_workflow_steps(workflow["id"], extracted, policy_result)
    step_ids = [s["step_id"] for s in steps]
    delay_pred = predict_delay(
        conn,
        workflow_id=workflow["id"],
        department=str(extracted.get("department") or "Engineering"),
        amount=float(extracted.get("amount") or 0.0),
        urgency=str(extracted.get("urgency") or "medium"),
        vendor_approved=policy_result["vendor_approved"],
        step_ids=step_ids,
    )

    conn.execute(
        """
        UPDATE requests
        SET status = 'running',
            extracted_json = ?,
            missing_fields_json = '[]',
            follow_up_question = NULL,
            extraction_mode = ?,
            delay_prediction_json = ?,
            item = ?,
            vendor = ?,
            amount = ?,
            urgency = ?,
            requester = ?,
            department = ?,
            justification = ?,
            is_demo = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            json.dumps(extracted),
            extraction_mode,
            json.dumps(delay_pred),
            extracted.get("item"),
            extracted.get("vendor"),
            extracted.get("amount"),
            extracted.get("urgency"),
            extracted.get("requester"),
            extracted.get("department"),
            extracted.get("justification"),
            int(is_demo),
            now,
            request_id,
        ),
    )

    # Replace any prior decisions/steps if resuming from needs_info
    conn.execute("DELETE FROM policy_decisions WHERE request_id = ?", (request_id,))
    conn.execute("DELETE FROM workflow_steps WHERE request_id = ?", (request_id,))

    for d in policy_result["decisions"]:
        conn.execute(
            """
            INSERT INTO policy_decisions (
                request_id, decision_id, policy_id, policy_title, clause_id,
                clause_title, clause_text, matched_reason, resulting_action,
                severity, retrieval_score, retrieval_method, step_ids_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request_id, d["decision_id"], d["policy_id"], d["policy_title"],
                d["clause_id"], d["clause_title"], d["clause_text"],
                d["matched_reason"], d["resulting_action"], d["severity"],
                d["retrieval_score"], d["retrieval_method"],
                json.dumps(d["step_ids"]), now,
            ),
        )

    for s in steps:
        conn.execute(
            """
            INSERT INTO workflow_steps (
                request_id, step_id, step_order, name, department, approver,
                step_type, tool_name, sensitive, requires_human, sla_hours,
                base_sla_hours, escalation_path, description, status, sla_breached,
                policy_ids_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, ?)
            """,
            (
                request_id, s["step_id"], s["step_order"], s["name"], s["department"],
                s["approver"], s["step_type"], s["tool_name"], int(s["sensitive"]),
                int(s["requires_human"]), s["sla_hours"], s["base_sla_hours"],
                s["escalation_path"], s["description"], json.dumps(s["policy_ids"]),
            ),
        )

    log_event(
        conn,
        request_id=request_id,
        event_type="policy_evaluated",
        actor="NEXORA Policy RAG",
        message=f"Evaluated {len(policy_result['decisions'])} policy clauses and generated {len(steps)} workflow steps.",
        metadata={"decisions_count": len(policy_result["decisions"]), "steps_count": len(steps)},
        timestamp=now,
    )
    log_event(
        conn,
        request_id=request_id,
        event_type="delay_predicted",
        actor="NEXORA Predictor",
        message=(
            f"Predicted likely stall step: '{delay_pred['likely_stall_step_name']}' "
            f"({int(delay_pred['breach_probability'] * 100)}% breach risk, est. {delay_pred['predicted_wait_hours']}h)."
        ),
        metadata=delay_pred,
        timestamp=now,
    )
    advance_workflow(conn, request_id)


@app.get("/")
def root() -> dict[str, Any]:
    return {
        "service": "NEXORA AI API",
        "status": "running",
        "message": "This is the backend API server. Open the NEXORA AI web app at http://localhost:5173",
        "frontend_url": "http://localhost:5173",
        "docs_url": "/docs",
        "health_url": "/health",
    }


@app.get("/health")
def health_check() -> dict[str, Any]:
    workflows = load_all_workflows()
    groq = get_groq_status()
    primary_provider = f"groq:{GROQ_MODEL}" if groq["configured"] else (f"gemini:{GEMINI_MODEL}" if GEMINI_API_KEY else "fallback-nlp")
    return {
        "status": "ok",
        "service": "NEXORA AI API",
        "ai_provider": primary_provider,
        "groq_configured": groq["configured"],
        "groq_model": groq["model"],
        "groq_state": groq["state"],
        "gemini_configured": bool(GEMINI_API_KEY),
        "gemini_model": GEMINI_MODEL if GEMINI_API_KEY else "fallback-nlp",
        "workflows_loaded": list(workflows.keys()),
        "policies_loaded": len(policy_engine.policies),
        "clauses_indexed": len(policy_engine.clauses),
    }


@app.post("/requests/preview")
def preview_request(payload: CreateRequestPayload) -> dict[str, Any]:
    """Extract & analyze request with Groq/NLP without persisting or creating a workflow."""
    try:
        workflow = get_workflow(payload.workflow_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    seed_fields: dict[str, Any] = {}
    if payload.requester_hint:
        seed_fields["requester"] = payload.requester_hint

    parsed = extract_request_fields(payload.text, workflow, existing=seed_fields, overrides=payload.overrides)
    extracted = parsed["extracted"]
    with db_session() as conn:
        similar = detect_similar_requests(
            conn,
            exclude_id=None,
            workflow_id=workflow["id"],
            item=extracted.get("item"),
            vendor=extracted.get("vendor"),
            department=extracted.get("department"),
            amount=extracted.get("amount"),
        )
    vendor_ok = policy_engine.is_vendor_approved(extracted.get("vendor"))
    budget_util = get_budget_for_request(
        str(extracted.get("department") or "Engineering"),
        float(extracted.get("amount") or 0.0),
    )
    risk = compute_risk_score(workflow["id"], extracted, vendor_approved=vendor_ok, budget_utilization=budget_util)
    return {
        "workflow_id": workflow["id"],
        "workflow_name": workflow["name"],
        "extracted": extracted,
        "missing_fields": parsed["missing_fields"],
        "invalid_amount": parsed.get("invalid_amount", False),
        "follow_up_question": parsed["follow_up_question"],
        "extraction_mode": parsed["extraction_mode"],
        "risk_score": risk,
        "similar_requests": similar,
    }


@app.get("/workflows")
def list_workflows() -> dict[str, Any]:
    workflows = load_all_workflows()
    items = []
    for wf in workflows.values():
        items.append(
            {
                "id": wf["id"],
                "name": wf["name"],
                "description": wf.get("description", ""),
                "version": wf.get("version", "1.0"),
                "icon": wf.get("icon", "workflow"),
                "category": wf.get("category", "General"),
                "example_prompts": wf.get("example_prompts", []),
                "required_fields": wf.get("required_fields", []),
                "optional_fields": wf.get("optional_fields", []),
                "steps": wf.get("steps", []),
                "source_file": wf.get("_source_file", ""),
                "raw_yaml": wf.get("_raw_yaml", ""),
            }
        )
    return {"workflows": items}


@app.get("/employees")
def list_employees() -> dict[str, Any]:
    return {"employees": EMPLOYEES, "count": len(EMPLOYEES)}


@app.get("/policies")
def list_policies() -> dict[str, Any]:
    with db_session() as conn:
        trig_rows = conn.execute(
            """
            SELECT policy_id, COUNT(DISTINCT request_id) AS req_count
            FROM policy_decisions
            GROUP BY policy_id
            """
        ).fetchall()
        counts = {r["policy_id"]: r["req_count"] for r in trig_rows}
    pols = []
    for p in policy_engine.list_policies():
        pols.append({**p, "triggered_request_count": counts.get(p["policy_id"], 0)})
    return {
        "policies": pols,
        "approved_vendors": policy_engine.approved_vendors,
        "department_budgets": policy_engine.department_budgets,
        "retrieval_mode": "gemini_embeddings+bm25" if GEMINI_API_KEY else "keyword_tfidf",
    }


@app.get("/policies/{policy_id}/requests")
def get_policy_triggered_requests(policy_id: str) -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT r.id, r.item, r.department, r.amount, r.status, r.created_at,
                   pd.clause_id, pd.resulting_action, pd.matched_reason
            FROM policy_decisions pd
            JOIN requests r ON r.id = pd.request_id
            WHERE pd.policy_id = ?
            ORDER BY r.created_at DESC
            LIMIT 25
            """,
            (policy_id,),
        ).fetchall()
    return {"policy_id": policy_id, "requests": [dict(r) for r in rows], "count": len(rows)}


@app.get("/policies/search")
def search_policies(
    q: str = Query(..., min_length=1),
    workflow_id: str | None = Query(default=None),
    top_k: int = Query(default=6, ge=1, le=20),
) -> dict[str, Any]:
    results = policy_engine.retrieve(q, workflow_id=workflow_id, top_k=top_k)
    return {"query": q, "results": results, "count": len(results)}


@app.post("/requests")
def create_request(payload: CreateRequestPayload) -> dict[str, Any]:
    try:
        workflow = get_workflow(payload.workflow_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    seed_fields: dict[str, Any] = {}
    if payload.requester_hint:
        seed_fields["requester"] = payload.requester_hint

    parsed = extract_request_fields(
        payload.text, workflow, existing=seed_fields, overrides=payload.overrides
    )
    req_id = f"REQ-{uuid.uuid4().hex[:6].upper()}"
    now = utc_now_iso()
    extracted = parsed["extracted"]
    missing = parsed["missing_fields"]

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO requests (
                id, workflow_id, workflow_name, raw_text, status, extracted_json,
                missing_fields_json, follow_up_question, extraction_mode, item,
                vendor, amount, urgency, requester, department, justification,
                is_demo, is_historical, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
            """,
            (
                req_id,
                workflow["id"],
                workflow["name"],
                payload.text,
                "needs_info" if missing else "running",
                json.dumps(extracted),
                json.dumps(missing),
                parsed["follow_up_question"],
                parsed["extraction_mode"],
                extracted.get("item"),
                extracted.get("vendor"),
                extracted.get("amount"),
                extracted.get("urgency"),
                extracted.get("requester"),
                extracted.get("department"),
                extracted.get("justification"),
                now,
                now,
            ),
        )
        log_event(
            conn,
            request_id=req_id,
            event_type="request_submitted",
            actor=extracted.get("requester") or "Requester",
            message=f"Submitted {workflow['name']} request ({parsed['extraction_mode']}).",
            metadata={"missing_fields": missing},
            timestamp=now,
        )

        if missing:
            log_event(
                conn,
                request_id=req_id,
                event_type="follow_up_requested",
                actor="NEXORA Intake AI",
                message=parsed["follow_up_question"] or "Requested missing fields.",
                metadata={"missing_fields": missing},
                timestamp=now,
            )
            return _serialize_request_summary(
                conn.execute("SELECT * FROM requests WHERE id = ?", (req_id,)).fetchone()
            ) | {"extracted": extracted, "steps": [], "decisions": [], "events": [], "tool_logs": [], "purchase_orders": []}

        _finalize_and_start_request(conn, req_id, workflow, payload.text, extracted, parsed["extraction_mode"])

    return _fetch_request_detail(req_id)


@app.post("/requests/{request_id}/reply")
def reply_to_request(request_id: str, payload: ReplyRequestPayload) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Request '{request_id}' not found")
        if row["status"] not in ("needs_info", "on_hold"):
            raise HTTPException(status_code=400, detail="Request is not awaiting follow-up information.")

        now = utc_now_iso()
        if row["status"] == "on_hold":
            # Resume on_hold step back to waiting_for_human after requester answers!
            conn.execute(
                "UPDATE workflow_steps SET status = 'waiting_for_human', decision_comment = ? WHERE request_id = ? AND status = 'on_hold'",
                (f"Requester replied: {payload.reply_text}", request_id),
            )
            conn.execute(
                "UPDATE requests SET status = 'waiting_for_human', follow_up_question = NULL, updated_at = ? WHERE id = ?",
                (now, request_id),
            )
            log_event(
                conn,
                request_id=request_id,
                event_type="info_received_resumed",
                actor=row["requester"] or "Requester",
                message=f"Requester provided clarification: \"{payload.reply_text}\". Step resumed.",
                timestamp=now,
            )
            # Fall through after context exit commits!
            _resumed_only = True
        else:
            _resumed_only = False

        if not _resumed_only:
            workflow = get_workflow(row["workflow_id"])
            existing = json.loads(row["extracted_json"] or "{}")
            combined_text = f"{row['raw_text']}\nFollow-up: {payload.reply_text}"
            parsed = extract_request_fields(
                payload.reply_text, workflow, existing=existing, overrides=payload.overrides
            )
            extracted = parsed["extracted"]
            missing = parsed["missing_fields"]

            log_event(
                conn,
                request_id=request_id,
                event_type="follow_up_received",
                actor=extracted.get("requester") or "Requester",
                message=f"User replied: \"{payload.reply_text}\"",
                timestamp=now,
            )

            if missing:
                conn.execute(
                    """
                    UPDATE requests
                    SET raw_text = ?, extracted_json = ?, missing_fields_json = ?,
                        follow_up_question = ?, extraction_mode = ?, updated_at = ?,
                        item = ?, vendor = ?, amount = ?, urgency = ?, requester = ?,
                        department = ?, justification = ?
                    WHERE id = ?
                    """,
                    (
                        combined_text, json.dumps(extracted), json.dumps(missing),
                        parsed["follow_up_question"], parsed["extraction_mode"], now,
                        extracted.get("item"), extracted.get("vendor"), extracted.get("amount"),
                        extracted.get("urgency"), extracted.get("requester"),
                        extracted.get("department"), extracted.get("justification"),
                        request_id,
                    ),
                )
            else:
                conn.execute("UPDATE requests SET raw_text = ? WHERE id = ?", (combined_text, request_id))
                _finalize_and_start_request(conn, request_id, workflow, combined_text, extracted, parsed["extraction_mode"])

    return _fetch_request_detail(request_id)


@app.post("/requests/demo")
def run_demo() -> dict[str, Any]:
    """Prefilled hackathon demo: urgent MacBook Pro from non-approved vendor, stalled at Finance approval."""
    workflow = get_workflow("procurement")
    req_id = f"DEMO-{uuid.uuid4().hex[:5].upper()}"
    raw_text = (
        "I urgently need a MacBook Pro 16-inch M4 Max from TechBazaar Reseller for $3,899 "
        "for Engineering — my current laptop failed right before our hackathon launch demo. "
        "Requester: Maya Lin."
    )
    extracted = {
        "item": "MacBook Pro 16-inch M4 Max",
        "vendor": "TechBazaar Reseller",
        "amount": 3899.0,
        "urgency": "high",
        "requester": "Maya Lin",
        "department": "Engineering",
        "justification": "Current laptop failed right before our hackathon launch demo; urgent replacement required.",
    }
    now = utc_now_iso()

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO requests (
                id, workflow_id, workflow_name, raw_text, status, extracted_json,
                missing_fields_json, extraction_mode, item, vendor, amount, urgency,
                requester, department, justification, is_demo, is_historical,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'running', ?, '[]', 'demo-prefilled', ?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?)
            """,
            (
                req_id, workflow["id"], workflow["name"], raw_text, json.dumps(extracted),
                extracted["item"], extracted["vendor"], extracted["amount"], extracted["urgency"],
                extracted["requester"], extracted["department"], extracted["justification"],
                now, now,
            ),
        )
        log_event(
            conn,
            request_id=req_id,
            event_type="request_submitted",
            actor="Maya Lin",
            message="Demo request submitted via Run Demo (prefilled high-value urgent procurement).",
            timestamp=now,
        )
        _finalize_and_start_request(conn, req_id, workflow, raw_text, extracted, "demo-prefilled", is_demo=True)

        # Progress through Manager & IT Review so the demo showcases the live delayed Finance Approval!
        approve_step(conn, req_id, "manager_approval", "Rachel Meyer (Dept Manager)", "Confirmed launch blocker — please expedite.")
        approve_step(conn, req_id, "it_review", "Kevin Zhao (IT Security Lead)", "Approved spec & ZeroTouch MDM enrollment ready.")
        simulate_step_delay(conn, req_id, "finance_approval", extra_hours=24.5)

    return _fetch_request_detail(req_id)


@app.get("/requests")
def list_requests(
    status: str | None = Query(default=None),
    workflow_id: str | None = Query(default=None),
    department: str | None = Query(default=None),
    delayed_only: bool = Query(default=False),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    clauses = ["1=1"]
    params: list[Any] = []
    if status and status != "all":
        clauses.append("status = ?")
        params.append(status)
    if workflow_id and workflow_id != "all":
        clauses.append("workflow_id = ?")
        params.append(workflow_id)
    if department and department != "all":
        clauses.append("department = ?")
        params.append(department)
    if delayed_only:
        clauses.append("status = 'delayed'")
    if search:
        like = f"%{search.strip()}%"
        clauses.append("(id LIKE ? OR item LIKE ? OR vendor LIKE ? OR requester LIKE ? OR department LIKE ?)")
        params.extend([like, like, like, like, like])

    params.append(limit)
    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT r.*,
                   (SELECT COUNT(*) FROM workflow_steps ws WHERE ws.request_id = r.id AND ws.sla_breached = 1) AS breach_count,
                   (SELECT ROUND(SUM(COALESCE(ws.duration_hours, 0)), 1) FROM workflow_steps ws WHERE ws.request_id = r.id) AS total_hours
            FROM requests r
            WHERE {' AND '.join(clauses)}
            ORDER BY r.is_historical ASC, r.created_at DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

    items = []
    for r in rows:
        s = _serialize_request_summary(r)
        s["breach_count"] = r["breach_count"]
        s["total_hours"] = r["total_hours"] or 0.0
        items.append(s)
    return {"requests": items, "count": len(items)}


@app.get("/requests/export")
def export_requests_csv(
    workflow_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> StreamingResponse:
    data = list_requests(
        status=status,
        workflow_id=workflow_id,
        department=None,
        delayed_only=False,
        search=None,
        limit=500,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Request ID", "Workflow", "Item", "Vendor", "Department", "Requester", "Amount", "Urgency", "Status", "Cycle Hours", "Created At"])
    for r in data["requests"]:
        writer.writerow([
            r["id"], r["workflow_name"], r.get("item") or "", r.get("vendor") or "",
            r.get("department") or "", r.get("requester") or "", r.get("amount") or "",
            r.get("urgency") or "", r["status"], r.get("total_hours") or 0, r["created_at"],
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=flowsense-execution-history.csv"},
    )


@app.get("/requests/{request_id}")
def get_request(request_id: str) -> dict[str, Any]:
    return _fetch_request_detail(request_id)


def _enforce_role_for_step(conn: Any, request_id: str, step_id: str, role: str | None, actor: str) -> None:
    if not role:
        return
    step_row = conn.execute(
        "SELECT name, department FROM workflow_steps WHERE request_id = ? AND step_id = ?",
        (request_id, step_id),
    ).fetchone()
    if not step_row:
        raise HTTPException(status_code=404, detail=f"Step '{step_id}' not found on request '{request_id}'")
    if not role_matches_step(role, step_id, step_row["department"]):
        log_event(
            conn,
            request_id=request_id,
            step_id=step_id,
            event_type="unauthorized_attempt",
            actor=f"{role}:{actor}",
            message=f"Blocked unauthorized {role} attempt on '{step_row['name']}' (RBAC enforced).",
            metadata={"role": role, "actor": actor},
        )
        raise HTTPException(
            status_code=403,
            detail=f"Role '{role}' is not authorized to act on '{step_row['name']}'.",
        )


@app.post("/requests/{request_id}/steps/{step_id}/approve")
def approve_request_step(
    request_id: str, step_id: str, payload: ApprovalActionPayload
) -> dict[str, Any]:
    with db_session() as conn:
        _enforce_role_for_step(conn, request_id, step_id, payload.role, payload.approver)
        try:
            approve_step(conn, request_id, step_id, payload.approver, payload.comment)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    return _fetch_request_detail(request_id)


@app.post("/requests/{request_id}/steps/{step_id}/reject")
def reject_request_step(
    request_id: str, step_id: str, payload: ApprovalActionPayload
) -> dict[str, Any]:
    if not (payload.comment or "").strip():
        raise HTTPException(status_code=400, detail="A rejection reason is required.")
    with db_session() as conn:
        _enforce_role_for_step(conn, request_id, step_id, payload.role, payload.approver)
        try:
            reject_step(conn, request_id, step_id, payload.approver, payload.comment.strip())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    return _fetch_request_detail(request_id)


@app.post("/requests/{request_id}/steps/{step_id}/request-info")
def request_info_step(
    request_id: str, step_id: str, payload: RequestInfoPayload
) -> dict[str, Any]:
    with db_session() as conn:
        _enforce_role_for_step(conn, request_id, step_id, payload.role, payload.approver)
        try:
            request_more_info_step(conn, request_id, step_id, payload.approver, payload.question)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    return _fetch_request_detail(request_id)


@app.post("/requests/{request_id}/steps/{step_id}/override")
def override_request_step(
    request_id: str, step_id: str, payload: AdminOverridePayload
) -> dict[str, Any]:
    with db_session() as conn:
        try:
            admin_override_step(
                conn,
                request_id,
                step_id,
                payload.admin_name,
                payload.justification,
                action=payload.action,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    return _fetch_request_detail(request_id)


@app.post("/requests/{request_id}/auto-escalate")
def auto_escalate_request(
    request_id: str, payload: SimulateDelayPayload | None = None
) -> dict[str, Any]:
    extra = payload.extra_hours if payload else 14.0
    with db_session() as conn:
        try:
            simulate_step_delay(conn, request_id, extra_hours=extra)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    return _fetch_request_detail(request_id)


@app.post("/requests/{request_id}/simulate-delay")
def trigger_simulate_delay(
    request_id: str, payload: SimulateDelayPayload | None = None
) -> dict[str, Any]:
    extra = payload.extra_hours if payload else 18.0
    with db_session() as conn:
        try:
            simulate_step_delay(conn, request_id, extra_hours=extra)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    return _fetch_request_detail(request_id)


@app.get("/inbox")
def get_approver_inbox(role: str | None = Query(default=None)) -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT ws.*, r.workflow_id, r.workflow_name, r.item, r.vendor, r.amount,
                   r.urgency, r.requester, r.department AS req_department, r.justification,
                   r.extracted_json, r.is_demo, r.created_at AS request_created_at, r.delay_prediction_json
            FROM workflow_steps ws
            JOIN requests r ON r.id = ws.request_id
            WHERE ws.status IN ('waiting_for_human', 'delayed')
            ORDER BY
                CASE WHEN ws.status = 'delayed' THEN 0 ELSE 1 END,
                CASE WHEN r.urgency = 'critical' THEN 0 WHEN r.urgency = 'high' THEN 1 ELSE 2 END,
                ws.started_at ASC
            """
        ).fetchall()

        all_items = []
        filtered_items = []
        for r in rows:
            rd = dict(r)
            policy_ids = json.loads(rd.get("policy_ids_json") or "[]")
            extracted = json.loads(rd.get("extracted_json") or "{}")
            vendor_ok = policy_engine.is_vendor_approved(rd.get("vendor"))
            budget_util = get_budget_for_request(str(rd.get("req_department") or "Engineering"), float(rd.get("amount") or 0.0))
            risk = compute_risk_score(rd["workflow_id"], extracted, vendor_ok, budget_util)

            decisions = [
                dict(d)
                for d in conn.execute(
                    "SELECT decision_id, policy_id, policy_title, clause_id, clause_title, clause_text, matched_reason, resulting_action, severity, retrieval_score, retrieval_method FROM policy_decisions WHERE request_id = ?",
                    (rd["request_id"],),
                ).fetchall()
            ]
            item_obj = {
                "request_id": rd["request_id"],
                "workflow_id": rd["workflow_id"],
                "workflow_name": rd["workflow_name"],
                "step_id": rd["step_id"],
                "step_name": rd["name"],
                "step_department": rd["department"],
                "approver": rd["approver"],
                "status": rd["status"],
                "sla_hours": rd["sla_hours"],
                "escalation_path": rd["escalation_path"],
                "sla_breached": bool(rd["sla_breached"]),
                "elapsed_hours": rd["duration_hours"],
                "started_at": rd["started_at"],
                "item": rd["item"],
                "vendor": rd["vendor"],
                "amount": rd["amount"],
                "urgency": rd["urgency"],
                "requester": rd["requester"],
                "department": rd["req_department"],
                "justification": rd["justification"],
                "is_demo": bool(rd["is_demo"]),
                "policy_ids": policy_ids,
                "decisions": decisions,
                "risk_score": risk,
            }
            all_items.append(item_obj)
            if not role or role_matches_step(role, rd["step_id"], rd["department"]):
                filtered_items.append(item_obj)

    return {
        "items": filtered_items,
        "count": len(filtered_items),
        "total_pending": len(all_items),
        "role": role or "Admin",
    }


@app.get("/audit")
def list_audit_events(
    request_id: str | None = Query(default=None),
    actor: str | None = Query(default=None),
    action: str | None = Query(default=None),
    search: str | None = Query(default=None),
    from_ts: str | None = Query(default=None),
    to_ts: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict[str, Any]:
    clauses = ["1=1"]
    params: list[Any] = []
    if request_id and request_id != "all":
        clauses.append("e.request_id LIKE ?")
        params.append(f"%{request_id.strip()}%")
    if actor and actor != "all":
        clauses.append("e.actor LIKE ?")
        params.append(f"%{actor.strip()}%")
    if action and action != "all":
        clauses.append("e.event_type = ?")
        params.append(action.strip())
    if from_ts:
        clauses.append("e.timestamp >= ?")
        params.append(from_ts.strip())
    if to_ts:
        clauses.append("e.timestamp <= ?")
        params.append(to_ts.strip() + "T23:59:59+00:00" if len(to_ts.strip()) == 10 else to_ts.strip())
    if search:
        like = f"%{search.strip()}%"
        clauses.append("(e.request_id LIKE ? OR e.actor LIKE ? OR e.message LIKE ? OR e.event_type LIKE ?)")
        params.extend([like, like, like, like])

    params.append(limit)
    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT e.*, r.workflow_name, r.item
            FROM events e
            LEFT JOIN requests r ON r.id = e.request_id
            WHERE {' AND '.join(clauses)}
            ORDER BY e.timestamp DESC, e.id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

        actors = [
            r[0] for r in conn.execute("SELECT DISTINCT actor FROM events ORDER BY actor ASC").fetchall() if r[0]
        ]
        actions = [
            r[0] for r in conn.execute("SELECT DISTINCT event_type FROM events ORDER BY event_type ASC").fetchall() if r[0]
        ]

    items = []
    for r in rows:
        d = dict(r)
        d["event_id"] = f"EVT-{int(d['id']):05d}"
        d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
        items.append(d)

    return {"events": items, "count": len(items), "actors": actors, "actions": actions}


@app.get("/audit/export")
def export_audit_csv(
    request_id: str | None = Query(default=None),
    actor: str | None = Query(default=None),
    action: str | None = Query(default=None),
    search: str | None = Query(default=None),
) -> StreamingResponse:
    data = list_audit_events(
        request_id=request_id,
        actor=actor,
        action=action,
        search=search,
        from_ts=None,
        to_ts=None,
        limit=1000,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Event ID", "Timestamp (UTC)", "Request ID", "Workflow", "Step ID", "Action", "Actor", "Message"])
    for ev in data["events"]:
        writer.writerow([
            ev["event_id"],
            ev["timestamp"],
            ev["request_id"],
            ev.get("workflow_name") or "",
            ev.get("step_id") or "",
            ev["event_type"],
            ev["actor"],
            ev["message"],
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=flowsense-audit-log.csv"},
    )


@app.get("/command-center")
def get_command_center(
    department: str | None = Query(default=None),
    request_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    with db_session() as conn:
        total_reqs = conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        analyzing = conn.execute("SELECT COUNT(*) FROM requests WHERE status IN ('needs_info','running')").fetchone()[0]
        pending_appr = conn.execute("SELECT COUNT(*) FROM workflow_steps WHERE status IN ('waiting_for_human','on_hold')").fetchone()[0]
        delayed_ops = conn.execute("SELECT COUNT(*) FROM workflow_steps WHERE status = 'delayed' OR sla_breached = 1").fetchone()[0]
        policies_eval = conn.execute("SELECT COUNT(*) FROM policy_decisions").fetchone()[0]
        active_wf = conn.execute("SELECT COUNT(*) FROM requests WHERE status IN ('waiting_for_human','delayed','running','on_hold')").fetchone()[0]

        clauses = ["1=1"]
        params: list[Any] = []
        if department and department != "all":
            clauses.append("r.department = ?")
            params.append(department)
        if request_id and request_id.strip():
            clauses.append("e.request_id LIKE ?")
            params.append(f"%{request_id.strip()}%")
        if event_type and event_type != "all":
            clauses.append("e.event_type = ?")
            params.append(event_type)
        params.append(limit)

        rows = conn.execute(
            f"""
            SELECT e.id, e.request_id, e.step_id, e.event_type, e.actor, e.message, e.timestamp, r.department, r.item
            FROM events e
            LEFT JOIN requests r ON r.id = e.request_id
            WHERE {' AND '.join(clauses)}
            ORDER BY e.timestamp DESC, e.id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

        event_types = [r[0] for r in conn.execute("SELECT DISTINCT event_type FROM events ORDER BY event_type ASC").fetchall() if r[0]]
        departments = [r[0] for r in conn.execute("SELECT DISTINCT department FROM requests WHERE department IS NOT NULL ORDER BY department ASC").fetchall() if r[0]]

    stream = [
        {
            "event_id": f"EVT-{int(r['id']):05d}",
            "request_id": r["request_id"],
            "step_id": r["step_id"],
            "event_type": r["event_type"],
            "actor": r["actor"],
            "message": r["message"],
            "timestamp": r["timestamp"],
            "department": r["department"],
            "item": r["item"],
        }
        for r in rows
    ]
    return {
        "ai_status": get_groq_status(),
        "kpis": {
            "total_incoming": total_reqs,
            "analyzing": analyzing,
            "policies_evaluated": policies_eval,
            "pending_approvals": pending_appr,
            "active_executions": active_wf,
            "delayed_or_failed": delayed_ops,
        },
        "activity_stream": stream,
        "filters": {"departments": departments, "event_types": event_types},
    }


@app.get("/escalations")
def get_escalations() -> dict[str, Any]:
    with db_session() as conn:
        overdue_rows = conn.execute(
            """
            SELECT ws.*, r.item, r.amount, r.urgency, r.department AS req_department, r.requester
            FROM workflow_steps ws
            JOIN requests r ON r.id = ws.request_id
            WHERE ws.status IN ('delayed', 'waiting_for_human')
            ORDER BY CASE WHEN ws.status = 'delayed' THEN 0 ELSE 1 END, COALESCE(ws.duration_hours, 0) DESC
            """
        ).fetchall()

        overdue = []
        for r in overdue_rows:
            rd = dict(r)
            waited = float(rd.get("duration_hours") or 0.0)
            is_overdue = rd["status"] == "delayed" or bool(rd["sla_breached"]) or waited > float(rd["sla_hours"])
            overdue.append(
                {
                    "request_id": rd["request_id"],
                    "step_id": rd["step_id"],
                    "step_name": rd["name"],
                    "department": rd["department"],
                    "primary_approver": rd["approver"],
                    "backup_approver": rd["escalation_path"],
                    "waiting_hours": waited,
                    "sla_hours": rd["sla_hours"],
                    "is_overdue": is_overdue,
                    "status": "escalated" if is_overdue else "monitoring",
                    "item": rd["item"],
                    "amount": rd["amount"],
                    "urgency": rd["urgency"],
                    "requester": rd["requester"],
                    "reason": (
                        f"Exceeded {rd['sla_hours']}h SLA ({waited:.1f}h elapsed) — recommend notifying backup approver."
                        if is_overdue
                        else f"Active within {rd['sla_hours']}h SLA — backup ready on breach."
                    ),
                }
            )

        history = [
            dict(h)
            for h in conn.execute(
                "SELECT * FROM escalations ORDER BY created_at DESC LIMIT 50"
            ).fetchall()
        ]
        notifs = [
            dict(n)
            for n in conn.execute(
                "SELECT * FROM notifications ORDER BY created_at DESC LIMIT 30"
            ).fetchall()
        ]

    return {
        "overdue_count": sum(1 for o in overdue if o["is_overdue"]),
        "tasks": overdue,
        "history": history,
        "notifications": notifs,
    }


@app.post("/escalations/{request_id}/{step_id}/notify")
def notify_escalation_backup(request_id: str, step_id: str, payload: ApprovalActionPayload | None = None) -> dict[str, Any]:
    actor = payload.approver if payload else "Escalation Center"
    comment = (payload.comment if payload else "") or "Manual escalation ping to authorized backup approver"
    with db_session() as conn:
        step = conn.execute(
            "SELECT * FROM workflow_steps WHERE request_id = ? AND step_id = ?",
            (request_id, step_id),
        ).fetchone()
        if not step:
            raise HTTPException(status_code=404, detail="Workflow step not found")
        sd = dict(step)
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO escalations (
                request_id, step_id, department, primary_approver, backup_approver,
                waiting_hours, sla_hours, reason, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'notified', ?)
            """,
            (
                request_id, step_id, sd["department"], sd["approver"], sd["escalation_path"],
                float(sd.get("duration_hours") or 0.0), float(sd["sla_hours"]), comment, now,
            ),
        )
        conn.execute(
            """
            INSERT INTO notifications (request_id, channel, recipient, title, message, severity, created_at)
            VALUES (?, '#escalations-sla', ?, ?, ?, 'warning', ?)
            """,
            (
                request_id, sd["escalation_path"],
                f"Backup Escalation: {request_id}",
                f"{sd['name']} assigned to backup '{sd['escalation_path']}'. Human sign-off still required.",
                now,
            ),
        )
        log_event(
            conn,
            request_id=request_id,
            step_id=step_id,
            event_type="auto_escalated",
            actor=actor,
            message=f"Notified backup approver '{sd['escalation_path']}' (note: {comment}). Human approval still required.",
            timestamp=now,
        )
    return get_escalations()


@app.get("/workloads")
def get_department_workloads() -> dict[str, Any]:
    canonical = ["Engineering", "Finance", "Human Resources", "Procurement", "Operations", "Administration"]
    alias = {
        "hr": "Human Resources",
        "human resources": "Human Resources",
        "engineering": "Engineering",
        "information technology": "Engineering",
        "finance": "Finance",
        "executive office": "Administration",
        "legal": "Administration",
        "compliance": "Administration",
        "procurement ops": "Procurement",
        "strategic procurement": "Procurement",
        "operations": "Operations",
        "requesting department": "Operations",
        "design": "Engineering",
        "marketing": "Operations",
        "sales": "Operations",
    }
    buckets: dict[str, dict[str, Any]] = {
        d: {"department": d, "assigned": 0, "pending": 0, "completed": 0, "overdue": 0, "_durs": []}
        for d in canonical
    }
    with db_session() as conn:
        rows = conn.execute("SELECT department, status, sla_breached, duration_hours FROM workflow_steps").fetchall()
    for r in rows:
        raw_d = (r["department"] or "Operations").strip().lower()
        key = alias.get(raw_d, "Operations")
        b = buckets[key]
        b["assigned"] += 1
        if r["status"] == "done":
            b["completed"] += 1
        elif r["status"] in ("waiting_for_human", "on_hold", "running", "pending"):
            b["pending"] += 1
        if r["status"] == "delayed" or r["sla_breached"]:
            b["overdue"] += 1
        if r["duration_hours"] is not None and float(r["duration_hours"]) > 0:
            b["_durs"].append(float(r["duration_hours"]))

    result = []
    for b in buckets.values():
        durs = b.pop("_durs")
        b["avg_hours"] = round(sum(durs) / len(durs), 1) if durs else 0.0
        result.append(b)
    return {"departments": result}


@app.get("/insights/ai-summary")
def get_ai_operational_summary() -> dict[str, Any]:
    with db_session() as conn:
        ins = compute_insights(conn, workflow_id="procurement")
    k = ins["kpis"]
    bn = ins["bottlenecks"][0] if ins["bottlenecks"] else None
    facts = (
        f"Total requests: {k['total_requests']}, Completed: {k['completed_requests']} ({k['completion_rate_pct']}%), "
        f"Pending: {k['pending_approvals']}, Delayed: {k['delayed_requests']}, SLA compliance: {k['sla_compliance_pct']}%, "
        f"Avg cycle: {k['avg_cycle_hours']}h. "
        + (f"Primary bottleneck: {bn['name']} averaging {bn['avg_hours']}h vs {bn['sla_hours']}h SLA ({bn['breach_rate']}% breach)." if bn else "No major bottlenecks.")
    )
    text, err = groq_chat(
        [
            {"role": "system", "content": "You are an enterprise operations analyst for NEXORA AI. Write a crisp 2-sentence executive summary using ONLY the provided metrics. Do not invent numbers."},
            {"role": "user", "content": facts},
        ],
        temperature=0.2,
        max_retries=1,
    )
    if text:
        return {"summary": text.strip(), "source": f"groq:{GROQ_MODEL}", "live_ai": True}
    fallback = (
        f"Procurement processed {k['total_requests']} requests with {k['sla_compliance_pct']}% SLA compliance "
        f"and {k['avg_cycle_hours']}h average cycle time. "
        + (
            f"{bn['name']} is the primary bottleneck ({bn['avg_hours']}h avg vs {bn['sla_hours']}h SLA, {bn['breach_rate']}% breach rate) — enable delegate auto-escalation or raise the threshold."
            if bn
            else "All active workflow stages are operating within SLA targets."
        )
    )
    return {"summary": fallback, "source": "deterministic-fallback", "live_ai": False, "fallback_reason": err}


@app.get("/insights")
def get_insights(workflow_id: str | None = Query(default=None)) -> dict[str, Any]:
    with db_session() as conn:
        return compute_insights(conn, workflow_id=None if workflow_id in (None, "all") else workflow_id)


@app.post("/insights/what-if")
def insights_what_if(payload: WhatIfPayload) -> dict[str, Any]:
    with db_session() as conn:
        return compute_what_if_simulation(
            conn,
            workflow_id=payload.workflow_id,
            finance_threshold=payload.finance_threshold,
            finance_sla_hours=payload.finance_sla_hours,
            auto_escalate_pct=payload.auto_escalate_pct,
        )


@app.post("/insights/apply-suggestion")
def apply_bottleneck_suggestion(payload: ApplySuggestionPayload) -> dict[str, Any]:
    """Persist a bottleneck remediation directly into workflows/<id>.yaml and log it."""
    yaml_path = WORKFLOWS_DIR / f"{payload.workflow_id}.yaml"
    if not yaml_path.exists():
        raise HTTPException(status_code=404, detail=f"Workflow config '{yaml_path.name}' not found.")

    with yaml_path.open("r", encoding="utf-8") as fh:
        wf_data = yaml.safe_load(fh)

    changes: list[str] = []
    new_sla = payload.new_sla_hours
    new_thresh = payload.new_threshold

    for step in wf_data.get("steps", []):
        if step.get("id") == payload.step_id:
            if new_sla is not None:
                old_sla = step.get("sla_hours")
                step["sla_hours"] = round(float(new_sla), 1)
                changes.append(f"SLA {old_sla}h -> {step['sla_hours']}h")
            if new_thresh is not None and payload.step_id == "finance_approval":
                step["include_when"] = f"amount >= {int(new_thresh)} or budget_utilization > 0.8 or not vendor_approved"
                changes.append(f"Finance threshold -> ${int(new_thresh):,}")
            if "delegate" not in str(step.get("escalation_path", "")).lower():
                step["escalation_path"] = f"{step.get('escalation_path', 'VP Finance')} + Delegate Auto-Escalation (75% SLA)"
                changes.append("Enabled Delegate Auto-Escalation at 75% SLA")

    if not changes:
        changes.append(f"Enabled delegate escalation recommendation on {payload.step_id}")

    with yaml_path.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(wf_data, fh, sort_keys=False, allow_unicode=True)

    # Also keep POL-001 metadata aligned when threshold is raised
    pol_path = POLICIES_DIR / "POL-001_approval_thresholds.json"
    if new_thresh is not None and pol_path.exists() and payload.step_id == "finance_approval":
        try:
            pol_doc = json.loads(pol_path.read_text(encoding="utf-8"))
            for c in pol_doc.get("clauses", []):
                if c.get("clause_id") == "POL-001.2":
                    c["condition"]["value"] = [1000, round(float(new_thresh) - 0.01, 2)]
                elif c.get("clause_id") == "POL-001.3":
                    c["condition"]["value"] = [float(new_thresh), 9999.99]
            pol_path.write_text(json.dumps(pol_doc, indent=2), encoding="utf-8")
            policy_engine.reload()
        except Exception:
            pass

    now = utc_now_iso()
    with db_session() as conn:
        # Ensure we can log config updates linked to a valid request row (use latest active/demo req or skip FK if none)
        ref = conn.execute("SELECT id FROM requests ORDER BY created_at DESC LIMIT 1").fetchone()
        if ref:
            log_event(
                conn,
                request_id=ref["id"],
                step_id=payload.step_id,
                event_type="config_updated",
                actor=payload.actor,
                message=f"Applied bottleneck fix to workflows/{yaml_path.name}: {'; '.join(changes)}",
                metadata={"workflow_id": payload.workflow_id, "changes": changes},
                timestamp=now,
            )

    return {
        "ok": True,
        "workflow_id": payload.workflow_id,
        "source_file": yaml_path.name,
        "changes": changes,
        "updated_at": now,
    }


@app.post("/predict-delay")
def run_predict_delay(payload: PredictDelayPayload) -> dict[str, Any]:
    with db_session() as conn:
        return predict_delay(
            conn,
            workflow_id=payload.workflow_id,
            department=payload.department,
            amount=payload.amount,
            urgency=payload.urgency,
            vendor_approved=payload.vendor_approved,
            step_ids=payload.step_ids,
        )
