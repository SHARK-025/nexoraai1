from __future__ import annotations

import math
import sqlite3
from collections import defaultdict
from typing import Any

from backend.policy_engine import policy_engine


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = (len(s) - 1) * pct
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(s[lo], 2)
    return round(s[lo] + (s[hi] - s[lo]) * (idx - lo), 2)


def _suggest_improvement(step_id: str, avg_h: float, sla_h: float, breach_rate: float) -> dict[str, str]:
    over = avg_h - sla_h
    if step_id == "finance_approval" or "finance" in step_id:
        return {
            "type": "raise_threshold",
            "title": "Raise Finance threshold & add delegate approver",
            "description": (
                f"Finance approvals average {avg_h:.1f}h vs {sla_h:.1f}h SLA ({breach_rate:.0f}% breach rate). "
                "Raise the auto-VP/Finance threshold from $3,000 to $4,500 for approved vendors and enable a delegate Controller approver at 75% of SLA."
            ),
            "estimated_impact": f"~{max(over * 0.72, 12.0):.0f}h faster per high-value request",
        }
    if breach_rate >= 30:
        return {
            "type": "auto_escalation",
            "title": "Enable proactive auto-escalation at 75% SLA",
            "description": (
                f"Trigger automated Slack reminder + backup approver assignment at {sla_h * 0.75:.1f}h "
                f"to cut the {breach_rate:.0f}% breach rate."
            ),
            "estimated_impact": f"~{max(over * 0.6, 4.0):.0f}h reduction in tail delay",
        }
    return {
        "type": "delegate_approver",
        "title": "Assign rotating delegate approver",
        "description": "Designate a backup approver during peak launch weeks to keep SLA compliance above 95%.",
        "estimated_impact": "Prevents single-point queue stalls",
    }


def compute_insights(conn: sqlite3.Connection, workflow_id: str | None = None) -> dict[str, Any]:
    params: list[Any] = []
    wf_clause = ""
    if workflow_id:
        wf_clause = "AND r.workflow_id = ?"
        params.append(workflow_id)

    req_rows = [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM requests r WHERE status != 'needs_info' {wf_clause}",
            params,
        ).fetchall()
    ]
    total_requests = len(req_rows)
    completed = sum(1 for r in req_rows if r["status"] == "completed")
    waiting = sum(1 for r in req_rows if r["status"] in ("waiting_for_human", "delayed"))
    delayed_reqs = sum(1 for r in req_rows if r["status"] == "delayed")
    rejected = sum(1 for r in req_rows if r["status"] == "rejected")

    step_rows = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT ws.*, r.workflow_id, r.department AS req_department, r.amount, r.urgency
            FROM workflow_steps ws
            JOIN requests r ON r.id = ws.request_id
            WHERE ws.duration_hours IS NOT NULL AND ws.duration_hours > 0
              AND r.status != 'needs_info' {wf_clause}
            ORDER BY ws.step_order ASC
            """,
            params,
        ).fetchall()
    ]

    grouped: dict[str, dict[str, Any]] = {}
    for s in step_rows:
        sid = s["step_id"]
        g = grouped.setdefault(
            sid,
            {
                "step_id": sid,
                "name": s["name"],
                "department": s["department"],
                "step_type": s["step_type"],
                "requires_human": bool(s["requires_human"]),
                "orders": [],
                "durations": [],
                "slas": [],
                "breaches": 0,
            },
        )
        g["orders"].append(s["step_order"])
        g["durations"].append(float(s["duration_hours"]))
        g["slas"].append(float(s["sla_hours"]))
        if s["sla_breached"] or float(s["duration_hours"]) > float(s["sla_hours"]):
            g["breaches"] += 1

    step_stats: list[dict[str, Any]] = []
    bottlenecks: list[dict[str, Any]] = []
    total_breaches = 0
    total_measured_steps = 0

    for sid, g in grouped.items():
        durs = g["durations"]
        count = len(durs)
        avg_h = round(sum(durs) / count, 2)
        median_h = _percentile(durs, 0.5)
        p90_h = _percentile(durs, 0.9)
        avg_sla = round(sum(g["slas"]) / count, 1)
        breaches = g["breaches"]
        breach_rate = round((breaches / count) * 100, 1)
        avg_order = round(sum(g["orders"]) / count, 2)
        is_bottleneck = bool(g["requires_human"] and (breach_rate >= 30.0 or avg_h > avg_sla))

        total_breaches += breaches
        total_measured_steps += count

        entry = {
            "step_id": sid,
            "name": g["name"],
            "department": g["department"],
            "step_type": g["step_type"],
            "requires_human": g["requires_human"],
            "avg_order": avg_order,
            "count": count,
            "avg_hours": avg_h,
            "median_hours": median_h,
            "p90_hours": p90_h,
            "sla_hours": avg_sla,
            "breach_count": breaches,
            "breach_rate": breach_rate,
            "is_bottleneck": is_bottleneck,
            "ratio_to_sla": round(avg_h / avg_sla, 2) if avg_sla > 0 else 0.0,
        }
        step_stats.append(entry)
        if is_bottleneck:
            bottlenecks.append(
                {
                    **entry,
                    "severity": "critical" if breach_rate >= 50 or avg_h > avg_sla * 1.4 else "warning",
                    "suggestion": _suggest_improvement(sid, avg_h, avg_sla, breach_rate),
                }
            )

    step_stats.sort(key=lambda x: x["avg_order"])
    bottlenecks.sort(key=lambda x: (x["breach_rate"], x["ratio_to_sla"]), reverse=True)

    # Compute avg total cycle time per completed request
    req_durs: dict[str, float] = defaultdict(float)
    for s in step_rows:
        req_durs[s["request_id"]] += float(s["duration_hours"])
    avg_cycle_hours = round(sum(req_durs.values()) / len(req_durs), 1) if req_durs else 0.0

    # Department spend summary
    dept_spend: dict[str, dict[str, Any]] = {}
    for dept, info in policy_engine.department_budgets.items():
        cap = float(info["cap"])
        spent = float(info["spent"])
        dept_spend[dept] = {
            "department": dept,
            "cap": cap,
            "spent": spent,
            "utilization_pct": round((spent / cap) * 100, 1) if cap > 0 else 0.0,
            "request_count": 0,
            "avg_amount": 0.0,
            "_amounts": [],
        }
    for r in req_rows:
        dept = r.get("department") or "Engineering"
        if dept not in dept_spend:
            dept_spend[dept] = {
                "department": dept,
                "cap": 20000.0,
                "spent": 0.0,
                "utilization_pct": 0.0,
                "request_count": 0,
                "avg_amount": 0.0,
                "_amounts": [],
            }
        dept_spend[dept]["request_count"] += 1
        if r.get("amount") is not None:
            dept_spend[dept]["_amounts"].append(float(r["amount"]))

    departments = []
    for d in dept_spend.values():
        amts = d.pop("_amounts")
        d["avg_amount"] = round(sum(amts) / len(amts), 0) if amts else 0.0
        departments.append(d)
    departments.sort(key=lambda x: x["utilization_pct"], reverse=True)

    sla_compliance = (
        round(((total_measured_steps - total_breaches) / total_measured_steps) * 100, 1)
        if total_measured_steps > 0
        else 100.0
    )

    # Process flow edges (consecutive step pairs from stats)
    edges = []
    for i in range(len(step_stats) - 1):
        edges.append(
            {
                "from": step_stats[i]["step_id"],
                "to": step_stats[i + 1]["step_id"],
                "volume": min(step_stats[i]["count"], step_stats[i + 1]["count"]),
            }
        )

    # Delay trend across workflow types
    wf_breakdown = conn.execute(
        """
        SELECT workflow_id, workflow_name, COUNT(*) AS count
        FROM requests WHERE status != 'needs_info'
        GROUP BY workflow_id, workflow_name
        ORDER BY count DESC
        """
    ).fetchall()

    # Live Workflow Status distribution chart data
    status_counts: dict[str, int] = defaultdict(int)
    for r in req_rows:
        status_counts[r["status"]] += 1
    status_breakdown = [
        {"status": st, "label": st.replace("_", " ").title(), "count": cnt}
        for st, cnt in sorted(status_counts.items(), key=lambda item: item[1], reverse=True)
    ]

    # Department workload chart data
    dept_workload_map: dict[str, dict[str, Any]] = {}
    for r in req_rows:
        dep = r.get("department") or "General"
        entry = dept_workload_map.setdefault(
            dep, {"department": dep, "total": 0, "completed": 0, "pending": 0, "delayed": 0}
        )
        entry["total"] += 1
        if r["status"] == "completed":
            entry["completed"] += 1
        elif r["status"] == "delayed":
            entry["delayed"] += 1
        elif r["status"] in ("waiting_for_human", "on_hold", "running"):
            entry["pending"] += 1
    department_workload = sorted(dept_workload_map.values(), key=lambda x: x["total"], reverse=True)

    # Recent activity feed (latest real audit events)
    recent_rows = conn.execute(
        """
        SELECT id, request_id, event_type, actor, message, timestamp
        FROM events
        ORDER BY timestamp DESC, id DESC
        LIMIT 8
        """
    ).fetchall()
    recent_activity = [
        {
            "event_id": f"EVT-{int(row['id']):05d}",
            "request_id": row["request_id"],
            "event_type": row["event_type"],
            "actor": row["actor"],
            "message": row["message"],
            "timestamp": row["timestamp"],
        }
        for row in recent_rows
    ]

    completion_rate_pct = round((completed / total_requests) * 100, 1) if total_requests > 0 else 0.0

    return {
        "kpis": {
            "total_requests": total_requests,
            "completed_requests": completed,
            "waiting_for_human": waiting,
            "active_workflows": waiting,
            "pending_approvals": waiting,
            "delayed_requests": delayed_reqs,
            "rejected_requests": rejected,
            "completion_rate_pct": completion_rate_pct,
            "sla_compliance_pct": sla_compliance,
            "avg_cycle_hours": avg_cycle_hours,
            "bottleneck_count": len(bottlenecks),
            "primary_bottleneck": bottlenecks[0]["name"] if bottlenecks else None,
        },
        "step_stats": step_stats,
        "bottlenecks": bottlenecks,
        "process_flow": {"nodes": step_stats, "edges": edges},
        "department_budgets": departments,
        "department_workload": department_workload,
        "status_breakdown": status_breakdown,
        "recent_activity": recent_activity,
        "workflow_breakdown": [dict(r) for r in wf_breakdown],
    }


def predict_delay(
    conn: sqlite3.Connection,
    workflow_id: str,
    department: str,
    amount: float,
    urgency: str,
    vendor_approved: bool = True,
    step_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Predict likely stall step & breach probability from historical SQLite event logs."""
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT ws.step_id, ws.name, ws.department, ws.sla_hours, ws.duration_hours, ws.sla_breached,
                   ws.requires_human, r.department AS req_dept, r.amount, r.urgency
            FROM workflow_steps ws
            JOIN requests r ON r.id = ws.request_id
            WHERE ws.requires_human = 1 AND ws.duration_hours IS NOT NULL AND ws.duration_hours > 0
              AND r.workflow_id = ?
            """,
            (workflow_id,),
        ).fetchall()
    ]

    if step_ids:
        allowed = set(step_ids)
        filtered = [r for r in rows if r["step_id"] in allowed]
        if filtered:
            rows = filtered

    if not rows:
        # Fallback if workflow has little history yet
        return {
            "likely_stall_step_id": "finance_approval" if workflow_id == "procurement" else "security_review",
            "likely_stall_step_name": "Finance Controller Approval" if workflow_id == "procurement" else "InfoSec SOC 2 Review",
            "risk_level": "medium",
            "breach_probability": 0.42,
            "predicted_wait_hours": 18.0,
            "sla_hours": 24.0,
            "sample_size": 0,
            "factors": ["Insufficient workflow history — using baseline risk estimate."],
            "recommendation": "Enable reminder notification at 75% of SLA window.",
            "step_risks": [],
        }

    # Weight historical samples by similarity to the new request
    by_step: dict[str, dict[str, Any]] = {}
    for r in rows:
        sid = r["step_id"]
        g = by_step.setdefault(
            sid,
            {
                "step_id": sid,
                "name": r["name"],
                "department": r["department"],
                "sla_sum": 0.0,
                "w_sum": 0.0,
                "w_dur": 0.0,
                "w_breach": 0.0,
                "n": 0,
            },
        )
        weight = 1.0
        if (r["req_dept"] or "").lower() == (department or "").lower():
            weight += 1.2
        if (r["urgency"] or "").lower() == (urgency or "").lower():
            weight += 0.9
        hist_amt = float(r["amount"] or 0.0)
        if abs(hist_amt - float(amount or 0.0)) <= 1500:
            weight += 1.0

        dur = float(r["duration_hours"])
        breached = 1.0 if (r["sla_breached"] or dur > float(r["sla_hours"])) else 0.0
        g["w_sum"] += weight
        g["w_dur"] += weight * dur
        g["w_breach"] += weight * breached
        g["sla_sum"] += weight * float(r["sla_hours"])
        g["n"] += 1

    step_risks: list[dict[str, Any]] = []
    for g in by_step.values():
        w = max(g["w_sum"], 1e-6)
        pred_h = g["w_dur"] / w
        prob = g["w_breach"] / w
        sla_h = g["sla_sum"] / w

        # Apply contextual risk adjustments
        if urgency.lower() in ("high", "critical"):
            # Expedited SLAs are 50% tighter, increasing breach risk if queues stall
            sla_eff = max(4.0, sla_h * 0.5)
            if pred_h > sla_eff:
                prob = min(0.95, prob + 0.14)
        else:
            sla_eff = sla_h

        if not vendor_approved and ("finance" in g["step_id"] or "vendor" in g["step_id"]):
            pred_h += 8.0
            prob = min(0.96, prob + 0.15)

        if amount >= 3000 and "finance" in g["step_id"]:
            pred_h += 4.5
            prob = min(0.96, prob + 0.1)

        step_risks.append(
            {
                "step_id": g["step_id"],
                "name": g["name"],
                "department": g["department"],
                "predicted_hours": round(pred_h, 1),
                "sla_hours": round(sla_eff, 1),
                "breach_probability": round(min(max(prob, 0.05), 0.96), 2),
                "sample_size": g["n"],
            }
        )

    step_risks.sort(key=lambda x: (x["breach_probability"], x["predicted_hours"]), reverse=True)
    top = step_risks[0]

    factors = [
        f"Based on {top['sample_size']} historical '{top['name']}' approvals (similarity-weighted)."
    ]
    if amount >= 3000:
        factors.append(f"High purchase amount (${amount:,.0f}) triggers extra Finance Controller scrutiny.")
    if urgency.lower() in ("high", "critical"):
        factors.append(f"{urgency.upper()} urgency halves the approval SLA per POL-003.1, increasing breach risk.")
    if not vendor_approved:
        factors.append("Non-approved vendor adds Procurement exception review overhead (POL-002.2).")

    p = top["breach_probability"]
    risk_level = "high" if p >= 0.6 else ("medium" if p >= 0.35 else "low")

    return {
        "likely_stall_step_id": top["step_id"],
        "likely_stall_step_name": top["name"],
        "risk_level": risk_level,
        "breach_probability": top["breach_probability"],
        "predicted_wait_hours": top["predicted_hours"],
        "sla_hours": top["sla_hours"],
        "sample_size": top["sample_size"],
        "factors": factors,
        "recommendation": (
            f"Pre-notify {top['department']} lead and schedule auto-escalation at {top['sla_hours'] * 0.75:.1f}h."
            if risk_level != "low"
            else "Low stall risk — standard SLA monitoring is sufficient."
        ),
        "step_risks": step_risks,
    }
