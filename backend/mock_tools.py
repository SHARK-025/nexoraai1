from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from backend.database import log_event, utc_now_iso


APPROVED_VENDORS = {
    "apple",
    "dell",
    "lenovo",
    "hp",
    "cdw",
    "b&h",
    "microsoft",
    "amazon business",
}


def _record_tool(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    tool_name: str,
    payload: dict[str, Any],
    result: dict[str, Any],
    timestamp: str | None = None,
) -> dict[str, Any]:
    ts = timestamp or utc_now_iso()
    conn.execute(
        """
        INSERT INTO tool_logs (request_id, step_id, tool_name, status, payload_json, result_json, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (request_id, step_id, tool_name, "success", json.dumps(payload), json.dumps(result), ts),
    )
    log_event(
        conn,
        request_id=request_id,
        step_id=step_id,
        event_type="tool_executed",
        actor=f"tool:{tool_name}",
        message=result.get("summary", f"Executed {tool_name}"),
        metadata={"tool_name": tool_name, "payload": payload, "result": result},
        timestamp=ts,
    )
    return result


def send_email(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    to: str,
    subject: str,
    body: str,
    timestamp: str | None = None,
) -> dict[str, Any]:
    message_id = f"msg-{uuid.uuid4().hex[:10]}"
    payload = {"to": to, "subject": subject, "body": body}
    result = {
        "message_id": message_id,
        "delivered": True,
        "channel": "mock_smtp",
        "to": to,
        "subject": subject,
        "summary": f"Sent email to {to}: \"{subject}\" (id: {message_id})",
    }
    return _record_tool(conn, request_id, step_id, "send_email", payload, result, timestamp)


def send_notification(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    channel: str,
    title: str,
    message: str,
    severity: str = "info",
    timestamp: str | None = None,
) -> dict[str, Any]:
    notif_id = f"ntf-{uuid.uuid4().hex[:10]}"
    payload = {"channel": channel, "title": title, "message": message, "severity": severity}
    result = {
        "notification_id": notif_id,
        "delivered": True,
        "channel": channel,
        "severity": severity,
        "summary": f"Posted {severity.upper()} alert to {channel}: {title}",
    }
    return _record_tool(conn, request_id, step_id, "send_notification", payload, result, timestamp)


def create_purchase_order(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    item: str,
    vendor: str,
    department: str,
    requester: str,
    amount: float,
    approved_by: list[str],
    timestamp: str | None = None,
) -> dict[str, Any]:
    ts = timestamp or utc_now_iso()
    year = datetime.now(timezone.utc).year
    count_row = conn.execute("SELECT COUNT(*) AS cnt FROM purchase_orders").fetchone()
    seq = (count_row["cnt"] if count_row else 0) + 1001
    po_number = f"PO-{year}-{seq}"

    conn.execute(
        """
        INSERT OR REPLACE INTO purchase_orders
        (po_number, request_id, item, vendor, department, requester, amount, status, approved_by_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (po_number, request_id, item, vendor, department, requester, amount, "issued", json.dumps(approved_by), ts),
    )

    payload = {
        "item": item,
        "vendor": vendor,
        "department": department,
        "requester": requester,
        "amount": amount,
        "approved_by": approved_by,
    }
    result = {
        "po_number": po_number,
        "status": "issued",
        "amount": amount,
        "vendor": vendor,
        "item": item,
        "summary": f"Created purchase order {po_number} for {item} (${amount:,.2f}) with {vendor}",
    }
    return _record_tool(conn, request_id, step_id, "create_purchase_order", payload, result, ts)


def verify_vendor_registry(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    vendor: str,
    workflow_id: str = "procurement",
    timestamp: str | None = None,
) -> dict[str, Any]:
    normalized = (vendor or "").strip().lower()
    is_approved = any(v in normalized or normalized in v for v in APPROVED_VENDORS) if normalized else False
    if workflow_id == "vendor_onboarding":
        sanctions_clear = "sanctioned" not in normalized and "blocked" not in normalized
        payload = {"vendor": vendor, "check": "kyc_sanctions"}
        result = {
            "vendor": vendor,
            "sanctions_clear": sanctions_clear,
            "w9_required": True,
            "tier": "new_external",
            "summary": f"KYC screening {'passed' if sanctions_clear else 'flagged'} for new vendor '{vendor}' (W-9 intake queued)",
        }
        return _record_tool(conn, request_id, step_id, "verify_vendor_registry", payload, result, timestamp)

    payload = {"vendor": vendor, "registry_size": len(APPROVED_VENDORS)}
    result = {
        "vendor": vendor or "Unspecified",
        "vendor_approved": is_approved,
        "status": "preferred" if is_approved else "exception_required",
        "summary": (
            f"Vendor '{vendor}' verified in Approved Vendor Registry"
            if is_approved
            else f"Vendor '{vendor or 'Unknown'}' NOT in Approved Registry — exception review flagged (POL-002.2)"
        ),
    }
    return _record_tool(conn, request_id, step_id, "verify_vendor_registry", payload, result, timestamp)


def reserve_budget(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    department: str,
    amount: float,
    budget_info: dict[str, Any],
    timestamp: str | None = None,
) -> dict[str, Any]:
    cap = budget_info.get("cap", 20000)
    spent = budget_info.get("spent", 0)
    projected = spent + amount
    util_pct = round((projected / cap) * 100, 1) if cap > 0 else 0
    payload = {"department": department, "amount": amount, "cap": cap, "prior_spent": spent}
    result = {
        "department": department,
        "reserved_amount": amount,
        "projected_spent": projected,
        "cap": cap,
        "utilization_pct": util_pct,
        "status": "over_budget" if util_pct > 100 else ("warning" if util_pct > 80 else "reserved"),
        "summary": f"Budget pre-check for {department}: ${projected:,.0f} / ${cap:,.0f} ({util_pct}% quarterly cap)",
    }
    return _record_tool(conn, request_id, step_id, "reserve_budget", payload, result, timestamp)


def security_check(
    conn: sqlite3.Connection,
    request_id: str,
    step_id: str,
    item: str,
    department: str,
    data_access_level: str | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    payload = {"item": item, "department": department, "data_access_level": data_access_level}
    result = {
        "mdm_profile": "FlowSense-Corp-ZeroTouch",
        "encryption_required": True,
        "checklist_status": "ready_for_human_review",
        "summary": f"Prepared IT Security/MDM checklist for '{item}' ({department})",
    }
    return _record_tool(conn, request_id, step_id, "security_check", payload, result, timestamp)
