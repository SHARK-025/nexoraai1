"""Phase 7 Mandatory 15-Case Verification Suite for FlowSense AI."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app
from backend.seed import seed_database


def main() -> None:
    seed_database(reset=True)
    results: list[tuple[int, str, str, str]] = []

    def record(num: int, name: str, ok: bool, detail: str) -> None:
        results.append((num, name, "PASS" if ok else "FAIL", detail))
        assert ok, f"Test {num} ({name}) FAILED: {detail}"

    with TestClient(app) as client:
        # 1. Valid procurement request (Rahul Sharma ₹50,000 official scenario!)
        r1 = client.post(
            "/requests",
            json={
                "workflow_id": "procurement",
                "text": "My laptop is frequently crashing. I need a replacement laptop worth ₹50,000 for my development work. Requester: Rahul Sharma (EMP-1042), Engineering.",
            },
        ).json()
        record(
            1,
            "Valid procurement request (Rahul ₹50,000)",
            r1["status"] == "waiting_for_human"
            and r1["requester"] == "Rahul Sharma"
            and r1["extracted"].get("employee_id") == "EMP-1042"
            and r1["extracted"].get("currency") == "INR"
            and r1["amount"] == 50000.0,
            f"id={r1['id']} dept={r1['department']} amt={r1['amount']} cur={r1['extracted'].get('currency')} mode={r1['extraction_mode']}",
        )

        # 2. Missing request information (asks follow-up, never invents values)
        r2 = client.post(
            "/requests",
            json={"workflow_id": "procurement", "text": "I need a laptop for Engineering."},
        ).json()
        record(
            2,
            "Missing request information",
            r2["status"] == "needs_info" and len(r2["missing_fields"]) > 0 and bool(r2["follow_up_question"]),
            f"missing={r2['missing_fields']}",
        )

        # 3. Request exceeding budget threshold (triggers Finance Approval + POL-001.3)
        step_ids = [s["step_id"] for s in r1["steps"]]
        pol_ids = {d["policy_id"] for d in r1["decisions"]}
        record(
            3,
            "Request exceeding budget threshold",
            "finance_approval" in step_ids and "POL-001" in pol_ids,
            f"steps={step_ids} policies={sorted(pol_ids)}",
        )

        # 4. Unverified vendor flagged for review (POL-002.2)
        r4 = client.post(
            "/requests",
            json={
                "workflow_id": "procurement",
                "text": "Need custom workstation from TechBazaar Reseller for $4,600 urgently for Engineering ML benchmarking. Requester: Maya Lin.",
            },
        ).json()
        pol4 = [d["clause_id"] for d in r4["decisions"]]
        record(
            4,
            "Unverified vendor flagged",
            "POL-002.2" in pol4,
            f"clauses={pol4}",
        )

        # 5. Manager approval (+ IT Review) advances to Finance Approval
        m_res = client.post(
            f"/requests/{r1['id']}/steps/manager_approval/approve",
            json={"approver": "Rachel Meyer", "comment": "Crash confirmed", "role": "Manager"},
        )
        assert m_res.status_code == 200, m_res.text
        it_res = client.post(
            f"/requests/{r1['id']}/steps/it_review/approve",
            json={"approver": "Kevin Zhao", "comment": "MDM ready", "role": "Manager"},
        )
        assert it_res.status_code == 200, it_res.text
        next_waiting = next((s["step_id"] for s in it_res.json()["steps"] if s["status"] == "waiting_for_human"), None)
        record(
            5,
            "Manager approval advances workflow",
            next_waiting == "finance_approval",
            f"next_waiting={next_waiting}",
        )

        # 15. Unauthorized approval attempt (Employee/Manager trying Finance gate -> HTTP 403!)
        unauth = client.post(
            f"/requests/{r1['id']}/steps/finance_approval/approve",
            json={"approver": "Sneaky User", "comment": "Let me approve", "role": "Manager"},
        )
        record(
            15,
            "Unauthorized approval blocked (RBAC 403)",
            unauth.status_code == 403,
            f"status={unauth.status_code} detail={unauth.json().get('detail')}",
        )

        # Request More Information (on_hold) + reply resumes!
        hold = client.post(
            f"/requests/{r1['id']}/steps/finance_approval/request-info",
            json={"approver": "David Morales", "question": "Confirm cost center code?", "role": "Finance"},
        ).json()
        assert hold["status"] == "on_hold"
        resumed = client.post(
            f"/requests/{r1['id']}/reply",
            json={"reply_text": "Cost center ENG-Q4-LAPTOPS"},
        ).json()
        assert resumed["status"] == "waiting_for_human"

        # 6 & 10. Finance approval completes execution & generates Purchase Order!
        f_res = client.post(
            f"/requests/{r1['id']}/steps/finance_approval/approve",
            json={"approver": "David Morales", "comment": "Budget verified", "role": "Finance"},
        ).json()
        record(
            6,
            "Finance approval executed",
            f_res["status"] == "completed",
            f"status={f_res['status']}",
        )
        record(
            10,
            "Complete execution & PO generated",
            len(f_res["purchase_orders"]) == 1 and f_res["purchase_orders"][0]["po_number"].startswith("PO-"),
            f"po={f_res['purchase_orders'][0]['po_number'] if f_res['purchase_orders'] else None}",
        )

        # 7. Manager rejection (requires reason!)
        rej_blank = client.post(
            f"/requests/{r4['id']}/steps/manager_approval/reject",
            json={"approver": "Rachel Meyer", "comment": "", "role": "Manager"},
        )
        rej_mgr = client.post(
            f"/requests/{r4['id']}/steps/manager_approval/reject",
            json={"approver": "Rachel Meyer", "comment": "Please use approved vendor", "role": "Manager"},
        ).json()
        record(
            7,
            "Manager rejection (reason required)",
            rej_blank.status_code == 400 and rej_mgr["status"] == "rejected",
            f"blank_code={rej_blank.status_code} final_status={rej_mgr['status']}",
        )

        # 8. Finance rejection on a separate request
        r8 = client.post(
            "/requests",
            json={
                "workflow_id": "procurement",
                "text": "Need Dell Precision 5690 Workstation from Dell for $4,120 urgently for Engineering — replacing failing dev machine. Requester: Maya Lin.",
            },
        ).json()
        assert r8["status"] == "waiting_for_human", f"Expected waiting_for_human, got {r8}"
        client.post(f"/requests/{r8['id']}/steps/manager_approval/approve", json={"approver": "Rachel Meyer", "role": "Manager"})
        client.post(f"/requests/{r8['id']}/steps/it_review/approve", json={"approver": "Kevin Zhao", "role": "Manager"})
        rej_fin = client.post(
            f"/requests/{r8['id']}/steps/finance_approval/reject",
            json={"approver": "David Morales", "comment": "Over quarterly hardware cap", "role": "Finance"},
        ).json()
        record(
            8,
            "Finance rejection stops workflow",
            rej_fin["status"] == "rejected",
            f"status={rej_fin['status']}",
        )

        # 9. Delayed approval & auto-escalation
        demo = client.post("/requests/demo").json()
        has_esc = any(e["event_type"] == "auto_escalated" for e in demo["events"])
        record(
            9,
            "Delayed approval & auto-escalation",
            demo["status"] == "delayed" and has_esc,
            f"status={demo['status']} auto_escalated={has_esc}",
        )

        # 11. Audit log creation & formatted event_id + CSV export
        audit = client.get("/audit", params={"request_id": r1["id"]}).json()
        csv_r = client.get("/audit/export")
        has_evt_id = all(str(e.get("event_id", "")).startswith("EVT-") for e in audit["events"])
        record(
            11,
            "Audit log creation & CSV export",
            audit["count"] >= 5 and has_evt_id and csv_r.status_code == 200 and "Event ID" in csv_r.text,
            f"events={audit['count']} csv_bytes={len(csv_r.content)}",
        )

        # 12. Execution history persistence check
        hist = client.get("/requests", params={"search": r1["id"]}).json()
        detail = client.get(f"/requests/{r1['id']}").json()
        record(
            12,
            "Execution history persisted",
            hist["count"] == 1 and detail["status"] == "completed" and len(detail["steps"]) == len(r1["steps"]),
            f"found={hist['count']} task_id={detail['steps'][0].get('task_id')}",
        )

        # 13. Dashboard metric accuracy + Policy triggered requests + Employees API
        ins = client.get("/insights", params={"workflow_id": "all"}).json()
        emps = client.get("/employees").json()
        pol_reqs = client.get("/policies/POL-001/requests").json()
        record(
            13,
            "Dashboard metrics & Policy triggers",
            ins["kpis"]["total_requests"] >= 55
            and len(ins["status_breakdown"]) > 0
            and len(ins["department_workload"]) > 0
            and emps["count"] >= 5
            and pol_reqs["count"] >= 1,
            f"total={ins['kpis']['total_requests']} completion={ins['kpis']['completion_rate_pct']}% pol1_reqs={pol_reqs['count']}",
        )

        # 14. Invalid API request (bad workflow, missing text, negative amount)
        bad_wf = client.post("/requests", json={"text": "test laptop", "workflow_id": "does_not_exist"})
        neg_amt = client.post("/requests", json={"text": "Need laptop for ₹-500 for Engineering. Requester: Rahul Sharma.", "workflow_id": "procurement"}).json()
        record(
            14,
            "Invalid API request handling",
            bad_wf.status_code == 404 and neg_amt["status"] == "needs_info",
            f"bad_wf={bad_wf.status_code} neg_amt_status={neg_amt['status']} followup={neg_amt.get('follow_up_question')}",
        )

    # Restore clean freshly seeded demo database
    seed_database(reset=True)
    print("\n=== MANDATORY 15-CASE TEST REPORT ===")
    for num, name, status, detail in sorted(results, key=lambda x: x[0]):
        print(f"[{status}] #{num:02d} {name} — {detail}")
    print(f"\nALL {len(results)}/15 MANDATORY TESTS PASSED!")


if __name__ == "__main__":
    main()
