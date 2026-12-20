"""End-to-end backend smoke test covering all FlowSense requirements."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app
from backend.seed import seed_database


def main() -> None:
    seed_database(reset=True)
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200, health.text
        h = health.json()
        print("HEALTH:", h)
        assert "procurement" in h["workflows_loaded"]
        assert "vendor_onboarding" in h["workflows_loaded"]
        assert h["policies_loaded"] == 8

        # Policies RAG search
        rag = client.get("/policies/search", params={"q": "finance approval threshold 3000"})
        assert rag.status_code == 200
        top = rag.json()["results"][0]
        print("RAG TOP:", top["clause_id"], top["score"])
        assert top["policy_id"] == "POL-001"

        # Incomplete request triggers follow-up question
        miss = client.post(
            "/requests",
            json={"text": "I need a new laptop for Marketing.", "workflow_id": "procurement"},
        ).json()
        print("MISSING:", miss["status"], miss["missing_fields"])
        assert miss["status"] == "needs_info"
        assert len(miss["missing_fields"]) > 0
        assert miss["follow_up_question"]

        # Reply completes missing fields and pauses at HITL Manager Approval
        rep = client.post(
            f"/requests/{miss['id']}/reply",
            json={
                "reply_text": "MacBook Air 15-inch M3 for $1,499, medium urgency. Requester: Sam Lee. Replacing aging laptop for campaign work."
            },
        ).json()
        print("REPLIED:", rep["status"], "steps:", len(rep["steps"]), "decisions:", len(rep["decisions"]))
        assert rep["status"] == "waiting_for_human"

        # Run second config-driven workflow (Vendor Onboarding)
        vo = client.post(
            "/requests",
            json={
                "workflow_id": "vendor_onboarding",
                "text": "Onboard CloudPulse Analytics as a new SaaS vendor with annual contract value $12,000, internal data access, urgent for Engineering Q4 telemetry. Requester: Priya Nair.",
            },
        ).json()
        print("VENDOR ONBOARDING:", vo["id"], vo["status"], [s["step_id"] for s in vo["steps"]])
        assert vo["status"] == "waiting_for_human"
        assert "security_review" in [s["step_id"] for s in vo["steps"]]
        assert "legal_review" in [s["step_id"] for s in vo["steps"]]

        # Run Demo -> stalls delayed at Finance approval
        demo = client.post("/requests/demo").json()
        print("DEMO:", demo["id"], demo["status"], [(s["step_id"], s["status"]) for s in demo["steps"]])
        assert demo["status"] == "delayed"
        fin = next(s for s in demo["steps"] if s["step_id"] == "finance_approval")
        assert fin["status"] == "delayed"
        assert fin["sla_breached"] is True

        # Approving delayed Finance step resumes engine & issues Purchase Order + sends email
        done = client.post(
            f"/requests/{demo['id']}/steps/finance_approval/approve",
            json={"approver": "David Morales", "comment": "Approved for hackathon launch"},
        ).json()
        print("DEMO COMPLETED:", done["status"], "POs:", [p["po_number"] for p in done["purchase_orders"]])
        assert done["status"] == "completed"
        assert len(done["purchase_orders"]) == 1
        tools_used = {t["tool_name"] for t in done["tool_logs"]}
        assert {"reserve_budget", "verify_vendor_registry", "create_purchase_order", "send_email", "send_notification"}.issubset(tools_used)

        # Reject flow test (empty reason MUST fail with 400)
        bad_rej = client.post(
            f"/requests/{miss['id']}/steps/manager_approval/reject",
            json={"approver": "Rachel Meyer", "comment": "   "},
        )
        assert bad_rej.status_code == 400, "Blank reject reason must return 400"
        rej = client.post(
            f"/requests/{miss['id']}/steps/manager_approval/reject",
            json={"approver": "Rachel Meyer", "comment": "Deferred to Q1"},
        ).json()
        assert rej["status"] == "rejected"

        # Risk score, Decision Trail, Similar Requests on demo/new request
        assert "risk_score" in done and done["risk_score"]["level"] in ("low", "medium", "high")
        assert len(done["decision_trail"]) == len(done["steps"])
        dup_check = client.get(f"/requests/{done['id']}").json()
        print("RISK:", dup_check["risk_score"]["level"], dup_check["risk_score"]["score"], "SIMILAR:", len(dup_check["similar_requests"]))

        # Role-scoped Inbox checks
        inbox_all = client.get("/inbox", params={"role": "Admin"}).json()
        inbox_mgr = client.get("/inbox", params={"role": "Manager"}).json()
        inbox_fin = client.get("/inbox", params={"role": "Finance"}).json()
        inbox_emp = client.get("/inbox", params={"role": "Employee"}).json()
        print("ROLE INBOXES:", {"Admin": inbox_all["count"], "Manager": inbox_mgr["count"], "Finance": inbox_fin["count"], "Employee": inbox_emp["count"]})
        assert inbox_all["count"] >= 3
        assert inbox_emp["count"] == 0
        assert inbox_fin["count"] >= 1

        # Admin Override with justification test on a live finance item
        fin_item = inbox_fin["items"][0]
        ovr = client.post(
            f"/requests/{fin_item['request_id']}/steps/{fin_item['step_id']}/override",
            json={"admin_name": "Alex Admin", "justification": "Executive launch exception approved", "action": "approve"},
        )
        assert ovr.status_code == 200, ovr.text
        assert any(e["event_type"] == "admin_override" for e in ovr.json()["events"])

        # Audit log filter & CSV export
        audit = client.get("/audit", params={"action": "admin_override"}).json()
        assert audit["count"] >= 1
        csv_resp = client.get("/audit/export")
        assert csv_resp.status_code == 200 and "Timestamp (UTC)" in csv_resp.text
        print("AUDIT + CSV OK:", audit["count"], "override events")

        # What-If Simulator
        wi = client.post(
            "/insights/what-if",
            json={"workflow_id": "procurement", "finance_threshold": 4500, "finance_sla_hours": 24, "auto_escalate_pct": 0.75},
        ).json()
        print("WHAT-IF:", wi["summary"])
        assert wi["sample_size"] > 0 and wi["bypassed_requests"] >= 0

        # Bottleneck insights & delay prediction
        ins = client.get("/insights", params={"workflow_id": "procurement"}).json()
        top_bn = ins["bottlenecks"][0]
        print("INSIGHTS:", ins["kpis"])
        print("TOP BOTTLENECK:", top_bn["step_id"], f"{top_bn['avg_hours']}h vs {top_bn['sla_hours']}h SLA ({top_bn['breach_rate']}% breach)")
        assert top_bn["step_id"] == "finance_approval"
        assert top_bn["breach_rate"] >= 40.0

        # Re-seed cleanly so demo starts fresh
        seed_database(reset=True)
        print("ALL BACKEND CHECKS PASSED!")


if __name__ == "__main__":
    main()
