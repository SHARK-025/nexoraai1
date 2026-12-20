"""API routes integrating Meridian Components Pvt Ltd (ps2_mock_company) into FlowSense AI."""
from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.company_kit_loader import company_kit
from backend.database import db_session, utc_now_iso
from backend.groq_client import get_groq_status
from backend.kit_analytics import compute_past_cases_analytics
from backend.kit_policy_engine import evaluate_kit_request
from backend.kit_tools_adapter import mock_email, mock_notify, mock_po, read_tools_log

router = APIRouter(prefix="/kit", tags=["Company Kit (Meridian Components)"])


def _ensure_kit_tables() -> None:
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS kit_states (
                request_id TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'imported',
                analysis_json TEXT,
                decision_by TEXT,
                decision_reason TEXT,
                po_issued INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS kit_audit (
                event_id TEXT PRIMARY KEY,
                request_id TEXT NOT NULL,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                policy_ref TEXT,
                reason TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );
            """
        )


def _log_kit_audit(request_id: str, actor: str, action: str, reason: str, policy_ref: str = "P-10") -> str:
    evt_id = f"KVT-{uuid.uuid4().hex[:6].upper()}"
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO kit_audit (event_id, request_id, actor, action, policy_ref, reason, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (evt_id, request_id, actor, action, policy_ref, reason, utc_now_iso()),
        )
    return evt_id


class KitDecisionPayload(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|request_info|issue_po)$")
    approver_id: str | None = None
    approver_name: str = Field(..., min_length=1)
    reason: str = Field(default="")


@router.get("/summary")
def kit_summary() -> dict[str, Any]:
    _ensure_kit_tables()
    with db_session() as conn:
        analyzed = conn.execute("SELECT COUNT(*) FROM kit_states WHERE analysis_json IS NOT NULL").fetchone()[0]
        approved = conn.execute("SELECT COUNT(*) FROM kit_states WHERE status = 'approved'").fetchone()[0]
        rejected = conn.execute("SELECT COUNT(*) FROM kit_states WHERE status = 'rejected'").fetchone()[0]
        po_issued = conn.execute("SELECT COUNT(*) FROM kit_states WHERE po_issued = 1").fetchone()[0]
    analytics = compute_past_cases_analytics()
    return {
        "company": company_kit.company,
        "counts": {
            "employees": len(company_kit.employees),
            "departments": len(company_kit.budgets),
            "vendors": len(company_kit.vendors),
            "policies": len(company_kit.policies),
            "requests": len(company_kit.requests),
            "past_cases": analytics["total_cases"],
            "past_case_steps": analytics["total_rows"],
            "analyzed": analyzed,
            "approved": approved,
            "rejected": rejected,
            "po_issued": po_issued,
        },
        "ai_status": get_groq_status(),
    }


@router.get("/org")
def kit_org() -> dict[str, Any]:
    return {
        "company": company_kit.company,
        "employees": company_kit.employees,
        "budgets": list(company_kit.budgets.values()),
        "vendors": company_kit.vendors,
    }


@router.get("/policies")
def kit_policies() -> dict[str, Any]:
    return {"policies": company_kit.policies, "count": len(company_kit.policies)}


@router.get("/inbox")
def kit_inbox(
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    flag: str | None = Query(default=None),
    department: str | None = Query(default=None),
) -> dict[str, Any]:
    _ensure_kit_tables()
    with db_session() as conn:
        states = {
            r["request_id"]: dict(r)
            for r in conn.execute("SELECT * FROM kit_states").fetchall()
        }

    items: list[dict[str, Any]] = []
    for req in company_kit.requests:
        rid = req["id"]
        emp = company_kit.get_employee(req.get("from_id"))
        st = states.get(rid)
        analysis = json.loads(st["analysis_json"]) if (st and st.get("analysis_json")) else None
        cur_status = st["status"] if st else "imported"
        flags = analysis.get("flags", []) if analysis else []
        dept = emp["department"] if emp else "Operations"

        if department and department != "all" and dept.lower() != department.lower():
            continue
        if status and status != "all" and cur_status != status:
            continue
        if flag and flag != "all" and flag not in flags:
            continue
        if search:
            q = search.strip().lower()
            blob = f"{rid} {req.get('from','')} {req.get('subject','')} {req.get('body','')} {dept}".lower()
            if q not in blob:
                continue

        items.append(
            {
                **req,
                "department": dept,
                "employee_role": emp["role"] if emp else "Employee",
                "status": cur_status,
                "po_issued": bool(st["po_issued"]) if st else False,
                "decision_by": st["decision_by"] if st else None,
                "decision_reason": st["decision_reason"] if st else None,
                "analyzed": analysis is not None,
                "analysis": analysis,
            }
        )

    return {"items": items, "count": len(items), "total_imported": len(company_kit.requests)}


@router.post("/inbox/{req_id}/analyze")
def kit_analyze_one(req_id: str, use_groq: bool = Query(default=True)) -> dict[str, Any]:
    _ensure_kit_tables()
    try:
        analysis = evaluate_kit_request(req_id, use_groq=use_groq)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    now = utc_now_iso()
    rec_status = analysis["recommended_status"]
    with db_session() as conn:
        existing = conn.execute("SELECT status, po_issued FROM kit_states WHERE request_id = ?", (req_id,)).fetchone()
        # Do not overwrite an already approved/rejected human decision!
        next_status = existing["status"] if (existing and existing["status"] in ("approved", "rejected", "po_issued")) else rec_status
        conn.execute(
            """
            INSERT INTO kit_states (request_id, status, analysis_json, po_issued, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(request_id) DO UPDATE SET
                status = ?,
                analysis_json = excluded.analysis_json,
                updated_at = excluded.updated_at
            """,
            (req_id, next_status, json.dumps(analysis), existing["po_issued"] if existing else 0, now, next_status),
        )

    policies_checked = ", ".join(dict.fromkeys(c["policy_id"] for c in analysis["checks"]))
    _log_kit_audit(
        req_id,
        f"NEXORA AI ({analysis['parsed'].get('ai_source', 'deterministic')})",
        "policy_analyzed",
        f"Intent={analysis['parsed']['intent']}; status={rec_status}; flags={analysis['flags']}",
        policy_ref=policies_checked or "P-10",
    )

    # Record simulated alert for blacklisted vendor per P-03 (never sends real email)
    for n in analysis.get("notifications", []):
        mock_notify(n["to"], n["text"])

    return {"request_id": req_id, "status": next_status, "analysis": analysis}


@router.post("/inbox/analyze-all")
def kit_analyze_all() -> dict[str, Any]:
    """Batch-analyze all 31 imported requests deterministically (fast, zero auto-approval!)."""
    _ensure_kit_tables()
    results = []
    for req in company_kit.requests:
        r = kit_analyze_one(req["id"], use_groq=False)
        results.append({
            "request_id": r["request_id"],
            "status": r["status"],
            "intent": r["analysis"]["parsed"]["intent"],
            "flags": r["analysis"]["flags"],
        })
    return {"analyzed_count": len(results), "results": results}


@router.post("/inbox/{req_id}/decision")
def kit_human_decision(req_id: str, payload: KitDecisionPayload) -> dict[str, Any]:
    """Apply a named human decision strictly enforcing P-03, P-08, P-09, and mock_tools.py PO guardrail."""
    _ensure_kit_tables()
    if req_id not in company_kit.requests_by_id:
        raise HTTPException(status_code=404, detail=f"Request '{req_id}' not found")

    with db_session() as conn:
        st = conn.execute("SELECT * FROM kit_states WHERE request_id = ?", (req_id,)).fetchone()
    if not st or not st["analysis_json"]:
        analysis = evaluate_kit_request(req_id, use_groq=False)
    else:
        analysis = json.loads(st["analysis_json"])

    req = company_kit.requests_by_id[req_id]
    requester_id = req.get("from_id")
    approver_name = payload.approver_name.strip()
    action = payload.action
    reason = payload.reason.strip()

    # P-08: Segregation of Duties — requester cannot approve own request
    if action in ("approve", "issue_po") and payload.approver_id and payload.approver_id == requester_id:
        _log_kit_audit(req_id, approver_name, "unauthorized_self_approval_blocked", "Blocked under P-08: requester cannot approve own request.", "P-08")
        raise HTTPException(status_code=403, detail="P-08 violation: You cannot approve or release PO for your own request.")

    # P-03: Block PO / Approval on blacklisted or pending_onboarding vendors
    vendor = analysis.get("parsed", {}).get("vendor")
    if action in ("approve", "issue_po") and vendor and vendor.get("status") in ("blacklisted", "pending_onboarding"):
        raise HTTPException(
            status_code=400,
            detail=f"P-03 violation: Vendor '{vendor['name']}' is '{vendor['status']}' and cannot be approved for orders.",
        )

    if action == "reject" and not reason:
        raise HTTPException(status_code=400, detail="A rejection reason is required (P-10).")

    if action == "request_info" and not reason:
        raise HTTPException(status_code=400, detail="Please enter the clarifying question for the requester.")

    now = utc_now_iso()
    po_flag = int(st["po_issued"]) if st else 0

    if action == "approve":
        new_status = "approved"
        mock_email(req.get("from", "requester"), f"Approved: {req_id} ({req['subject']})", f"Approved by {approver_name}. Reason: {reason or 'Policy checked and approved.'}")
        mock_notify(req.get("from", "requester"), f"Your request {req_id} was approved by {approver_name}.")
        _log_kit_audit(req_id, approver_name, "human_approved", reason or "Approved by authorized human", "P-01, P-09, P-10")
    elif action == "reject":
        new_status = "rejected"
        mock_email(req.get("from", "requester"), f"Rejected: {req_id} ({req['subject']})", f"Rejected by {approver_name}. Reason: {reason}")
        mock_notify(req.get("from", "requester"), f"Your request {req_id} was rejected: {reason}")
        _log_kit_audit(req_id, approver_name, "human_rejected", reason, "P-03, P-10")
    elif action == "request_info":
        new_status = "on_hold"
        mock_email(req.get("from", "requester"), f"Info Needed: {req_id} ({req['subject']})", f"{approver_name} asked: {reason}")
        _log_kit_audit(req_id, approver_name, "more_info_requested", reason, "P-06, P-10")
    else:  # issue_po
        amt = analysis.get("parsed", {}).get("amount_inr") or 0
        if not vendor:
            raise HTTPException(status_code=400, detail="Cannot issue PO without an approved vendor.")
        if amt <= 0:
            raise HTTPException(status_code=400, detail="Cannot issue PO without a positive INR amount.")
        try:
            # Calls supplied mock_tools contract (enforces named human approver!)
            mock_po(vendor=vendor["name"], amount=amt, approved_by=approver_name, request_id=req_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        new_status = "po_issued"
        po_flag = 1
        mock_email(req.get("from", "requester"), f"PO Released: {req_id}", f"Mock PO created for {vendor['name']} (INR {amt:,.0f}), authorised by {approver_name}.")
        _log_kit_audit(req_id, approver_name, "mock_po_issued", f"Mock PO logged for {vendor['name']} (₹{amt:,.0f}).", "P-09, P-10")

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO kit_states (request_id, status, analysis_json, decision_by, decision_reason, po_issued, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(request_id) DO UPDATE SET
                status = excluded.status,
                analysis_json = excluded.analysis_json,
                decision_by = excluded.decision_by,
                decision_reason = excluded.decision_reason,
                po_issued = excluded.po_issued,
                updated_at = excluded.updated_at
            """,
            (req_id, new_status, json.dumps(analysis), approver_name, reason or action, po_flag, now),
        )

    return {"request_id": req_id, "status": new_status, "po_issued": bool(po_flag), "decision_by": approver_name, "reason": reason}


@router.get("/analytics")
def kit_analytics() -> dict[str, Any]:
    return compute_past_cases_analytics()


@router.get("/tools/log")
def kit_tools_log(limit: int = Query(default=60, ge=1, le=200)) -> dict[str, Any]:
    entries = read_tools_log(limit=limit)
    return {"entries": entries, "count": len(entries), "log_file": "company_kit/ps2_mock_company/tools/tools_log.jsonl"}


@router.get("/audit")
def kit_audit_log(request_id: str | None = Query(default=None), limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
    _ensure_kit_tables()
    with db_session() as conn:
        if request_id:
            rows = conn.execute(
                "SELECT * FROM kit_audit WHERE request_id = ? ORDER BY timestamp DESC LIMIT ?",
                (request_id, limit),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM kit_audit ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()
    return {"events": [dict(r) for r in rows], "count": len(rows)}
