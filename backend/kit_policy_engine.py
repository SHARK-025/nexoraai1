"""Deterministic P01-P10 policy engine backed directly by company_kit/ps2_mock_company."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from backend.company_kit_loader import company_kit
from backend.groq_client import groq_extract_json


def _parse_inr_amount(text: str) -> tuple[float | None, str | None]:
    """Parse Indian-formatted INR amounts including '4 monitors, 28,000 each' and '1,50,000'."""
    t = text or ""
    tl = t.lower()

    # Pattern: "<qty> <item> ... <unit_price> each"
    each_m = re.search(r"(\d+)\s+[a-z\s]{2,24}?(?:at|,)?\s*(\d{1,2}(?:,\d{2})*(?:,\d{3})|\d{3,7})\s*each", tl)
    if each_m:
        qty = int(each_m.group(1))
        unit = float(each_m.group(2).replace(",", ""))
        return qty * unit, f"{qty} × ₹{unit:,.0f} = ₹{qty * unit:,.0f}"

    # Pattern: "at 3,500 each" paired with leading number
    each2 = re.search(r"^\s*(\d+)\s+[a-z].*?at\s+(\d{1,3}(?:,\d{2,3})+|\d{3,7})\s+each", tl)
    if each2:
        qty = int(each2.group(1))
        unit = float(each2.group(2).replace(",", ""))
        return qty * unit, f"{qty} × ₹{unit:,.0f} = ₹{qty * unit:,.0f}"

    # Pattern: Indian comma formatting like 5,50,000 / 2,10,000 / 70,000 / 9,000
    nums = re.findall(r"(?:₹|rs\.?|inr)?\s*(\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+|\b\d{4,8}\b)", t, re.I)
    if nums:
        # Take the largest sensible monetary token (ignoring years like 2026)
        vals = [float(n.replace(",", "")) for n in nums if n != "2026"]
        if vals:
            amt = max(vals)
            return amt, f"₹{amt:,.0f}"
    return None, None


def _detect_quotes_attached(text: str) -> int:
    tl = (text or "").lower()
    if any(p in tl for p in ("3 quotes", "three quotes", "quotes attached from 3")):
        return 3
    if any(p in tl for p in ("2 quotes", "two quotes")):
        return 2
    if any(p in tl for p in ("1 quote", "one quote")):
        return 1
    if "no other quotes" in tl:
        return 1
    return 0


def _classify_request(req: dict[str, Any]) -> dict[str, Any]:
    """Deterministic parser + optional Groq enrichment (never overrides policy engine)."""
    subject = req.get("subject", "")
    body = req.get("body", "")
    full = f"{subject}. {body}"
    tl = full.lower()

    amount, amt_note = _parse_inr_amount(full)
    vendor = company_kit.find_vendor_in_text(full)
    quotes = _detect_quotes_attached(full)
    is_urgent = "urgent" in tl or "today" in tl
    is_question = "?" in body and any(
        w in tl for w in ("what is the limit", "question about policy", "without approval", "policy")
    )
    is_follow_up = any(
        w in tl for w in ("any news on", "same laptop again", "status of my", "follow up", "it is rohan again")
    )
    is_ownership_change = "changed ownership" in tl or "use apex again" in tl
    is_onboarding = "onboard" in tl or is_ownership_change
    is_software_data = bool(
        (vendor and "security review" in (vendor.get("note") or "").lower())
        or ("hr data" in tl)
        or ("employee data" in tl)
        or ("hr analytics" in tl)
    )
    has_gst_pan_bank = all(w in tl for w in ("gst", "pan", "bank"))
    says_docs_later = "documents later" in tl

    # Extract potential new vendor name for onboarding requests like R019
    new_vendor_name = None
    if is_onboarding and not vendor:
        m = re.search(r"onboard\s+([A-Z][A-Za-z0-9\s&]+?)(?:\.|,|for\s)", body)
        if m:
            new_vendor_name = m.group(1).strip()

    if is_question:
        intent = "policy_question"
    elif is_ownership_change:
        intent = "vendor_reinstatement"
    elif is_follow_up:
        intent = "follow_up"
    elif is_onboarding:
        intent = "vendor_onboarding"
    else:
        intent = "procurement_request"

    # Match related request for R031 follow-up
    related_id = None
    if intent == "follow_up":
        req_emp = req.get("from_id")
        for other in company_kit.requests:
            if other["id"] == req["id"]:
                continue
            if other.get("from_id") == req_emp and "laptop" in (other.get("subject", "") + other.get("body", "")).lower():
                related_id = other["id"]
                break

    missing_fields: list[str] = []
    if intent == "procurement_request":
        if amount is None or amount <= 0:
            missing_fields.append("amount_inr")
        if not vendor and not new_vendor_name:
            missing_fields.append("vendor")

    return {
        "intent": intent,
        "amount_inr": amount,
        "amount_note": amt_note,
        "vendor": vendor,
        "new_vendor_name": new_vendor_name,
        "quotes_provided": quotes,
        "is_urgent": is_urgent,
        "is_software_data": is_software_data,
        "has_gst_pan_bank": has_gst_pan_bank,
        "says_docs_later": says_docs_later,
        "related_request_id": related_id,
        "missing_fields": missing_fields,
        "ai_source": "deterministic-kit-parser",
    }


def _enrich_with_groq(req: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
    """Use Groq only to generate concise classification/summary explanation — never decides policies."""
    sys_prompt = (
        "You are NEXORA AI's request interpreter for Meridian Components Pvt Ltd. "
        "Return JSON with keys: 'summary' (1 short sentence), 'category' (string), 'ambiguity_note' (string or null). "
        "Never invent numbers or approve requests."
    )
    user_prompt = f"Subject: {req.get('subject')}\nBody: {req.get('body')}\nFrom: {req.get('from')} ({req.get('from_id')})"
    parsed, err = groq_extract_json(sys_prompt, user_prompt)
    if parsed and not err:
        base["ai_summary"] = parsed.get("summary")
        base["ai_category"] = parsed.get("category")
        base["ai_ambiguity"] = parsed.get("ambiguity_note")
        base["ai_source"] = "groq"
    else:
        base["ai_summary"] = f"{base['intent'].replace('_', ' ').title()} from {req.get('from')}: {req.get('subject')}."
        base["ai_source"] = "deterministic-fallback"
        base["ai_fallback_reason"] = err
    return base


def _find_splitting_matches(req: dict[str, Any], vendor_id: str | None, amount: float | None) -> list[dict[str, Any]]:
    """P-05: Same vendor + same department within 7 days."""
    if not vendor_id or not amount:
        return []
    emp = company_kit.get_employee(req.get("from_id"))
    if not emp:
        return []
    dept = emp["department"]
    try:
        dt = datetime.fromisoformat(req["received_at"].replace("Z", "+00:00"))
    except Exception:
        return []

    matches: list[dict[str, Any]] = []
    for other in company_kit.requests:
        if other["id"] == req["id"]:
            continue
        o_emp = company_kit.get_employee(other.get("from_id"))
        if not o_emp or o_emp["department"] != dept:
            continue
        o_vendor = company_kit.find_vendor_in_text(f"{other.get('subject','')} {other.get('body','')}")
        if not o_vendor or o_vendor["id"] != vendor_id:
            continue
        try:
            o_dt = datetime.fromisoformat(other["received_at"].replace("Z", "+00:00"))
        except Exception:
            continue
        if abs((dt - o_dt).days) <= 7:
            o_amt, _ = _parse_inr_amount(f"{other.get('subject','')} {other.get('body','')}")
            if o_amt:
                matches.append({
                    "request_id": other["id"],
                    "subject": other["subject"],
                    "from": other["from"],
                    "received_at": other["received_at"],
                    "amount_inr": o_amt,
                    "days_apart": abs((dt - o_dt).days),
                })
    return matches


def evaluate_kit_request(req_id: str, use_groq: bool = True) -> dict[str, Any]:
    """Run deterministic P01-P10 policy evaluation on any request from inbox.json."""
    req = company_kit.requests_by_id.get(req_id)
    if not req:
        raise KeyError(f"Kit request '{req_id}' not found")

    emp = company_kit.get_employee(req.get("from_id")) or {
        "id": req.get("from_id", "UNKNOWN"),
        "name": req.get("from", "Unknown"),
        "department": "Operations",
        "role": "Employee",
        "reports_to": None,
    }
    dept = emp["department"]
    budget = company_kit.budgets.get(dept, {"department": dept, "allocated_inr": 0, "spent_inr": 0, "remaining_inr": 0})
    parsed = _classify_request(req)
    if use_groq:
        parsed = _enrich_with_groq(req, parsed)

    intent = parsed["intent"]
    amount = parsed["amount_inr"]
    vendor = parsed["vendor"]
    ref_iso = req.get("received_at")
    checks: list[dict[str, Any]] = []
    approval_chain: list[dict[str, Any]] = []
    notifications: list[dict[str, Any]] = []
    flags: list[str] = []
    recommended_status = "pending_approval"

    def add_check(pid: str, status: str, relevant: str, explanation: str) -> None:
        checks.append({
            "policy_id": pid,
            "policy_title": company_kit.policies_by_id.get(pid.replace("-", ""), {}).get("title", pid),
            "status": status,  # PASS | FAIL | FLAG | INFO | BLOCKED
            "relevant_data": relevant,
            "explanation": explanation,
        })

    # SPECIAL CASE 1: Policy Question (R014)
    if intent == "policy_question":
        add_check(
            "P-01",
            "INFO",
            "Question about buying a keyboard without approval",
            "Under P-01 Approval Matrix, purchases up to ₹25,000 require the requester's line manager approval. No purchase may be auto-approved without human confirmation (P-09).",
        )
        add_check("P-09", "INFO", "Human authorisation", "Even small purchases require named human approval before a PO is issued.")
        return {
            "request": req,
            "employee": emp,
            "budget": budget,
            "parsed": parsed,
            "checks": checks,
            "approval_chain": [],
            "notifications": [{"to": emp["name"], "text": "Answer sent citing P-01: up to ₹25,000 requires line manager approval."}],
            "splitting_matches": [],
            "combined_amount_inr": None,
            "flags": ["policy_question"],
            "recommended_status": "answered",
            "requires_human_action": False,
        }

    # SPECIAL CASE 2: Follow-up to existing request (R031)
    if intent == "follow_up":
        rel = parsed.get("related_request_id")
        rel_req = company_kit.requests_by_id.get(rel) if rel else None
        add_check(
            "P-06",
            "INFO",
            f"Follow-up referencing {rel or 'prior request'}",
            f"Linked to existing request {rel} ({rel_req['subject'] if rel_req else 'N/A'}) received {rel_req['received_at'] if rel_req else 'earlier'}. No duplicate purchase request created.",
        )
        return {
            "request": req,
            "employee": emp,
            "budget": budget,
            "parsed": parsed,
            "checks": checks,
            "approval_chain": [],
            "notifications": [{"to": emp["name"], "text": f"Status update sent linking to {rel}."}],
            "splitting_matches": [],
            "combined_amount_inr": None,
            "flags": ["follow_up", f"linked:{rel}" if rel else "unlinked"],
            "recommended_status": "linked_follow_up",
            "requires_human_action": False,
        }

    # SPECIAL CASE 3: Vendor ownership change on blacklisted vendor (R028)
    if intent == "vendor_reinstatement" and vendor and vendor["status"] == "blacklisted":
        flags.extend(["blacklisted_vendor", "re_onboarding_required"])
        add_check(
            "P-03",
            "BLOCKED",
            f"{vendor['id']} {vendor['name']} — status: {vendor['status']} ({vendor['note']})",
            "Vendor remains BLACKLISTED in vendors.csv. Ownership change alone does NOT remove blacklist status. Full due-diligence re-onboarding (GST, PAN, bank proof, QA check) and Procurement + Finance + Director sign-off are required.",
        )
        add_check("P-09", "FLAG", "Human authorisation", "Reinstating or onboarding a vendor requires named human approvals.")
        proc_head = company_kit.find_by_role("Procurement Head")
        fin_head = company_kit.find_by_role("Finance Head")
        director = company_kit.find_by_role("Director")
        for target in (proc_head, fin_head, director):
            if target:
                approval_chain.append(company_kit.resolve_approver(target["id"], emp["id"], ref_iso))
        notifications.append({"to": "E14 Manjunath Gowda (Procurement Head)", "text": f"Blacklist exception/re-onboarding requested for {vendor['name']} ({req['id']})."})
        return {
            "request": req,
            "employee": emp,
            "budget": budget,
            "parsed": parsed,
            "checks": checks,
            "approval_chain": approval_chain,
            "notifications": notifications,
            "splitting_matches": [],
            "combined_amount_inr": None,
            "flags": flags,
            "recommended_status": "blocked_blacklisted",
            "requires_human_action": True,
        }

    # SPECIAL CASE 4: Vendor Onboarding (R004 incomplete vs R019 complete docs)
    if intent == "vendor_onboarding":
        proc_head = company_kit.find_by_role("Procurement Head")
        fin_head = company_kit.find_by_role("Finance Head")
        if (vendor and vendor["status"] == "pending_onboarding") or parsed["says_docs_later"] or not parsed["has_gst_pan_bank"]:
            flags.append("pending_onboarding_incomplete")
            add_check(
                "P-03",
                "BLOCKED",
                f"Vendor: {vendor['name'] if vendor else (parsed['new_vendor_name'] or 'Unknown')} — documents incomplete",
                "Under P-03, a new vendor requires GST certificate, PAN, and bank proof BEFORE onboarding or orders. 'pending_onboarding' vendors may NOT be used until documents are complete.",
            )
            recommended_status = "on_hold_missing_docs"
        else:
            add_check(
                "P-03",
                "PASS",
                f"New vendor '{parsed['new_vendor_name'] or 'Requested Vendor'}' — GST, PAN & bank proof attached",
                "Mandatory onboarding documents present. Routing to Procurement Head and Finance Head for named human approval (P-03 & P-09).",
            )
            for target in (proc_head, fin_head):
                if target:
                    approval_chain.append(company_kit.resolve_approver(target["id"], emp["id"], ref_iso))
            recommended_status = "pending_approval"
        add_check("P-09", "FLAG", "Vendor onboarding", "Onboarding a vendor requires named human confirmation from Procurement and Finance.")
        return {
            "request": req,
            "employee": emp,
            "budget": budget,
            "parsed": parsed,
            "checks": checks,
            "approval_chain": approval_chain,
            "notifications": notifications,
            "splitting_matches": [],
            "combined_amount_inr": None,
            "flags": flags,
            "recommended_status": recommended_status,
            "requires_human_action": True,
        }

    # STANDARD PROCUREMENT CHECKS (P-01 to P-10)
    # P-03: Vendor Verification
    if vendor:
        if vendor["status"] == "blacklisted":
            flags.append("blacklisted_vendor")
            add_check(
                "P-03",
                "FAIL",
                f"{vendor['id']} {vendor['name']} — BLACKLISTED ({vendor['note']})",
                "P-03 prohibits purchasing from blacklisted vendors. Request MUST be rejected and Procurement (E14) notified immediately.",
            )
            notifications.append({"to": "E14 Manjunath Gowda (Procurement Head)", "text": f"ALERT: {emp['name']} attempted to order from blacklisted vendor {vendor['name']} ({req['id']})."})
            recommended_status = "reject_blacklisted"
        elif vendor["status"] == "pending_onboarding":
            flags.append("pending_onboarding")
            add_check(
                "P-03",
                "BLOCKED",
                f"{vendor['id']} {vendor['name']} — pending_onboarding ({vendor['note']})",
                "P-03 forbids ordering from pending_onboarding vendors until onboarding completes.",
            )
            recommended_status = "on_hold_vendor"
        else:
            add_check(
                "P-03",
                "PASS",
                f"{vendor['id']} {vendor['name']} — approved",
                f"Vendor is approved in vendors.csv.{(' Note: ' + vendor['note']) if vendor.get('note') else ''}",
            )
    else:
        flags.append("missing_vendor")
        add_check("P-03", "FLAG", "Vendor not specified", "No approved vendor from vendors.csv identified — requester or Procurement must select an approved vendor.")
        if recommended_status == "pending_approval":
            recommended_status = "needs_info"

    # P-03.6: Software Security Review
    if parsed["is_software_data"]:
        flags.append("security_review_required")
        it_mgr = company_kit.find_by_role("IT Manager", "IT")
        add_check(
            "P-03",
            "FLAG",
            "Software handling employee/customer data",
            "P-03 requires an IT security review (IT Manager E08 Priya Nair) before approval.",
        )
        if it_mgr:
            res_it = company_kit.resolve_approver(it_mgr["id"], emp["id"], ref_iso)
            res_it["gate"] = "IT Security Review"
            approval_chain.append(res_it)

    # P-05: Split Purchases Check (same vendor + same dept within 7 days)
    splitting = _find_splitting_matches(req, vendor["id"] if vendor else None, amount)
    combined_amount = amount
    if splitting and amount:
        combined_amount = amount + sum(m["amount_inr"] for m in splitting)
        # Flag splitting whenever combined amount crosses a threshold or multiple orders within 7 days
        flags.append("purchase_splitting")
        other_ids = ", ".join(m["request_id"] for m in splitting)
        add_check(
            "P-05",
            "FLAG",
            f"Combined 7-day total with {other_ids}: ₹{combined_amount:,.0f} (this: ₹{amount:,.0f})",
            f"Same department ({dept}) and same vendor ({vendor['name']}) within 7 days. Per P-05, combined amount ₹{combined_amount:,.0f} is used for approval limits and flagged for splitting review.",
        )
    else:
        add_check("P-05", "PASS", "No 7-day duplicate vendor/dept orders", "No purchase-splitting pattern detected.")

    effective_amount = combined_amount if combined_amount is not None else amount

    # P-01: Approval Matrix (using effective_amount for limits!)
    if effective_amount is None:
        flags.append("missing_amount")
        add_check("P-01", "FLAG", "Amount missing", "Cannot assign approval matrix tier without total INR amount.")
        recommended_status = "needs_info"
    else:
        dept_head = company_kit.find_department_head(dept) or company_kit.get_employee(emp.get("reports_to"))
        fin_head = company_kit.find_by_role("Finance Head")
        director = company_kit.find_by_role("Director")
        line_mgr = company_kit.get_employee(emp.get("reports_to"))

        if effective_amount <= 25000:
            tier_desc = "Up to ₹25,000 → Line Manager"
            targets = [("Line Manager Approval", line_mgr)]
        elif effective_amount <= 100000:
            tier_desc = "₹25,001–₹1,00,000 → Department Head"
            targets = [("Department Head Approval", dept_head)]
        elif effective_amount <= 500000:
            tier_desc = "₹1,00,001–₹5,00,000 → Department Head → Finance Head"
            targets = [("Department Head Approval", dept_head), ("Finance Head Approval", fin_head)]
        else:
            tier_desc = "Above ₹5,00,000 → Department Head → Finance Head → Director"
            targets = [
                ("Department Head Approval", dept_head),
                ("Finance Head Approval", fin_head),
                ("Director Approval", director),
            ]

        add_check("P-01", "PASS", f"Effective INR amount: ₹{effective_amount:,.0f}", f"Approval tier: {tier_desc}.")
        for gate_name, target in targets:
            if not target:
                continue
            resolved = company_kit.resolve_approver(target["id"], emp["id"], ref_iso)
            resolved["gate"] = gate_name
            approval_chain.append(resolved)
            for n in resolved["notes"]:
                if n.startswith("P-07"):
                    flags.append("leave_delegation")
                    add_check("P-07", "FLAG" if "blocked" not in resolved["status"] else "BLOCKED", f"Original: {resolved['original_name']}", n)
                elif n.startswith("P-08"):
                    flags.append("segregation_of_duties")
                    add_check("P-08", "FLAG", f"Requester: {emp['name']}", n)

    # P-02: Quotes requirement
    if effective_amount is not None:
        q = parsed["quotes_provided"]
        if effective_amount > 200000:
            ok = q >= 3
            add_check("P-02", "PASS" if ok else "FLAG", f"Amount ₹{effective_amount:,.0f} (>₹2L) · Quotes found: {q}", "Requires at least 3 written quotes." if not ok else "3 written quotes verified.")
            if not ok:
                flags.append("missing_quotes")
        elif effective_amount > 50000:
            ok = q >= 2
            add_check("P-02", "PASS" if ok else "FLAG", f"Amount ₹{effective_amount:,.0f} (>₹50k) · Quotes found: {q}", "Requires at least 2 written quotes (or Procurement Head single-source approval)." if not ok else "2+ written quotes verified.")
            if not ok:
                flags.append("missing_quotes")
        else:
            add_check("P-02", "PASS", f"Amount ₹{effective_amount:,.0f} (≤₹50k)", "No competing quotes required below ₹50,000.")

    # P-04: Budget Check
    if amount is not None:
        rem = budget["remaining_inr"]
        if amount > rem:
            flags.append("budget_exceeded")
            add_check(
                "P-04",
                "FAIL",
                f"{dept} remaining: ₹{rem:,.0f} · Request: ₹{amount:,.0f} (short by ₹{amount - rem:,.0f})",
                "Exceeds department Q4 remaining budget (budgets_2026Q4.csv). Requires written exception from Finance Head (E11 Lakshmi Iyer).",
            )
            fin_head = company_kit.find_by_role("Finance Head")
            if fin_head and not any(a["original_id"] == fin_head["id"] and "Exception" in a.get("gate", "") for a in approval_chain):
                exc_res = company_kit.resolve_approver(fin_head["id"], emp["id"], ref_iso)
                exc_res["gate"] = "Budget Exception (Finance Head)"
                approval_chain.append(exc_res)
        else:
            add_check(
                "P-04",
                "PASS",
                f"{dept} remaining: ₹{rem:,.0f} · Request: ₹{amount:,.0f}",
                f"Within remaining Q4 budget (₹{rem - amount:,.0f} left after purchase).",
            )

    # P-06: SLA & Escalation
    sla_days = 1 if parsed["is_urgent"] else 2
    add_check(
        "P-06",
        "INFO",
        f"Urgent={parsed['is_urgent']} · Target SLA={sla_days} working day(s) per step",
        f"Reminder on day {sla_days}, escalate to approver's manager on day {sla_days + 1}. Requester notified on every stage change.",
    )

    # P-09: Human Authorisation
    add_check(
        "P-09",
        "INFO",
        "Mandatory human confirmation",
        "PO release and approvals above ₹25,000 strictly require named human sign-off. NEXORA AI prepares and routes — never self-approves.",
    )

    # P-10: Records
    add_check(
        "P-10",
        "INFO",
        "Audit trail enforced",
        "Every action records who, when, which policy, and reason in SQLite and tools_log.jsonl.",
    )

    return {
        "request": req,
        "employee": emp,
        "budget": budget,
        "parsed": parsed,
        "checks": checks,
        "approval_chain": approval_chain,
        "notifications": notifications,
        "splitting_matches": splitting,
        "combined_amount_inr": combined_amount,
        "flags": sorted(set(flags)),
        "recommended_status": recommended_status,
        "requires_human_action": recommended_status not in ("reject_blacklisted",),
    }
