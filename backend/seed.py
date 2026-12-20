from __future__ import annotations

import argparse
import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.database import db_session, init_db, log_event
from backend.policy_engine import policy_engine
from backend.workflow_generator import generate_workflow_steps
from backend.workflow_loader import get_workflow


PROCUREMENT_ITEMS = [
    ("MacBook Pro 16-inch M4 Max", "Apple", 3899, "Engineering"),
    ("MacBook Pro 14-inch M4 Pro", "Apple", 2499, "Engineering"),
    ("MacBook Pro 16-inch M4 Pro", "Apple", 3299, "Design"),
    ("MacBook Air 15-inch M3", "Apple", 1499, "Marketing"),
    ("Dell XPS 15 OLED", "Dell", 2150, "Design"),
    ("Dell Precision 5690 Workstation", "Dell", 4120, "Engineering"),
    ("Dell Latitude 7450", "Dell", 1680, "Sales"),
    ("Lenovo ThinkPad X1 Carbon Gen 12", "Lenovo", 1950, "Operations"),
    ("Lenovo ThinkPad P1 Gen 7", "Lenovo", 3450, "Engineering"),
    ("HP EliteBook 840 G11", "HP", 1590, "HR"),
    ("HP ZBook Studio G11", "HP", 3680, "Design"),
    ("Surface Laptop Studio 2", "Microsoft", 2699, "Sales"),
    ("Monitor + Dock Bundle (Dell U3223QE)", "CDW", 890, "Finance"),
    ("Custom ML Laptop", "TechBazaar Reseller", 4600, "Engineering"),
    ("MacBook Pro 14-inch M4 Max", "Apple", 3599, "Engineering"),
    ("Dual-Monitor Executive Setup", "B&H", 1320, "Marketing"),
    ("High-Memory Dev Workstation", "CDW", 5450, "Engineering"),
]

VENDOR_ITEMS = [
    ("CloudPulse Analytics", "SaaS Telemetry Platform", 12000, "Engineering", "confidential"),
    ("PrintFast Supplies", "Marketing Print Collateral", 3500, "Marketing", "public"),
    ("SignalFlow Data", "BI Data Connector", 8400, "Finance", "internal"),
    ("BrightHire Recruiting", "Talent Sourcing Suite", 6200, "HR", "confidential"),
    ("LogiTrack Freight", "Regional Shipping Partner", 4800, "Operations", "internal"),
    ("DeckForge Agency", "Sales Enablement Design", 9500, "Sales", "internal"),
]

REQUESTERS = [
    "Maya Lin", "Jordan Patel", "Priya Nair", "Alex Rivera", "Sofia Chen",
    "Ethan Brooks", "Nadia Okafor", "Liam Kapoor", "Hannah Kim", "Marcus Bell",
    "Aria Sharma", "Noah Diaz", "Chloe Park", "Devon Grant",
]

APPROVERS = {
    "manager_approval": "Rachel Meyer (Dept Manager)",
    "it_review": "Kevin Zhao (IT Security Lead)",
    "finance_approval": "David Morales (Finance Controller)",
    "executive_approval": "Elena Vance (CFO)",
    "security_review": "Tariq Hassan (InfoSec Architect)",
    "legal_review": "Claire Bennett (Legal Counsel)",
    "finance_vendor_setup": "Anita Rao (AP Manager)",
}


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _seed_historical_request(
    conn: sqlite3.Connection,
    rng: random.Random,
    req_id: str,
    workflow_id: str,
    extracted: dict[str, Any],
    raw_text: str,
    days_ago: int,
) -> None:
    wf = get_workflow(workflow_id)
    pr = policy_engine.evaluate(workflow_id, extracted, raw_text, use_embeddings=False)
    steps = generate_workflow_steps(workflow_id, extracted, pr)

    start_dt = datetime.now(timezone.utc) - timedelta(days=days_ago, hours=rng.randint(1, 10))
    cur_dt = start_dt

    conn.execute(
        """
        INSERT INTO requests (
            id, workflow_id, workflow_name, raw_text, status, extracted_json,
            missing_fields_json, extraction_mode, item, vendor, amount, urgency,
            requester, department, justification, is_demo, is_historical,
            created_at, updated_at, completed_at
        ) VALUES (?, ?, ?, ?, 'completed', ?, '[]', 'seed', ?, ?, ?, ?, ?, ?, ?, 0, 1, ?, ?, ?)
        """,
        (
            req_id,
            workflow_id,
            wf["name"],
            raw_text,
            json.dumps(extracted),
            extracted.get("item"),
            extracted.get("vendor"),
            extracted.get("amount"),
            extracted.get("urgency"),
            extracted.get("requester"),
            extracted.get("department"),
            extracted.get("justification"),
            _iso(start_dt),
            _iso(start_dt),
            _iso(start_dt),
        ),
    )

    for d in pr["decisions"]:
        conn.execute(
            """
            INSERT INTO policy_decisions (
                request_id, decision_id, policy_id, policy_title, clause_id,
                clause_title, clause_text, matched_reason, resulting_action,
                severity, retrieval_score, retrieval_method, step_ids_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req_id,
                d["decision_id"],
                d["policy_id"],
                d["policy_title"],
                d["clause_id"],
                d["clause_title"],
                d["clause_text"],
                d["matched_reason"],
                d["resulting_action"],
                d["severity"],
                d["retrieval_score"],
                d["retrieval_method"],
                json.dumps(d["step_ids"]),
                _iso(start_dt),
            ),
        )

    approved_by = []
    for s in steps:
        sid = s["step_id"]
        sla_h = float(s["sla_hours"])

        # Deliberately make finance_approval the unmistakable bottleneck!
        if sid == "finance_approval":
            if rng.random() < 0.78:
                dur_h = round(rng.uniform(max(sla_h * 1.45, 28.0), max(sla_h * 2.8, 66.0)), 1)
            else:
                dur_h = round(rng.uniform(max(sla_h * 0.55, 8.0), sla_h * 0.95), 1)
        elif sid == "manager_approval":
            dur_h = round(rng.uniform(1.2, max(sla_h * 0.92, 6.0)), 1)
            if rng.random() < 0.14:
                dur_h = round(sla_h * rng.uniform(1.1, 1.45), 1)
        elif sid == "it_review":
            dur_h = round(rng.uniform(2.0, max(sla_h * 0.95, 9.0)), 1)
            if rng.random() < 0.18:
                dur_h = round(sla_h * rng.uniform(1.1, 1.5), 1)
        elif sid == "legal_review":
            dur_h = round(rng.uniform(12.0, 38.0), 1)
        elif sid in ("security_review", "executive_approval", "finance_vendor_setup"):
            dur_h = round(rng.uniform(4.0, sla_h * 1.15), 1)
        else:
            dur_h = round(rng.uniform(0.05, 0.25), 2)

        step_start = cur_dt
        step_end = step_start + timedelta(hours=dur_h)
        breached = 1 if (s["requires_human"] and dur_h > sla_h) else 0
        actor = APPROVERS.get(sid, s["approver"]) if s["requires_human"] else s["approver"]
        if s["requires_human"]:
            approved_by.append(f"{actor} ({s['name']})")

        conn.execute(
            """
            INSERT INTO workflow_steps (
                request_id, step_id, step_order, name, department, approver,
                step_type, tool_name, sensitive, requires_human, sla_hours,
                base_sla_hours, escalation_path, description, status, sla_breached,
                decision_by, decision_comment, policy_ids_json, started_at,
                completed_at, duration_hours
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'done', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req_id,
                sid,
                s["step_order"],
                s["name"],
                s["department"],
                s["approver"],
                s["step_type"],
                s["tool_name"],
                int(s["sensitive"]),
                int(s["requires_human"]),
                sla_h,
                s["base_sla_hours"],
                s["escalation_path"],
                s["description"],
                breached,
                actor if s["requires_human"] else None,
                "Approved per policy review" if s["requires_human"] else None,
                json.dumps(s["policy_ids"]),
                _iso(step_start),
                _iso(step_end),
                dur_h,
            ),
        )

        log_event(
            conn,
            request_id=req_id,
            step_id=sid,
            event_type="human_approved" if s["requires_human"] else "step_completed",
            actor=actor,
            message=f"{'Approved' if s['requires_human'] else 'Completed'} '{s['name']}' in {dur_h:.1f}h"
            + (" (SLA breached)" if breached else ""),
            timestamp=_iso(step_end),
        )

        cur_dt = step_end + timedelta(minutes=rng.randint(5, 25))

    if workflow_id == "procurement":
        po_num = f"PO-2026-{req_id.split('-')[-1]}"
        conn.execute(
            """
            INSERT OR IGNORE INTO purchase_orders (
                po_number, request_id, item, vendor, department, requester,
                amount, status, approved_by_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'issued', ?, ?)
            """,
            (
                po_num,
                req_id,
                extracted["item"],
                extracted["vendor"],
                extracted["department"],
                extracted["requester"],
                extracted["amount"],
                json.dumps(approved_by),
                _iso(cur_dt),
            ),
        )

    conn.execute(
        "UPDATE requests SET updated_at = ?, completed_at = ? WHERE id = ?",
        (_iso(cur_dt), _iso(cur_dt), req_id),
    )


def _seed_live_inbox_requests(conn: sqlite3.Connection) -> None:
    """Create 3 realistic active items sitting in the Approver Inbox (1 already delayed)."""
    from backend.execution_engine import advance_workflow, simulate_step_delay

    samples = [
        (
            "REQ-LIVE-01",
            "procurement",
            {
                "item": "MacBook Pro 16-inch M4 Max",
                "vendor": "Apple",
                "amount": 3899.0,
                "urgency": "high",
                "requester": "Maya Lin",
                "department": "Engineering",
                "justification": "Primary laptop failed during Q4 release freeze; urgent replacement needed.",
            },
            "Need a MacBook Pro 16-inch M4 Max from Apple ($3,899) urgently for Engineering — primary laptop failed during release freeze. Requester: Maya Lin.",
            True,  # delay at Finance
        ),
        (
            "REQ-LIVE-02",
            "procurement",
            {
                "item": "Dell Precision 5690 Workstation",
                "vendor": "Dell",
                "amount": 4120.0,
                "urgency": "medium",
                "requester": "Jordan Patel",
                "department": "Design",
                "justification": "3D rendering workstation upgrade for upcoming product keynote assets.",
            },
            "Requesting a Dell Precision 5690 Workstation ($4,120) for Design keynote rendering. Requester: Jordan Patel.",
            False,
        ),
        (
            "REQ-LIVE-03",
            "vendor_onboarding",
            {
                "vendor": "CloudPulse Analytics",
                "item": "SaaS Telemetry Platform",
                "amount": 12000.0,
                "urgency": "high",
                "requester": "Priya Nair",
                "department": "Engineering",
                "data_access_level": "confidential",
                "justification": "Real-time production observability for microservice launch.",
            },
            "Onboard CloudPulse Analytics ($12,000/yr, confidential data access) urgently for Engineering telemetry. Requester: Priya Nair.",
            False,
        ),
    ]

    for req_id, wf_id, ext, raw_text, make_delayed in samples:
        wf = get_workflow(wf_id)
        pr = policy_engine.evaluate(wf_id, ext, raw_text, use_embeddings=False)
        steps = generate_workflow_steps(wf_id, ext, pr)
        now = datetime.now(timezone.utc)
        created = _iso(now - timedelta(hours=36 if make_delayed else 4))

        conn.execute(
            """
            INSERT INTO requests (
                id, workflow_id, workflow_name, raw_text, status, extracted_json,
                missing_fields_json, extraction_mode, item, vendor, amount, urgency,
                requester, department, justification, is_demo, is_historical,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'running', ?, '[]', 'seed', ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
            """,
            (
                req_id, wf_id, wf["name"], raw_text, json.dumps(ext),
                ext["item"], ext["vendor"], ext["amount"], ext["urgency"],
                ext["requester"], ext["department"], ext["justification"],
                created, created,
            ),
        )
        for d in pr["decisions"]:
            conn.execute(
                """
                INSERT INTO policy_decisions (
                    request_id, decision_id, policy_id, policy_title, clause_id,
                    clause_title, clause_text, matched_reason, resulting_action,
                    severity, retrieval_score, retrieval_method, step_ids_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    req_id, d["decision_id"], d["policy_id"], d["policy_title"],
                    d["clause_id"], d["clause_title"], d["clause_text"],
                    d["matched_reason"], d["resulting_action"], d["severity"],
                    d["retrieval_score"], d["retrieval_method"],
                    json.dumps(d["step_ids"]), created,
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
                    req_id, s["step_id"], s["step_order"], s["name"], s["department"],
                    s["approver"], s["step_type"], s["tool_name"], int(s["sensitive"]),
                    int(s["requires_human"]), s["sla_hours"], s["base_sla_hours"],
                    s["escalation_path"], s["description"], json.dumps(s["policy_ids"]),
                ),
            )
        advance_workflow(conn, req_id)
        if make_delayed:
            # Fast-forward Manager & IT Review as done so it stalls right at Finance Approval
            from backend.execution_engine import approve_step
            approve_step(conn, req_id, "manager_approval", "Rachel Meyer", "Verified launch urgency")
            approve_step(conn, req_id, "it_review", "Kevin Zhao", "MDM enrollment confirmed")
            simulate_step_delay(conn, req_id, "finance_approval", extra_hours=26.5)


def seed_database(reset: bool = False) -> dict[str, int]:
    init_db()
    with db_session() as conn:
        existing = conn.execute("SELECT COUNT(*) AS cnt FROM requests").fetchone()["cnt"]
        if existing > 0 and not reset:
            return {"seeded": 0, "existing": existing}

        if reset:
            for tbl in ("tool_logs", "events", "policy_decisions", "workflow_steps", "purchase_orders", "requests"):
                conn.execute(f"DELETE FROM {tbl}")

        rng = random.Random(42)
        count = 0

        # 46 Procurement historical requests (weighted slightly toward >= $3k so Finance bottleneck shines)
        for i in range(1, 47):
            item, vendor, base_amt, dept = rng.choice(PROCUREMENT_ITEMS)
            if i % 3 == 0:
                # Bias toward high-value laptops so finance_approval has rich bottleneck signal
                item, vendor, base_amt, dept = rng.choice([p for p in PROCUREMENT_ITEMS if p[2] >= 3000])
            amt = round(base_amt + rng.choice([-100, 0, 0, 150, 250]), 2)
            urgency = rng.choices(["low", "medium", "high", "critical"], weights=[12, 46, 32, 10])[0]
            requester = rng.choice(REQUESTERS)
            extracted = {
                "item": item,
                "vendor": vendor,
                "amount": amt,
                "urgency": urgency,
                "requester": requester,
                "department": dept,
                "justification": rng.choice([
                    "New hire onboarding hardware allocation.",
                    "Current machine battery and thermals degraded severely.",
                    "Required for Q4 product release and local builds.",
                    "Replaced damaged device outside warranty.",
                ]),
            }
            raw_text = f"Need {item} from {vendor} (${amt:,.0f}) for {dept} ({urgency} urgency). Requester: {requester}."
            _seed_historical_request(
                conn, rng, f"REQ-2026-{100 + i}", "procurement", extracted, raw_text, days_ago=rng.randint(2, 58)
            )
            count += 1

        # 6 Vendor Onboarding historical requests (demonstrates 2nd config-driven workflow!)
        for i, (vendor, service, amt, dept, access) in enumerate(VENDOR_ITEMS, start=1):
            requester = rng.choice(REQUESTERS)
            urgency = rng.choice(["medium", "high"])
            extracted = {
                "vendor": vendor,
                "item": service,
                "amount": float(amt),
                "urgency": urgency,
                "requester": requester,
                "department": dept,
                "data_access_level": access,
                "justification": f"Strategic vendor needed for {dept} {service.lower()} roadmap.",
            }
            raw_text = f"Onboard {vendor} for {service} (${amt:,.0f}/yr, {access} access) for {dept}."
            _seed_historical_request(
                conn, rng, f"REQ-2026-{200 + i}", "vendor_onboarding", extracted, raw_text, days_ago=rng.randint(3, 50)
            )
            count += 1

        _seed_live_inbox_requests(conn)
        count += 3

        return {"seeded": count, "existing": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed FlowSense SQLite database with mock historical requests.")
    parser.add_argument("--reset", action="store_true", help="Clear existing data before seeding")
    args = parser.parse_args()
    result = seed_database(reset=args.reset)
    print(f"FlowSense seed complete: {result}")
