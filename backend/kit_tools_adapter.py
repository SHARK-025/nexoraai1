"""Adapter integrating company_kit/ps2_mock_company/tools/mock_tools.py safely.

Uses the exact same JSONL log file (tools_log.jsonl) and safety guardrail:
PO creation is strictly rejected unless a named human approver is provided.
Nothing leaves the local machine.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from backend.company_kit_loader import KIT_DIR

TOOLS_LOG_PATH = KIT_DIR / "tools" / "tools_log.jsonl"


def _append_log(tool: str, payload: dict[str, Any]) -> dict[str, Any]:
    TOOLS_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "tool": tool, **payload}
    with TOOLS_LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    return {"ok": True, "entry": entry}


def mock_email(to: str, subject: str, body: str) -> dict[str, Any]:
    return _append_log("email", {"to": to, "subject": subject, "body": body})


def mock_notify(to: str, text: str) -> dict[str, Any]:
    return _append_log("notify", {"to": to, "text": text})


def mock_po(vendor: str, amount: float, approved_by: str | None, request_id: str | None = None) -> dict[str, Any]:
    # Exact safety guardrail from supplied tools/mock_tools.py
    if not approved_by or not str(approved_by).strip():
        raise ValueError("PO needs a named human approver (P-09 & mock_tools.py guardrail)")
    payload: dict[str, Any] = {"vendor": vendor, "amount": amount, "approved_by": str(approved_by).strip()}
    if request_id:
        payload["request_id"] = request_id
    return _append_log("po", payload)


def read_tools_log(limit: int = 100) -> list[dict[str, Any]]:
    if not TOOLS_LOG_PATH.exists():
        return []
    lines = TOOLS_LOG_PATH.read_text(encoding="utf-8").splitlines()
    entries: list[dict[str, Any]] = []
    for ln in reversed(lines[-limit:]):
        ln = ln.strip()
        if not ln:
            continue
        try:
            entries.append(json.loads(ln))
        except Exception:
            continue
    return entries
