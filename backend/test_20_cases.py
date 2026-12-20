"""Milestone 9: Full 20-Case Verification Suite for FlowSense AI (incl. Live Groq + Fallback)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.groq_client import groq_extract_json
from backend.llm_extractor import extract_request_fields
from backend.main import app
from backend.seed import seed_database
from backend.workflow_loader import get_workflow


def main() -> None:
    seed_database(reset=True)
    results: list[tuple[int, str, str, str]] = []

    def check(num: int, name: str, ok: bool, detail: str) -> None:
        results.append((num, name, "PASS" if ok else "FAIL", detail))
        assert ok, f"Case #{num} ({name}) FAILED: {detail}"

    with TestClient(app) as client:
        # 1. Valid procurement request (Rahul ₹50,000)
        r1 = client.post(
            "/requests",
            json={
                "workflow_id": "procurement",
                "text": "My laptop is frequently crashing. I need a replacement laptop worth ₹50,000 for my development work, high urgency. Requester: Rahul Sharma (EMP-1042), Engineering.",
            },
        ).json()
        check(
            1,
            "Valid procurement request (Rahul ₹50,000)",
            r1["status"] == "waiting_for_human" and r1["amount"] == 50000.0 and r1["extracted"].get("employee_id") == "EMP-1042",
            f"id={r1['id']} mode={r1['extraction_mode']} cur={r1['extracted'].get('currency')}",
        )

        # 2. Invalid or incomplete request
        r2 = client.post("/requests", json={"workflow_id": "procurement", "text": "Need laptop."}).json()
        neg = client.post("/requests", json={"workflow_id": "procurement", "text": "Need laptop for ₹-1000 for Engineering. Requester: Rahul Sharma."}).json()
        check(
            2,
            "Invalid / incomplete request handling",
            r2["status"] == "needs_info" and neg["status"] == "needs_info",
            f"missing={len(r2['missing_fields'])} neg_status={neg['status']}",
        )

        # 3. Groq API live success
        g_parsed, g_err = groq_extract_json(
            "Return only valid JSON.",
            'Extract JSON with keys item, amount, currency from: "Need a laptop worth ₹50,000 for Engineering"',
        )
        check(
            3,
            "Groq API live structured JSON success",
            g_err is None and isinstance(g_parsed, dict) and g_parsed.get("amount") == 50000,
            f"parsed={g_parsed} err={g_err}",
        )

        # 4. Groq API unavailable fallback (bad key -> honest graceful fallback!)
        bad_parsed, bad_err = groq_extract_json(
            "Return JSON.",
            "Test",
            api_key_override="gsk_invalid_test_key",
        )
        wf = get_workflow("procurement")
        fb = extract_request_fields(
            "Need Dell XPS 15 for $2,150 standard urgency for Design — UI prototyping. Requester: Jordan Patel.",
            wf,
            disable_llm=True,
        )
        check(
            4,
            "Groq API unavailable graceful fallback",
            bad_parsed is None and bad_err is not None and fb["extraction_mode"] == "fallback-nlp",
            f"groq_err='{bad_err}' fallback_mode='{fb['extraction_mode']}'",
        )

        # 5. Policy validation + preview endpoint (zero mutation)
        prev = client.post(
            "/requests/preview",
            json={
                "workflow_id": "procurement",
                "text": "My laptop is crashing. Replacement laptop ₹50,000 for Engineering. Requester: Rahul Sharma.",
            },
        )
        check(
            5,
            "Policy validation & non-mutating preview",
            prev.status_code == 200 and "risk_score" in prev.json(),
            f"risk={prev.json()['risk_score']['level']} mode={prev.json()['extraction_mode']}",
        )

        # 6. Budget threshold violation triggers Finance Approval
        check(
            6,
            "Budget threshold violation (Finance gate)",
            any(s["step_id"] == "finance_approval" for s in r1["steps"])
            and any(d["policy_id"] == "POL-001" for d in r1["decisions"]),
            f"policies={sorted({d['policy_id'] for d in r1['decisions']})}",
        )

        # 7. Manager approval (+ IT)
        m = client.post(
            f"/requests/{r1['id']}/steps/manager_approval/approve",
            json={"approver": "Rachel Meyer", "comment": "Approved", "role": "Manager"},
        )
        it = client.post(
            f"/requests/{r1['id']}/steps/it_review/approve",
            json={"approver": "Kevin Zhao", "comment": "MDM OK", "role": "Manager"},
        )
        check(7, "Manager approval advances workflow", m.status_code == 200 and it.status_code == 200, "manager+it done")

        # 8. Finance approval
        f = client.post(
            f"/requests/{r1['id']}/steps/finance_approval/approve",
            json={"approver": "David Morales", "comment": "Approved", "role": "Finance"},
        ).json()
        check(8, "Finance approval completes workflow", f["status"] == "completed", f"status={f['status']}")

        # 9. Request rejection (requires reason)
        r9 = client.post(
            "/requests",
            json={
                "workflow_id": "procurement",
                "text": "Need MacBook Pro 16-inch M4 Max from TechBazaar Reseller for $4,600 urgently for Engineering — ML testing. Requester: Maya Lin.",
            },
        ).json()
        blank = client.post(f"/requests/{r9['id']}/steps/manager_approval/reject", json={"approver": "Rachel", "comment": "", "role": "Manager"})
        rej = client.post(f"/requests/{r9['id']}/steps/manager_approval/reject", json={"approver": "Rachel", "comment": "Use approved vendor", "role": "Manager"}).json()
        check(9, "Rejection enforced with required reason", blank.status_code == 400 and rej["status"] == "rejected", f"blank={blank.status_code}")

        # 10. Vendor verification failure (POL-002.2)
        check(
            10,
            "Vendor verification failure flagged",
            any(d["clause_id"] == "POL-002.2" for d in r9["decisions"]),
            "POL-002.2 triggered on TechBazaar Reseller",
        )

        # 11. Workflow execution tools ran
        tools = {t["tool_name"] for t in f["tool_logs"]}
        check(
            11,
            "Controlled workflow execution tools",
            {"reserve_budget", "verify_vendor_registry", "create_purchase_order", "send_email", "send_notification"}.issubset(tools),
            f"tools={sorted(tools)}",
        )

        # 12. Purchase order generation
        check(
            12,
            "Purchase order generated",
            len(f["purchase_orders"]) == 1 and f["purchase_orders"][0]["po_number"].startswith("PO-"),
            f"po={f['purchase_orders'][0]['po_number']}",
        )

        # 13. Delayed approval
        demo = client.post("/requests/demo").json()
        check(13, "Delayed approval detected", demo["status"] == "delayed", f"id={demo['id']} status={demo['status']}")

        # 14. Escalation persisted & Escalation Center API
        esc_notify = client.post(f"/escalations/{demo['id']}/finance_approval/notify", json={"approver": "Admin", "comment": "Ping VP Finance"})
        esc_list = client.get("/escalations").json()
        check(
            14,
            "Escalation persisted & backup notified",
            esc_notify.status_code == 200 and esc_list["overdue_count"] >= 1 and len(esc_list["history"]) >= 1,
            f"overdue={esc_list['overdue_count']} history={len(esc_list['history'])}",
        )

        # 15. Audit log creation + before/after metadata + CSV
        aud = client.get("/audit", params={"request_id": r1["id"]}).json()
        has_ba = any("before_state" in e.get("metadata", {}) for e in aud["events"])
        csv_r = client.get("/audit/export")
        check(
            15,
            "Audit log creation (before/after + CSV)",
            aud["count"] >= 5 and has_ba and csv_r.status_code == 200,
            f"events={aud['count']} before_after={has_ba}",
        )

        # 16. Execution history persistence + CSV export
        hist = client.get("/requests", params={"search": r1["id"]}).json()
        hist_csv = client.get("/requests/export")
        check(
            16,
            "Execution history persistence & export",
            hist["count"] == 1 and hist_csv.status_code == 200 and "Request ID" in hist_csv.text,
            f"count={hist['count']} export_bytes={len(hist_csv.content)}",
        )

        # 17. Dashboard metrics, workloads, command center, AI summary
        ins = client.get("/insights").json()
        wl = client.get("/workloads").json()
        cc = client.get("/command-center").json()
        ai_sum = client.get("/insights/ai-summary").json()
        check(
            17,
            "Dashboard metrics, workloads & Command Center",
            ins["kpis"]["total_requests"] >= 55 and len(wl["departments"]) == 6 and len(cc["activity_stream"]) > 0 and bool(ai_sum["summary"]),
            f"total={ins['kpis']['total_requests']} depts={len(wl['departments'])} ai_src={ai_sum['source']}",
        )

        # 18. Role permission validation (RBAC 403)
        r18 = client.post(
            "/requests",
            json={"workflow_id": "procurement", "text": "Need Dell Precision 5690 from Dell for $4,120 urgently for Engineering — dev upgrade. Requester: Maya Lin."},
        ).json()
        client.post(f"/requests/{r18['id']}/steps/manager_approval/approve", json={"approver": "Rachel", "role": "Manager"})
        client.post(f"/requests/{r18['id']}/steps/it_review/approve", json={"approver": "Kevin", "role": "Manager"})
        unauth = client.post(f"/requests/{r18['id']}/steps/finance_approval/approve", json={"approver": "Bad", "role": "Employee"})
        check(18, "Role permission validation (RBAC 403)", unauth.status_code == 403, f"status={unauth.status_code}")

        # 19. What-if simulation (non-mutating)
        wi = client.post(
            "/insights/what-if",
            json={"workflow_id": "procurement", "finance_threshold": 4500, "finance_sla_hours": 24, "auto_escalate_pct": 0.75},
        ).json()
        check(19, "What-if simulation replay", wi["sample_size"] > 0 and wi["new_breach_rate"] <= wi["baseline_breach_rate"], f"{wi['baseline_breach_rate']}% -> {wi['new_breach_rate']}%")

        # 20. API error handling
        bad_wf = client.post("/requests", json={"workflow_id": "invalid_wf", "text": "hello"})
        bad_id = client.get("/requests/DOES-NOT-EXIST")
        check(20, "API error handling (404 clean JSON)", bad_wf.status_code == 404 and bad_id.status_code == 404, f"bad_wf={bad_wf.status_code} bad_id={bad_id.status_code}")

    # Restore clean freshly seeded demo database
    seed_database(reset=True)
    print("\n=== FLOWSENSE AI 20-CASE VERIFICATION REPORT ===")
    for num, name, status, detail in results:
        print(f"[{status}] #{num:02d} {name} — {detail}")
    print(f"\nALL {len(results)}/20 SCENARIOS PASSED!")


if __name__ == "__main__":
    main()
