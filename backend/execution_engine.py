from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from backend import mock_tools
from backend.database import log_event, utc_now_iso
from backend.policy_engine import policy_engine


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _hours_between(start_iso: str | None, end_iso: str | None) -> float:
    s = _parse_iso(start_iso)
    e = _parse_iso(end_iso)
    if not s or not e:
        return 0.0
    return round(max((e - s).total_seconds() / 3600.0, 0.01), 2)


def _execute_step_tool(
    conn: sqlite3.Connection,
    req: dict[str, Any],
    step: dict[str, Any],
    approved_by: list[str],
    now: str,
) -> None:
    tool_name = step.get("tool_name")
    req_id = req["id"]
    sid = step["step_id"]
    item = req.get("item") or "Hardware Item"
    vendor = req.get("vendor") or "Unspecified Vendor"
    dept = req.get("department") or "Engineering"
    requester = req.get("requester") or "Employee"
    amount = float(req.get("amount") or 0.0)
    extracted = json.loads(req.get("extracted_json") or "{}")

    if tool_name == "reserve_budget":
        budget = policy_engine.get_budget_status(dept, amount)
        mock_tools.reserve_budget(conn, req_id, sid, dept, amount, budget, timestamp=now)
    elif tool_name == "verify_vendor_registry":
        mock_tools.verify_vendor_registry(
            conn, req_id, sid, vendor, workflow_id=req["workflow_id"], timestamp=now
        )
    elif tool_name == "security_check":
        mock_tools.security_check(
            conn,
            req_id,
            sid,
            item,
            dept,
            data_access_level=extracted.get("data_access_level"),
            timestamp=now,
        )
    elif tool_name == "create_purchase_order":
        po = mock_tools.create_purchase_order(
            conn, req_id, sid, item, vendor, dept, requester, amount, approved_by, timestamp=now
        )
        # Also fire Slack notification about PO issuance
        mock_tools.send_notification(
            conn,
            req_id,
            sid,
            channel=f"#procurement-{dept.lower().replace(' ', '-')}",
            title=f"PO Issued: {po['po_number']}",
            message=f"{item} for {requester} (${amount:,.2f}) approved and sent to {vendor}.",
            severity="info",
            timestamp=now,
        )
    elif tool_name == "send_email":
        po_row = conn.execute(
            "SELECT po_number FROM purchase_orders WHERE request_id = ? ORDER BY created_at DESC LIMIT 1",
            (req_id,),
        ).fetchone()
        po_note = f" (PO: {po_row['po_number']})" if po_row else ""
        to_email = f"{requester.lower().replace(' ', '.')}@company.example"
        subject = f"Approved: {item}{po_note}"
        body = (
            f"Hi {requester},\n\nYour {req['workflow_name']} request for '{item}' "
            f"(${amount:,.2f}, vendor: {vendor}) has been completed{po_note}.\n\n— NEXORA AI"
        )
        mock_tools.send_email(conn, req_id, sid, to=to_email, subject=subject, body=body, timestamp=now)
        mock_tools.send_notification(
            conn,
            req_id,
            sid,
            channel=f"#{dept.lower().replace(' ', '-')}-ops",
            title=f"Request Completed: {req_id}",
            message=f"{item} ({vendor}) fulfilled for {requester}{po_note}.",
            severity="success",
            timestamp=now,
        )


def advance_workflow(conn: sqlite3.Connection, request_id: str) -> dict[str, Any]:
    """Deterministic state machine advancing automated steps until HITL pause or completion."""
    req_row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
    if not req_row:
        raise ValueError(f"Request {request_id} not found")
    req = dict(req_row)

    steps = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM workflow_steps WHERE request_id = ? ORDER BY step_order ASC",
            (request_id,),
        ).fetchall()
    ]

    approved_by = [
        f"{s['decision_by']} ({s['name']})"
        for s in steps
        if s["status"] == "done" and s["requires_human"] and s.get("decision_by")
    ]

    paused_step = None
    for step in steps:
        if step["status"] in ("done", "skipped"):
            continue
        if step["status"] == "rejected":
            return {"status": "rejected", "paused_at": step["step_id"]}
        if step["status"] in ("waiting_for_human", "delayed"):
            paused_step = step
            break

        now = utc_now_iso()
        # Start step
        conn.execute(
            "UPDATE workflow_steps SET status = 'running', started_at = COALESCE(started_at, ?) WHERE id = ?",
            (now, step["id"]),
        )
        log_event(
            conn,
            request_id=request_id,
            step_id=step["step_id"],
            event_type="step_started",
            actor="NEXORA Engine",
            message=f"Started step '{step['name']}' ({step['department']})",
            timestamp=now,
        )

        # If this step has a preparation tool AND requires human, run prep tool then pause
        if step["requires_human"]:
            if step.get("tool_name") == "security_check":
                _execute_step_tool(conn, req, step, approved_by, now)

            # NEVER auto-approve human/sensitive steps (POL-006)
            conn.execute(
                "UPDATE workflow_steps SET status = 'waiting_for_human' WHERE id = ?",
                (step["id"],),
            )
            mock_tools.send_notification(
                conn,
                request_id,
                step["step_id"],
                channel=f"#approvals-{step['department'].lower().replace(' ', '-')}",
                title=f"Action Required: {step['name']} ({request_id})",
                message=(
                    f"{req.get('item')} (${float(req.get('amount') or 0):,.2f}) awaits {step['approver']} "
                    f"approval. SLA: {step['sla_hours']}h."
                ),
                severity="warning" if (req.get("urgency") in ("high", "critical")) else "info",
                timestamp=now,
            )
            log_event(
                conn,
                request_id=request_id,
                step_id=step["step_id"],
                event_type="awaiting_human",
                actor="POL-006 Governance",
                message=(
                    f"Paused at '{step['name']}' awaiting explicit approval from {step['approver']} "
                    f"(SLA: {step['sla_hours']}h; escalation: {step['escalation_path']})."
                ),
                metadata={"requires_human": True, "sla_hours": step["sla_hours"]},
                timestamp=now,
            )
            paused_step = step
            break

        # Automated or tool execution step — execute deterministically
        _execute_step_tool(conn, req, step, approved_by, now)

        # Also send VP urgent notice on intake if urgency is high/critical
        if step["step_id"] in ("intake_validation", "compliance_intake") and str(req.get("urgency", "")).lower() in ("high", "critical"):
            mock_tools.send_notification(
                conn,
                request_id,
                step["step_id"],
                channel="#leadership-urgent-alerts",
                title=f"Expedited Request Flagged: {request_id}",
                message=(
                    f"Urgent ({req.get('urgency').upper()}) request from {req.get('department')}: "
                    f"{req.get('item')} (${float(req.get('amount') or 0):,.2f}). SLA expedited per POL-003.1."
                ),
                severity="warning",
                timestamp=now,
            )

        done_ts = utc_now_iso()
        dur = 0.08 if step["step_type"] == "automated" else 0.15
        conn.execute(
            """
            UPDATE workflow_steps
            SET status = 'done', completed_at = ?, duration_hours = ?
            WHERE id = ?
            """,
            (done_ts, dur, step["id"]),
        )
        log_event(
            conn,
            request_id=request_id,
            step_id=step["step_id"],
            event_type="step_completed",
            actor=step["approver"],
            message=f"Completed automated step '{step['name']}'",
            timestamp=done_ts,
        )

    now = utc_now_iso()
    if paused_step:
        new_status = "delayed" if paused_step.get("status") == "delayed" else "waiting_for_human"
        conn.execute(
            "UPDATE requests SET status = ?, updated_at = ? WHERE id = ?",
            (new_status, now, request_id),
        )
        return {"status": new_status, "paused_at": paused_step["step_id"]}

    conn.execute(
        "UPDATE requests SET status = 'completed', updated_at = ?, completed_at = ? WHERE id = ?",
        (now, now, request_id),
    )
    log_event(
        conn,
        request_id=request_id,
        event_type="workflow_completed",
        actor="NEXORA Engine",
        message=f"Workflow '{req['workflow_name']}' completed successfully.",
        timestamp=now,
    )
    return {"status": "completed", "paused_at": None}


def approve_step(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    approver: str,
    comment: str = "",
) -> dict[str, Any]:
    step_row = conn.execute(
        "SELECT * FROM workflow_steps WHERE request_id = ? AND step_id = ?",
        (request_id, step_id),
    ).fetchone()
    if not step_row:
        raise ValueError(f"Step '{step_id}' not found on request '{request_id}'")
    step = dict(step_row)
    if step["status"] not in ("waiting_for_human", "delayed"):
        raise ValueError(f"Step '{step_id}' is in status '{step['status']}', cannot approve.")

    now = utc_now_iso()
    dur = _hours_between(step.get("started_at"), now)
    breached = 1 if (dur > float(step["sla_hours"]) or step["sla_breached"]) else 0

    conn.execute(
        """
        UPDATE workflow_steps
        SET status = 'done',
            decision_by = ?,
            decision_comment = ?,
            completed_at = ?,
            duration_hours = ?,
            sla_breached = ?
        WHERE id = ?
        """,
        (approver, comment or "Approved", now, dur, breached, step["id"]),
    )
    log_event(
        conn,
        request_id=request_id,
        step_id=step_id,
        event_type="human_approved",
        actor=approver,
        message=f"Approved '{step['name']}'" + (f" — \"{comment}\"" if comment else ""),
        metadata={
            "approver": approver,
            "comment": comment,
            "duration_hours": dur,
            "sla_breached": bool(breached),
            "before_state": step["status"],
            "after_state": "done",
        },
        timestamp=now,
    )
    return advance_workflow(conn, request_id)


def reject_step(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    approver: str,
    comment: str = "",
) -> dict[str, Any]:
    step_row = conn.execute(
        "SELECT * FROM workflow_steps WHERE request_id = ? AND step_id = ?",
        (request_id, step_id),
    ).fetchone()
    if not step_row:
        raise ValueError(f"Step '{step_id}' not found on request '{request_id}'")
    step = dict(step_row)
    if step["status"] not in ("waiting_for_human", "delayed"):
        raise ValueError(f"Step '{step_id}' is in status '{step['status']}', cannot reject.")

    req = dict(conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone())
    now = utc_now_iso()
    dur = _hours_between(step.get("started_at"), now)

    conn.execute(
        """
        UPDATE workflow_steps
        SET status = 'rejected',
            decision_by = ?,
            decision_comment = ?,
            completed_at = ?,
            duration_hours = ?
        WHERE id = ?
        """,
        (approver, comment or "Rejected", now, dur, step["id"]),
    )
    # Mark subsequent pending steps skipped
    conn.execute(
        """
        UPDATE workflow_steps
        SET status = 'skipped'
        WHERE request_id = ? AND step_order > ? AND status = 'pending'
        """,
        (request_id, step["step_order"]),
    )
    conn.execute(
        "UPDATE requests SET status = 'rejected', updated_at = ?, completed_at = ? WHERE id = ?",
        (now, now, request_id),
    )

    reason = comment or "Did not meet approval requirements"
    log_event(
        conn,
        request_id=request_id,
        step_id=step_id,
        event_type="human_rejected",
        actor=approver,
        message=f"Rejected '{step['name']}' — \"{reason}\"",
        metadata={
            "approver": approver,
            "comment": reason,
            "before_state": step["status"],
            "after_state": "rejected",
        },
        timestamp=now,
    )
    requester = req.get("requester") or "Employee"
    mock_tools.send_email(
        conn,
        request_id,
        step_id,
        to=f"{requester.lower().replace(' ', '.')}@company.example",
        subject=f"Request Rejected: {req.get('item')} ({request_id})",
        body=f"Hi {requester},\n\nYour request was rejected at '{step['name']}' by {approver}.\nReason: {reason}\n\n— NEXORA AI",
        timestamp=now,
    )
    return {"status": "rejected", "rejected_at": step_id}


def simulate_step_delay(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str | None = None,
    extra_hours: float = 18.0,
) -> dict[str, Any]:
    """Backdate a waiting human step so it breaches SLA and demonstrates escalation."""
    if step_id:
        row = conn.execute(
            "SELECT * FROM workflow_steps WHERE request_id = ? AND step_id = ?",
            (request_id, step_id),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT * FROM workflow_steps
            WHERE request_id = ? AND status IN ('waiting_for_human', 'delayed')
            ORDER BY step_order ASC LIMIT 1
            """,
            (request_id,),
        ).fetchone()

    if not row:
        raise ValueError("No active human approval step found to simulate delay.")
    step = dict(row)
    elapsed_hours = float(step["sla_hours"]) + float(extra_hours)
    backdated = (datetime.now(timezone.utc) - timedelta(hours=elapsed_hours)).replace(microsecond=0).isoformat()
    now = utc_now_iso()

    conn.execute(
        """
        UPDATE workflow_steps
        SET status = 'delayed', started_at = ?, sla_breached = 1, duration_hours = ?
        WHERE id = ?
        """,
        (backdated, round(elapsed_hours, 1), step["id"]),
    )
    conn.execute(
        "UPDATE requests SET status = 'delayed', updated_at = ? WHERE id = ?",
        (now, request_id),
    )
    log_event(
        conn,
        request_id=request_id,
        step_id=step["step_id"],
        event_type="sla_breached",
        actor="NEXORA SLA Monitor",
        message=(
            f"SLA BREACH: '{step['name']}' waited {elapsed_hours:.1f}h "
            f"(SLA: {step['sla_hours']}h). Escalating to {step['escalation_path']} per POL-008.1."
        ),
        metadata={"elapsed_hours": round(elapsed_hours, 1), "sla_hours": step["sla_hours"]},
        timestamp=now,
    )
    mock_tools.send_notification(
        conn,
        request_id,
        step["step_id"],
        channel="#escalations-sla",
        title=f"SLA BREACH ({request_id}): {step['name']}",
        message=(
            f"Waiting {elapsed_hours:.1f}h vs {step['sla_hours']}h SLA. "
            f"Auto-escalated to {step['escalation_path']}."
        ),
        severity="critical",
        timestamp=now,
    )
    mock_tools.send_email(
        conn,
        request_id,
        step["step_id"],
        to=f"delegate.{step['department'].lower().replace(' ', '-')}@company.example",
        subject=f"[ESCALATED] SLA Breach on {request_id}: {step['name']}",
        body=(
            f"Auto-escalation triggered per POL-008.1.\n"
            f"Step '{step['name']}' exceeded its {step['sla_hours']}h SLA "
            f"(elapsed: {elapsed_hours:.1f}h).\nDelegate / escalation owner: {step['escalation_path']}."
        ),
        timestamp=now,
    )
    log_event(
        conn,
        request_id=request_id,
        step_id=step["step_id"],
        event_type="auto_escalated",
        actor="NEXORA Auto-Escalator",
        message=f"Notified delegate approver ({step['escalation_path']}) after {elapsed_hours:.1f}h wait.",
        metadata={
            "delegate": step["escalation_path"],
            "elapsed_hours": round(elapsed_hours, 1),
            "before_state": step["status"],
            "after_state": "delayed",
        },
        timestamp=now,
    )
    conn.execute(
        """
        INSERT INTO escalations (
            request_id, step_id, department, primary_approver, backup_approver,
            waiting_hours, sla_hours, reason, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'notified', ?)
        """,
        (
            request_id,
            step["step_id"],
            step["department"],
            step["approver"],
            step["escalation_path"],
            round(elapsed_hours, 1),
            step["sla_hours"],
            f"Exceeded {step['sla_hours']}h SLA by {extra_hours:.1f}h; backup approver notified.",
            now,
        ),
    )
    conn.execute(
        """
        INSERT INTO notifications (request_id, channel, recipient, title, message, severity, created_at)
        VALUES (?, ?, ?, ?, ?, 'critical', ?)
        """,
        (
            request_id,
            "#escalations-sla",
            step["escalation_path"],
            f"SLA Breach Escalation: {request_id}",
            f"'{step['name']}' waiting {elapsed_hours:.1f}h vs {step['sla_hours']}h SLA.",
            now,
        ),
    )
    return {
        "request_id": request_id,
        "step_id": step["step_id"],
        "status": "delayed",
        "elapsed_hours": round(elapsed_hours, 1),
        "sla_hours": step["sla_hours"],
        "delegate_notified": step["escalation_path"],
    }


def admin_override_step(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    admin_name: str,
    justification: str,
    action: str = "approve",
) -> dict[str, Any]:
    """Admin-only override with mandatory justification, permanently logged in audit trail."""
    step_row = conn.execute(
        "SELECT * FROM workflow_steps WHERE request_id = ? AND step_id = ?",
        (request_id, step_id),
    ).fetchone()
    if not step_row:
        raise ValueError(f"Step '{step_id}' not found on request '{request_id}'")
    step = dict(step_row)
    if step["status"] not in ("waiting_for_human", "delayed"):
        raise ValueError(f"Step '{step_id}' is in status '{step['status']}', cannot override.")
    clean_just = (justification or "").strip()
    if len(clean_just) < 5:
        raise ValueError("Admin override requires a clear justification (at least 5 characters).")

    now = utc_now_iso()
    dur = _hours_between(step.get("started_at"), now)
    log_event(
        conn,
        request_id=request_id,
        step_id=step_id,
        event_type="admin_override",
        actor=f"Admin:{admin_name}",
        message=f"ADMIN OVERRIDE ({action.upper()}) on '{step['name']}' — Justification: \"{clean_just}\"",
        metadata={"admin_name": admin_name, "action": action, "justification": clean_just},
        timestamp=now,
    )
    if action == "reject":
        return reject_step(conn, request_id, step_id, f"{admin_name} (Admin Override)", f"[ADMIN OVERRIDE] {clean_just}")
    return approve_step(conn, request_id, step_id, f"{admin_name} (Admin Override)", f"[ADMIN OVERRIDE] {clean_just}")


def request_more_info_step(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    approver: str,
    question: str,
) -> dict[str, Any]:
    """Pause an approval gate in 'on_hold' state and notify requester for clarification."""
    step_row = conn.execute(
        "SELECT * FROM workflow_steps WHERE request_id = ? AND step_id = ?",
        (request_id, step_id),
    ).fetchone()
    if not step_row:
        raise ValueError(f"Step '{step_id}' not found on request '{request_id}'")
    step = dict(step_row)
    if step["status"] not in ("waiting_for_human", "delayed"):
        raise ValueError(f"Step '{step_id}' is in status '{step['status']}', cannot request info.")

    req = dict(conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone())
    now = utc_now_iso()
    clean_q = question.strip()

    conn.execute(
        "UPDATE workflow_steps SET status = 'on_hold', decision_by = ?, decision_comment = ? WHERE id = ?",
        (approver, f"Info requested: {clean_q}", step["id"]),
    )
    conn.execute(
        "UPDATE requests SET status = 'on_hold', follow_up_question = ?, updated_at = ? WHERE id = ?",
        (clean_q, now, request_id),
    )
    log_event(
        conn,
        request_id=request_id,
        step_id=step_id,
        event_type="more_info_requested",
        actor=approver,
        message=f"Placed '{step['name']}' on hold requesting clarification: \"{clean_q}\"",
        metadata={"question": clean_q},
        timestamp=now,
    )
    requester = req.get("requester") or "Employee"
    mock_tools.send_email(
        conn,
        request_id,
        step_id,
        to=f"{requester.lower().replace(' ', '.')}@company.example",
        subject=f"Action Needed on {request_id}: More Information Requested",
        body=f"Hi {requester},\n\n{approver} placed '{step['name']}' on hold and asked:\n\"{clean_q}\"\n\nReply inside NEXORA AI to resume.\n\n— NEXORA AI",
        timestamp=now,
    )
    return {"status": "on_hold", "step_id": step_id, "question": clean_q}
