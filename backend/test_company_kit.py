"""Mandatory end-to-end tests for Meridian Components Pvt Ltd (ps2_mock_company)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.kit_tools_adapter import mock_po
from backend.main import app


def main() -> None:
    results: list[tuple[str, str, str]] = []

    def check(label: str, ok: bool, detail: str) -> None:
        results.append((label, "PASS" if ok else "FAIL", detail))
        assert ok, f"{label} FAILED: {detail}"

    with TestClient(app) as client:
        # 1. Summary & Inbox import check (31 requests)
        s = client.get("/kit/summary").json()
        inbox = client.get("/kit/inbox").json()
        check(
            "Company Kit Loaded (31 requests, 10 policies, 18 employees, 10 vendors)",
            inbox["total_imported"] == 31 and s["counts"]["policies"] == 10 and s["counts"]["employees"] == 18 and s["counts"]["vendors"] == 10,
            f"requests={inbox['total_imported']} policies={s['counts']['policies']} past_cases={s['counts']['past_cases']}",
        )

        # 2. Batch analyze all 31 deterministically
        batch = client.post("/kit/inbox/analyze-all").json()
        check("Batch analyze all 31 requests", batch["analyzed_count"] == 31, f"count={batch['analyzed_count']}")
        by_id = {r["request_id"]: r for r in batch["results"]}

        def analyze(rid: str) -> dict:
            return client.post(f"/kit/inbox/{rid}/analyze?use_groq=false").json()["analysis"]

        # Mandatory scenario: R005 Blacklisted vendor
        r5 = analyze("R005")
        check("R005 Blacklisted vendor (Apex IT Traders)", r5["recommended_status"] == "reject_blacklisted" and "blacklisted_vendor" in r5["flags"], f"status={r5['recommended_status']} flags={r5['flags']}")

        # Mandatory scenario: R009 & R010 Purchase splitting (same dept + same vendor within 7d)
        r9 = analyze("R009")
        r10 = analyze("R010")
        check(
            "R009 & R010 Purchase splitting (₹22k + ₹22k = ₹44k)",
            "purchase_splitting" in r9["flags"] and "purchase_splitting" in r10["flags"] and r10["combined_amount_inr"] == 44000.0,
            f"R009 combined={r9['combined_amount_inr']} R010 combined={r10['combined_amount_inr']}",
        )

        # Mandatory scenario: R004 Incomplete/pending vendor onboarding
        r4 = analyze("R004")
        check("R004 Incomplete/pending vendor onboarding", r4["recommended_status"] == "on_hold_missing_docs" and "pending_onboarding_incomplete" in r4["flags"], f"status={r4['recommended_status']} flags={r4['flags']}")

        # Mandatory scenario: R011 Software purchase requiring IT security review
        r11 = analyze("R011")
        check("R011 Software purchase requires IT security review", "security_review_required" in r11["flags"] and any(a.get("gate") == "IT Security Review" for a in r11["approval_chain"]), f"gates={[a.get('gate') for a in r11['approval_chain']]}")

        # Mandatory scenario: R017 High-value purchase (₹5,50,000, multi-level + budget overrun + Director on leave no delegate!)
        r17 = analyze("R017")
        check(
            "R017 High-value (₹5.5L) multi-approval + budget + leave alert",
            len(r17["approval_chain"]) >= 3 and "budget_exceeded" in r17["flags"] and "leave_delegation" in r17["flags"],
            f"amt={r17['parsed']['amount_inr']} flags={r17['flags']} chain_len={len(r17['approval_chain'])}",
        )

        # Mandatory scenario: R001 & R007 related procurement (R007 also tests SoD + leave!)
        r1 = analyze("R001")
        r7 = analyze("R007")
        check(
            "R001 & R007 Related laptop procurement (R007 SoD + leave)",
            r1["parsed"]["amount_inr"] == 70000.0 and r7["parsed"]["amount_inr"] == 210000.0 and "segregation_of_duties" in r7["flags"],
            f"R001={r1['parsed']['amount_inr']} R007={r7['parsed']['amount_inr']} R007_flags={r7['flags']}",
        )

        # Mandatory scenario: R014 Policy question (not purchase request!)
        r14 = analyze("R014")
        check("R014 Policy question (no PO workflow)", r14["parsed"]["intent"] == "policy_question" and r14["recommended_status"] == "answered", f"intent={r14['parsed']['intent']}")

        # Mandatory scenario: R028 Vendor ownership change on blacklisted vendor
        r28 = analyze("R028")
        check("R028 Vendor ownership change remains blacklisted", r28["recommended_status"] == "blocked_blacklisted" and "blacklisted_vendor" in r28["flags"], f"status={r28['recommended_status']} flags={r28['flags']}")

        # Mandatory scenario: R031 Follow-up to existing request R001
        r31 = analyze("R031")
        check("R031 Follow-up linked to R001", r31["parsed"]["intent"] == "follow_up" and r31["parsed"]["related_request_id"] == "R001", f"linked={r31['parsed']['related_request_id']}")

        # Edge cases: R008 unit price (4 × 28k = 1,12,000 + delegate cannot self-approve!)
        r8 = analyze("R008")
        check("Edge R008 Unit price math (4×28k=₹1,12,000) & delegate SoD", r8["parsed"]["amount_inr"] == 112000.0 and "leave_delegation" in r8["flags"], f"amt={r8['parsed']['amount_inr']} flags={r8['flags']}")

        # Edge case: R006 Operations budget exceeded (₹90k vs ₹60k remaining)
        r6 = analyze("R006")
        check("Edge R006 Budget overrun (₹90k vs ₹60k remaining)", "budget_exceeded" in r6["flags"], f"flags={r6['flags']}")

        # Edge case: R015 missing amount
        r15 = analyze("R015")
        check("Edge R015 Missing amount detected", "missing_amount" in r15["flags"], f"flags={r15['flags']}")

        # Edge case: P-09 & mock_tools.py PO guardrail refuses missing approver
        guard_ok = False
        try:
            mock_po("TechNova Systems", 70000, None, "R001")
        except ValueError:
            guard_ok = True
        check("mock_tools.py PO guardrail rejects missing approver", guard_ok, "ValueError raised")

        # Edge case: P-08 blocks self-approval on R001 (E01 Rohan Desai)
        self_blk = client.post("/kit/inbox/R001/decision", json={"action": "approve", "approver_id": "E01", "approver_name": "Rohan Desai", "reason": "Self"})
        check("P-08 blocks requester self-approval (HTTP 403)", self_blk.status_code == 403, f"status={self_blk.status_code}")

        # Edge case: P-03 blocks PO on blacklisted vendor R005
        blk_po = client.post("/kit/inbox/R005/decision", json={"action": "issue_po", "approver_id": "E14", "approver_name": "Manjunath Gowda", "reason": "Try"})
        check("P-03 blocks PO on blacklisted vendor (HTTP 400)", blk_po.status_code == 400, f"status={blk_po.status_code}")

        # Human approval + mock PO on R001 writes tools_log.jsonl + audit record
        ok_appr = client.post("/kit/inbox/R001/decision", json={"action": "approve", "approver_id": "E05", "approver_name": "Ms Fernandes", "reason": "Crash verified"})
        ok_po = client.post("/kit/inbox/R001/decision", json={"action": "issue_po", "approver_id": "E13", "approver_name": "Divya Bhat", "reason": "PO authorised"})
        tlog = client.get("/kit/tools/log").json()
        kaud = client.get("/kit/audit?request_id=R001").json()
        check(
            "Human approve + mock PO logs to tools_log.jsonl & kit_audit",
            ok_appr.status_code == 200 and ok_po.status_code == 200 and tlog["count"] > 0 and kaud["count"] >= 2,
            f"tools_log={tlog['count']} audit={kaud['count']}",
        )

        # Real historical analytics from past_cases.csv (300 cases / 2,475 rows)
        ana = client.get("/kit/analytics").json()
        check(
            "Real past_cases.csv analytics (300 cases, internal vs vendor split)",
            ana["total_cases"] == 300 and ana["total_rows"] >= 2400 and ana["summary"]["top_internal_bottleneck"] is not None and ana["summary"]["vendor_delivery"] is not None,
            f"cases={ana['total_cases']} rows={ana['total_rows']} top_internal={ana['summary']['top_internal_bottleneck']['step']} ({ana['summary']['top_internal_bottleneck']['median_wait_hours']}h median wait) vendor_delivery={ana['summary']['vendor_delivery']['median_wait_hours']}h",
        )

    print("\n=== COMPANY KIT (MERIDIAN COMPONENTS) TEST REPORT ===")
    for label, st, detail in results:
        print(f"[{st}] {label} — {detail}")
    print(f"\nALL {len(results)}/{len(results)} COMPANY KIT TESTS PASSED!")


if __name__ == "__main__":
    main()
