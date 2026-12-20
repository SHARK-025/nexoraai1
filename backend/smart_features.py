from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend.policy_engine import policy_engine


def compute_risk_score(
    workflow_id: str,
    extracted: dict[str, Any],
    vendor_approved: bool,
    budget_utilization: float = 0.0,
) -> dict[str, Any]:
    """Compute explainable Low / Medium / High risk score (0-100) for a request."""
    amount = float(extracted.get("amount") or 0.0)
    urgency = str(extracted.get("urgency") or "medium").lower()
    data_access = str(extracted.get("data_access_level") or "internal").lower()
    score = 0
    factors: list[str] = []

    # Amount contribution (0-40)
    if amount >= 10000:
        score += 40
        factors.append(f"High financial exposure (${amount:,.0f} >= $10,000)")
    elif amount >= 3000:
        score += 26
        factors.append(f"Elevated purchase value (${amount:,.0f} in $3k-$10k tier)")
    elif amount >= 1000:
        score += 12
        factors.append(f"Standard purchase value (${amount:,.0f})")
    else:
        score += 4
        factors.append(f"Low purchase value (${amount:,.0f} < $1,000)")

    # Urgency contribution (0-20)
    if urgency == "critical":
        score += 20
        factors.append("Critical urgency compresses review timers")
    elif urgency == "high":
        score += 14
        factors.append("High urgency accelerates SLA windows (POL-003.1)")
    elif urgency == "medium":
        score += 6
    else:
        score += 2

    # Vendor status contribution (0-25)
    if workflow_id == "vendor_onboarding":
        score += 18
        factors.append("New external vendor onboarding requires KYC/due diligence")
        if data_access == "confidential":
            score += 18
            factors.append("Confidential data access level increases security risk")
        elif data_access == "internal":
            score += 8
            factors.append("Internal data access requires SOC 2 verification")
    elif not vendor_approved:
        score += 22
        factors.append(f"Vendor '{extracted.get('vendor') or 'Unknown'}' is NOT on the Approved Vendor Registry (POL-002.2)")
    else:
        factors.append(f"Preferred approved vendor '{extracted.get('vendor')}' lowers supply risk")

    # Budget utilization contribution (0-15)
    if budget_utilization > 1.0:
        score += 15
        factors.append(f"Exceeds 100% quarterly department budget cap ({budget_utilization * 100:.0f}%)")
    elif budget_utilization > 0.8:
        score += 10
        factors.append(f"Above 80% quarterly budget utilization ({budget_utilization * 100:.0f}%)")

    score = min(100, max(0, score))
    if score >= 60:
        level = "high"
        fast_track = False
        routing_note = "Full multi-stage human oversight required across security & finance gates."
    elif score >= 30:
        level = "medium"
        fast_track = False
        routing_note = "Standard policy-governed human approval flow applies."
    else:
        level = "low"
        fast_track = True
        routing_note = (
            "Fast-tracked (streamlined SLA reminders), but human sign-off is still mandatory for financial commitments (POL-006.1)."
        )

    return {
        "score": score,
        "level": level,
        "fast_track": fast_track,
        "routing_note": routing_note,
        "factors": factors,
    }


def _tokens(text: str | None) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 2}


def _days_ago(iso_ts: str | None) -> int:
    if not iso_ts:
        return 0
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        if not dt.tzinfo:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        return max(0, delta.days)
    except Exception:
        return 0


def detect_similar_requests(
    conn: sqlite3.Connection,
    exclude_id: str | None,
    workflow_id: str,
    item: str | None,
    vendor: str | None,
    department: str | None,
    amount: float | None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Detect duplicate or closely similar historical/active requests."""
    target_tokens = _tokens(f"{item or ''} {vendor or ''}")
    if not target_tokens:
        return []

    rows = conn.execute(
        """
        SELECT id, workflow_id, item, vendor, department, requester, amount, status, created_at
        FROM requests
        WHERE status != 'needs_info' AND workflow_id = ?
        ORDER BY created_at DESC
        LIMIT 120
        """,
        (workflow_id,),
    ).fetchall()

    matches: list[dict[str, Any]] = []
    target_amt = float(amount or 0.0)

    for r in rows:
        if exclude_id and r["id"] == exclude_id:
            continue
        cand_tokens = _tokens(f"{r['item'] or ''} {r['vendor'] or ''}")
        if not cand_tokens:
            continue
        overlap = len(target_tokens & cand_tokens)
        union = len(target_tokens | cand_tokens)
        jaccard = overlap / union if union else 0.0

        same_dept = (r["department"] or "").lower() == (department or "").lower()
        same_vendor = bool(vendor and r["vendor"] and r["vendor"].lower() == vendor.lower())
        cand_amt = float(r["amount"] or 0.0)
        close_amt = target_amt > 0 and cand_amt > 0 and abs(target_amt - cand_amt) / max(target_amt, cand_amt) <= 0.2

        sim = jaccard * 0.6 + (0.2 if same_dept else 0.0) + (0.12 if same_vendor else 0.0) + (0.08 if close_amt else 0.0)
        if sim >= 0.48 or (same_vendor and same_dept and close_amt):
            days = _days_ago(r["created_at"])
            status_word = "approved" if r["status"] == "completed" else r["status"].replace("_", " ")
            when_txt = "today" if days == 0 else ("yesterday" if days == 1 else f"{days} days ago")
            matches.append(
                {
                    "request_id": r["id"],
                    "item": r["item"],
                    "vendor": r["vendor"],
                    "department": r["department"],
                    "requester": r["requester"],
                    "amount": cand_amt,
                    "status": r["status"],
                    "days_ago": days,
                    "similarity": round(min(sim, 0.99), 2),
                    "message": (
                        f"A similar {r['item']} request ({r['department']}, ${cand_amt:,.0f}) "
                        f"was {status_word} {when_txt} ({r['id']})."
                    ),
                }
            )

    matches.sort(key=lambda m: (m["days_ago"] <= 14, m["similarity"], -m["days_ago"]), reverse=True)
    return matches[:limit]


def role_matches_step(role: str, step_id: str, department: str = "") -> bool:
    """Map demo roles to which approval gates they own in the Approver Inbox."""
    r = (role or "Admin").strip().lower()
    if r in ("admin", "administrator"):
        return True
    if r == "employee":
        return False
    sid = (step_id or "").lower()
    dept = (department or "").lower()
    if r == "manager":
        return sid in ("manager_approval", "it_review", "security_review") or "it" in dept or "requesting" in dept
    if r == "finance":
        return sid in ("finance_approval", "executive_approval", "finance_vendor_setup", "legal_review") or "finance" in dept or "executive" in dept
    if r == "procurement":
        return sid in ("vendor_check", "create_po", "compliance_intake", "finance_vendor_setup") or "procurement" in dept
    return True


def compute_what_if_simulation(
    conn: sqlite3.Connection,
    workflow_id: str,
    finance_threshold: float,
    finance_sla_hours: float,
    auto_escalate_pct: float = 0.75,
) -> dict[str, Any]:
    """Simulate changing Finance threshold & SLA against actual historical SQLite data."""
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT ws.request_id, ws.step_id, ws.duration_hours, ws.sla_hours, ws.sla_breached,
                   r.amount, r.urgency, r.department
            FROM workflow_steps ws
            JOIN requests r ON r.id = ws.request_id
            WHERE r.workflow_id = ? AND ws.duration_hours IS NOT NULL AND ws.duration_hours > 0
              AND ws.step_id = 'finance_approval'
            """,
            (workflow_id,),
        ).fetchall()
    ]

    if not rows:
        return {
            "sample_size": 0,
            "baseline_threshold": 3000,
            "new_threshold": finance_threshold,
            "baseline_sla_hours": 24,
            "new_sla_hours": finance_sla_hours,
            "baseline_avg_hours": 0.0,
            "new_avg_hours": 0.0,
            "hours_saved_per_request": 0.0,
            "total_hours_saved": 0.0,
            "bypassed_requests": 0,
            "bypass_pct": 0.0,
            "baseline_breach_rate": 0.0,
            "new_breach_rate": 0.0,
            "breach_rate_delta": 0.0,
            "summary": "No Finance approval history available for this workflow yet.",
        }

    n = len(rows)
    base_avg = sum(float(r["duration_hours"]) for r in rows) / n
    base_breaches = sum(1 for r in rows if r["sla_breached"] or float(r["duration_hours"]) > float(r["sla_hours"]))
    base_breach_rate = (base_breaches / n) * 100.0

    # Auto-escalation at e.g. 75% SLA trims tail wait beyond the escalation point
    escalation_factor = 0.62 if auto_escalate_pct <= 0.6 else (0.72 if auto_escalate_pct <= 0.8 else 0.88)
    bypassed = 0
    new_durs: list[float] = []
    new_breaches = 0

    for r in rows:
        amt = float(r["amount"] or 0.0)
        dur = float(r["duration_hours"])
        if amt < finance_threshold:
            bypassed += 1
            # Bypassing Finance drops wait to near-zero (still goes through Manager!)
            new_durs.append(0.0)
        else:
            # Remaining high-value requests benefit from delegate auto-escalation
            esc_point = finance_sla_hours * auto_escalate_pct
            if dur > esc_point:
                adj_dur = esc_point + (dur - esc_point) * escalation_factor * 0.65
            else:
                adj_dur = dur
            new_durs.append(round(adj_dur, 2))
            if adj_dur > finance_sla_hours:
                new_breaches += 1

    new_avg = sum(new_durs) / n
    remaining = max(n - bypassed, 1)
    new_breach_rate = (new_breaches / n) * 100.0
    hours_saved_total = sum(float(r["duration_hours"]) - nd for r, nd in zip(rows, new_durs))

    return {
        "sample_size": n,
        "baseline_threshold": 3000,
        "new_threshold": finance_threshold,
        "baseline_sla_hours": round(sum(float(r["sla_hours"]) for r in rows) / n, 1),
        "new_sla_hours": finance_sla_hours,
        "auto_escalate_pct": round(auto_escalate_pct * 100),
        "baseline_avg_hours": round(base_avg, 1),
        "new_avg_hours": round(new_avg, 1),
        "hours_saved_per_request": round(hours_saved_total / n, 1),
        "total_hours_saved": round(hours_saved_total, 0),
        "bypassed_requests": bypassed,
        "bypass_pct": round((bypassed / n) * 100.0, 1),
        "remaining_in_finance": n - bypassed,
        "baseline_breach_rate": round(base_breach_rate, 1),
        "new_breach_rate": round(new_breach_rate, 1),
        "breach_rate_delta": round(new_breach_rate - base_breach_rate, 1),
        "remaining_breach_rate": round((new_breaches / remaining) * 100.0, 1),
        "summary": (
            f"Raising threshold to ${finance_threshold:,.0f} bypasses Finance on {bypassed}/{n} historical requests "
            f"({(bypassed/n)*100:.0f}%), saving ~{hours_saved_total/n:.1f}h/request and cutting breach rate from "
            f"{base_breach_rate:.1f}% to {new_breach_rate:.1f}%."
        ),
    }


def build_decision_trail(
    steps: list[dict[str, Any]],
    decisions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build a step-by-step plain-English Decision Trail for the Timeline page."""
    trail: list[dict[str, Any]] = []
    for s in steps:
        sid = s["step_id"]
        matched_decs = [
            d for d in decisions
            if sid in (d.get("step_ids") or []) or d["policy_id"] in (s.get("policy_ids") or [])
        ]
        if matched_decs:
            reasons = [
                {
                    "policy_id": d["policy_id"],
                    "policy_title": d["policy_title"],
                    "clause_id": d["clause_id"],
                    "clause_title": d["clause_title"],
                    "clause_text": d["clause_text"],
                    "reasoning": d["matched_reason"],
                    "action": d["resulting_action"],
                    "severity": d["severity"],
                }
                for d in matched_decs
            ]
            summary = f"Triggered by {', '.join(dict.fromkeys(r['policy_id'] for r in reasons))}: " + reasons[0]["reasoning"]
        else:
            reasons = []
            summary = "Included directly by the workflow YAML configuration to preserve end-to-end auditability."

        trail.append(
            {
                "step_id": sid,
                "step_order": s["step_order"],
                "step_name": s["name"],
                "department": s["department"],
                "status": s["status"],
                "requires_human": bool(s["requires_human"]),
                "plain_english_summary": summary,
                "policies": reasons,
            }
        )
    return trail


def get_budget_for_request(department: str, amount: float) -> float:
    return float(policy_engine.get_budget_status(department, amount).get("utilization", 0.0))
