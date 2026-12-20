"""Source-of-truth loader for company_kit/ps2_mock_company (Meridian Components Pvt Ltd)."""
from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from backend.config import BASE_DIR

KIT_DIR = BASE_DIR / "company_kit" / "ps2_mock_company"


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


class CompanyKit:
    def __init__(self, kit_dir: Path | None = None):
        self.kit_dir = kit_dir or KIT_DIR
        self.company: dict[str, Any] = {}
        self.employees: list[dict[str, Any]] = []
        self.employees_by_id: dict[str, dict[str, Any]] = {}
        self.budgets: dict[str, dict[str, Any]] = {}
        self.vendors: list[dict[str, Any]] = []
        self.vendors_by_id: dict[str, dict[str, Any]] = {}
        self.policies: list[dict[str, Any]] = []
        self.policies_by_id: dict[str, dict[str, Any]] = {}
        self.requests: list[dict[str, Any]] = []
        self.requests_by_id: dict[str, dict[str, Any]] = {}
        self.reload()

    def reload(self) -> None:
        comp_path = self.kit_dir / "org" / "company.json"
        self.company = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.exists() else {}

        self.employees = []
        self.employees_by_id = {}
        for row in _read_csv(self.kit_dir / "org" / "employees.csv"):
            emp = {
                "id": row["id"].strip(),
                "name": row["name"].strip(),
                "department": row["department"].strip(),
                "role": row["role"].strip(),
                "reports_to": row.get("reports_to", "").strip() or None,
                "on_leave_from": row.get("on_leave_from", "").strip() or None,
                "on_leave_to": row.get("on_leave_to", "").strip() or None,
                "delegate": row.get("delegate", "").strip() or None,
            }
            self.employees.append(emp)
            self.employees_by_id[emp["id"]] = emp

        self.budgets = {}
        for row in _read_csv(self.kit_dir / "org" / "budgets_2026Q4.csv"):
            dept = row["department"].strip()
            self.budgets[dept] = {
                "department": dept,
                "allocated_inr": int(float(row["allocated_inr"])),
                "spent_inr": int(float(row["spent_inr"])),
                "remaining_inr": int(float(row["remaining_inr"])),
            }

        self.vendors = []
        self.vendors_by_id = {}
        for row in _read_csv(self.kit_dir / "org" / "vendors.csv"):
            v = {
                "id": row["id"].strip(),
                "name": row["name"].strip(),
                "category": row["category"].strip(),
                "status": row["status"].strip(),
                "note": row.get("note", "").strip(),
            }
            self.vendors.append(v)
            self.vendors_by_id[v["id"]] = v

        self.policies = []
        self.policies_by_id = {}
        pol_dir = self.kit_dir / "policies"
        if pol_dir.exists():
            for path in sorted(pol_dir.glob("*.md")):
                text = path.read_text(encoding="utf-8").strip()
                lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                title = lines[0].lstrip("#").strip() if lines else path.stem
                pid = path.stem.split("_")[0].upper()  # P01 .. P10
                rules = [ln.lstrip("- ").strip() for ln in lines[1:] if ln.startswith("-")]
                pol = {
                    "id": pid,
                    "display_id": f"P-{pid[1:]}" if len(pid) == 3 and pid[0] == "P" else pid,
                    "title": title,
                    "filename": path.name,
                    "content": text,
                    "rules": rules,
                }
                self.policies.append(pol)
                self.policies_by_id[pid] = pol

        req_path = self.kit_dir / "requests" / "inbox.json"
        self.requests = json.loads(req_path.read_text(encoding="utf-8")) if req_path.exists() else []
        self.requests_by_id = {r["id"]: r for r in self.requests}

    def get_employee(self, emp_id: str | None) -> dict[str, Any] | None:
        if not emp_id:
            return None
        return self.employees_by_id.get(emp_id.strip().upper())

    def find_by_role(self, role_keyword: str, department: str | None = None) -> dict[str, Any] | None:
        rk = role_keyword.lower()
        for emp in self.employees:
            if rk in emp["role"].lower() and (not department or emp["department"].lower() == department.lower()):
                return emp
        for emp in self.employees:
            if rk in emp["role"].lower():
                return emp
        return None

    def find_department_head(self, department: str) -> dict[str, Any] | None:
        return self.find_by_role("Department Head", department=department)

    def find_vendor_in_text(self, text: str) -> dict[str, Any] | None:
        tl = (text or "").lower()
        # Exact/substring matches against vendors.csv first
        for v in self.vendors:
            name_l = v["name"].lower()
            if name_l in tl:
                return v
            # Short distinct prefix (e.g., "TechNova" -> TechNova Systems, "Apex IT" -> Apex IT Traders, "CloudDesk")
            first_word = name_l.split()[0]
            if len(first_word) >= 6 and first_word in tl:
                return v
            two_words = " ".join(name_l.split()[:2])
            if len(two_words) >= 6 and two_words in tl:
                return v
        return None

    def is_on_leave(self, emp_id: str, ref_iso: str | None) -> bool:
        emp = self.get_employee(emp_id)
        if not emp or not emp.get("on_leave_from") or not emp.get("on_leave_to"):
            return False
        if not ref_iso:
            return False
        try:
            ref_d = datetime.fromisoformat(ref_iso.replace("Z", "+00:00")).date()
            lf = date.fromisoformat(emp["on_leave_from"])
            lt = date.fromisoformat(emp["on_leave_to"])
            return lf <= ref_d <= lt
        except Exception:
            return False

    def resolve_approver(
        self,
        target_emp_id: str,
        requester_id: str,
        ref_iso: str | None,
    ) -> dict[str, Any]:
        """Resolve actual approver applying P-07 (leave/delegation) and P-08 (segregation of duties)."""
        target = self.get_employee(target_emp_id)
        if not target:
            return {
                "approver_id": target_emp_id,
                "approver_name": target_emp_id,
                "approver_role": "Approver",
                "original_id": target_emp_id,
                "notes": [],
                "status": "assigned",
            }

        notes: list[str] = []
        current = target
        status = "assigned"
        visited = {current["id"]}

        # P-08: Nobody approves their own request
        if current["id"] == requester_id:
            mgr_id = current.get("reports_to")
            if mgr_id and self.get_employee(mgr_id):
                mgr = self.get_employee(mgr_id)
                notes.append(
                    f"P-08 Segregation of Duties: {current['name']} ({current['id']}) cannot approve their own request; routed up to {mgr['name']} ({mgr['id']})."
                )
                current = mgr
                visited.add(current["id"])
                status = "escalated_sod"
            else:
                notes.append(
                    f"P-08 Segregation of Duties: {current['name']} ({current['id']}) cannot self-approve; no higher manager configured."
                )
                status = "blocked_no_approver"

        # P-07: Check if resolved approver is on leave on request date
        if status != "blocked_no_approver" and self.is_on_leave(current["id"], ref_iso):
            del_id = current.get("delegate")
            del_emp = self.get_employee(del_id) if del_id else None
            if del_emp and del_emp["id"] != requester_id and del_emp["id"] not in visited:
                notes.append(
                    f"P-07 Leave & Delegation: {current['name']} ({current['id']}) is on leave ({current['on_leave_from']} to {current['on_leave_to']}); routed to delegate {del_emp['name']} ({del_emp['id']})."
                )
                current = del_emp
                status = "delegated"
            elif del_emp and del_emp["id"] == requester_id:
                mgr = self.get_employee(current.get("reports_to"))
                if mgr:
                    notes.append(
                        f"P-07 & P-08: {current['name']} is on leave, and delegate {del_emp['name']} is the requester (cannot approve own request); escalated to {mgr['name']} ({mgr['id']})."
                    )
                    current = mgr
                    status = "escalated_leave"
                else:
                    notes.append(
                        f"P-07: {current['name']} is on leave and delegate cannot self-approve; requires Board/manual escalation."
                    )
                    status = "blocked_leave_no_delegate"
            else:
                mgr = self.get_employee(current.get("reports_to"))
                if mgr and mgr["id"] != requester_id:
                    notes.append(
                        f"P-07 Leave & Delegation: {current['name']} ({current['id']}) is on leave ({current['on_leave_from']} to {current['on_leave_to']}) with NO delegate; escalated to {mgr['name']} ({mgr['id']})."
                    )
                    current = mgr
                    status = "escalated_leave"
                else:
                    notes.append(
                        f"P-07 ALERT: {current['name']} ({current['id']}) is on leave ({current['on_leave_from']} to {current['on_leave_to']}) with NO delegate and no available higher manager — human assignment required!"
                    )
                    status = "blocked_leave_no_delegate"

        return {
            "approver_id": current["id"],
            "approver_name": current["name"],
            "approver_role": current["role"],
            "approver_dept": current["department"],
            "original_id": target["id"],
            "original_name": target["name"],
            "notes": notes,
            "status": status,
        }


company_kit = CompanyKit()
