"""Real process-mining analytics computed from company_kit/ps2_mock_company/history/past_cases.csv."""
from __future__ import annotations

import csv
import statistics
from collections import defaultdict
from datetime import datetime
from typing import Any

from backend.company_kit_loader import KIT_DIR

PAST_CASES_CSV = KIT_DIR / "history" / "past_cases.csv"


def _parse_dt(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.strip())
    except Exception:
        return None


def compute_past_cases_analytics() -> dict[str, Any]:
    if not PAST_CASES_CSV.exists():
        return {"total_cases": 0, "total_rows": 0, "steps": [], "departments": [], "monthly_trends": []}

    with PAST_CASES_CSV.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    cases: set[str] = set()
    by_step: dict[str, dict[str, Any]] = {}
    by_dept: dict[str, dict[str, Any]] = {}
    monthly: dict[str, dict[str, Any]] = defaultdict(lambda: {"month": "", "cases": set(), "internal_waits": [], "vendor_waits": []})
    internal_waits_all: list[float] = []
    vendor_waits_all: list[float] = []
    sla_total = 0
    sla_breached = 0

    for r in rows:
        cid = r["case_id"].strip()
        step = r["step"].strip()
        dept = r["department"].strip()
        cases.add(cid)

        t_ready = _parse_dt(r["became_ready_at"])
        t_start = _parse_dt(r["work_started_at"])
        t_done = _parse_dt(r["completed_at"])
        if not (t_ready and t_start and t_done):
            continue

        wait_h = max((t_start - t_ready).total_seconds() / 3600.0, 0.0)
        proc_h = max((t_done - t_start).total_seconds() / 3600.0, 0.0)
        is_vendor = step == "delivery" or dept.lower() == "vendor"

        if is_vendor:
            vendor_waits_all.append(wait_h)
        else:
            internal_waits_all.append(wait_h)

        # P-06 SLA: 2 working days (48h) for approval steps
        is_approval_step = "approval" in step or step in ("budget_check", "quote_collection")
        breached = False
        if is_approval_step:
            sla_total += 1
            if (wait_h + proc_h) > 48.0:
                sla_breached += 1
                breached = True

        sg = by_step.setdefault(step, {"step": step, "is_vendor": is_vendor, "waits": [], "procs": [], "breaches": 0, "count": 0})
        sg["waits"].append(wait_h)
        sg["procs"].append(proc_h)
        sg["count"] += 1
        if breached:
            sg["breaches"] += 1

        dg = by_dept.setdefault(dept, {"department": dept, "is_vendor": is_vendor, "waits": [], "procs": [], "breaches": 0, "count": 0})
        dg["waits"].append(wait_h)
        dg["procs"].append(proc_h)
        dg["count"] += 1
        if breached:
            dg["breaches"] += 1

        mk = t_ready.strftime("%Y-%m")
        m = monthly[mk]
        m["month"] = mk
        m["cases"].add(cid)
        if is_vendor:
            m["vendor_waits"].append(wait_h)
        else:
            m["internal_waits"].append(wait_h)

    def _summarize(group: dict[str, dict[str, Any]], key_name: str) -> list[dict[str, Any]]:
        out = []
        for g in group.values():
            w = g["waits"]
            p = g["procs"]
            out.append({
                key_name: g[key_name],
                "is_vendor": g["is_vendor"],
                "delay_type": "external_vendor" if g["is_vendor"] else "internal_approval",
                "count": g["count"],
                "median_wait_hours": round(statistics.median(w), 1) if w else 0.0,
                "avg_wait_hours": round(sum(w) / len(w), 1) if w else 0.0,
                "median_proc_hours": round(statistics.median(p), 2) if p else 0.0,
                "avg_proc_hours": round(sum(p) / len(p), 2) if p else 0.0,
                "sla_breach_count": g["breaches"],
                "sla_breach_pct": round((g["breaches"] / g["count"]) * 100, 1) if g["count"] else 0.0,
            })
        out.sort(key=lambda x: x["median_wait_hours"], reverse=True)
        return out

    steps_summary = _summarize(by_step, "step")
    depts_summary = _summarize(by_dept, "department")
    internal_bottlenecks = [s for s in steps_summary if not s["is_vendor"] and s["step"] not in ("request_received", "closed")]
    vendor_steps = [s for s in steps_summary if s["is_vendor"]]

    trends = []
    for mk in sorted(monthly.keys()):
        m = monthly[mk]
        trends.append({
            "month": mk,
            "cases": len(m["cases"]),
            "avg_internal_wait_hours": round(sum(m["internal_waits"]) / len(m["internal_waits"]), 1) if m["internal_waits"] else 0.0,
            "avg_vendor_wait_hours": round(sum(m["vendor_waits"]) / len(m["vendor_waits"]), 1) if m["vendor_waits"] else 0.0,
        })

    return {
        "source_file": "history/past_cases.csv",
        "total_cases": len(cases),
        "total_rows": len(rows),
        "summary": {
            "median_internal_wait_hours": round(statistics.median(internal_waits_all), 1) if internal_waits_all else 0.0,
            "avg_internal_wait_hours": round(sum(internal_waits_all) / len(internal_waits_all), 1) if internal_waits_all else 0.0,
            "median_vendor_wait_hours": round(statistics.median(vendor_waits_all), 1) if vendor_waits_all else 0.0,
            "avg_vendor_wait_hours": round(sum(vendor_waits_all) / len(vendor_waits_all), 1) if vendor_waits_all else 0.0,
            "approval_sla_compliance_pct": round(((sla_total - sla_breached) / sla_total) * 100, 1) if sla_total else 100.0,
            "approval_sla_breached": sla_breached,
            "approval_sla_checked": sla_total,
            "top_internal_bottleneck": internal_bottlenecks[0] if internal_bottlenecks else None,
            "vendor_delivery": vendor_steps[0] if vendor_steps else None,
        },
        "steps": steps_summary,
        "internal_steps": internal_bottlenecks,
        "departments": depts_summary,
        "monthly_trends": trends,
    }
