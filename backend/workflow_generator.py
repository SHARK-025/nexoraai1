from __future__ import annotations

import ast
from typing import Any

from backend.workflow_loader import get_workflow


def _safe_eval_expr(expr: str, context: dict[str, Any]) -> bool:
    """Safely evaluate simple boolean config expressions from workflow YAML."""
    if not expr:
        return True
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return False

    def _eval(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return context.get(node.id)
        if isinstance(node, ast.List):
            return [_eval(elt) for elt in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(_eval(elt) for elt in node.elts)
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                return all(_eval(v) for v in node.values)
            if isinstance(node.op, ast.Or):
                return any(_eval(v) for v in node.values)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not _eval(node.operand)
        if isinstance(node, ast.Compare):
            left = _eval(node.left)
            for op, comp in zip(node.ops, node.comparators):
                right = _eval(comp)
                if isinstance(op, ast.GtE) and not (left >= right):
                    return False
                elif isinstance(op, ast.Gt) and not (left > right):
                    return False
                elif isinstance(op, ast.LtE) and not (left <= right):
                    return False
                elif isinstance(op, ast.Lt) and not (left < right):
                    return False
                elif isinstance(op, ast.Eq) and not (left == right):
                    return False
                elif isinstance(op, ast.NotEq) and not (left != right):
                    return False
                elif isinstance(op, ast.In) and not (left in right):
                    return False
                elif isinstance(op, ast.NotIn) and not (left not in right):
                    return False
                left = right
            return True
        raise ValueError(f"Unsupported expression node: {type(node).__name__}")

    try:
        return bool(_eval(tree))
    except Exception:
        return False


def generate_workflow_steps(
    workflow_id: str,
    extracted: dict[str, Any],
    policy_result: dict[str, Any],
) -> list[dict[str, Any]]:
    wf = get_workflow(workflow_id)
    effects = policy_result.get("effects", {})
    decisions = policy_result.get("decisions", [])
    required_by_policy = set(effects.get("require_steps", []))
    sla_adjustments = effects.get("sla_adjustments", {})
    expedite_factor = float(effects.get("expedite_sla_factor", 1.0))
    enforce_hitl = bool(effects.get("enforce_hitl", False))
    escalations_override = effects.get("escalations", {})

    raw_amount = float(extracted.get("amount") or 0.0)
    currency = str(extracted.get("currency") or "USD").upper()
    norm_amount = round(raw_amount / 10.0, 2) if currency == "INR" else raw_amount

    ctx = {
        "amount": norm_amount,
        "urgency": str(extracted.get("urgency") or "medium").lower(),
        "department": str(extracted.get("department") or ""),
        "vendor": str(extracted.get("vendor") or ""),
        "vendor_approved": bool(effects.get("vendor_approved", True)),
        "budget_utilization": float(effects.get("budget_utilization", 0.0)),
        "data_access_level": str(extracted.get("data_access_level") or "internal").lower(),
    }

    generated: list[dict[str, Any]] = []
    order = 1

    for raw_step in wf.get("steps", []):
        sid = raw_step["id"]
        always = bool(raw_step.get("always_include", False))
        cond = raw_step.get("include_when")
        include = always or (sid in required_by_policy) or (cond and _safe_eval_expr(cond, ctx))
        if not include:
            continue

        base_sla = float(raw_step.get("sla_hours", 8))
        sla_hours = base_sla + float(sla_adjustments.get(sid, 0.0))

        # Apply urgency expedited SLA factor on approval steps
        if raw_step.get("type") == "human_approval" and expedite_factor < 1.0:
            sla_hours = max(4.0, round(sla_hours * expedite_factor, 1))
        else:
            sla_hours = round(sla_hours, 1)

        is_human = raw_step.get("type") == "human_approval" or (
            bool(raw_step.get("sensitive", False)) and enforce_hitl
        )

        # Attach citing policy IDs to this step
        step_policy_ids: list[str] = []
        for d in decisions:
            if sid in d.get("step_ids", []) and d["policy_id"] not in step_policy_ids:
                step_policy_ids.append(d["policy_id"])

        generated.append(
            {
                "step_id": sid,
                "step_order": order,
                "name": raw_step["name"],
                "department": raw_step["department"],
                "approver": raw_step["approver"],
                "step_type": raw_step["type"],
                "tool_name": raw_step.get("tool"),
                "sensitive": bool(raw_step.get("sensitive", False)),
                "requires_human": is_human,
                "sla_hours": sla_hours,
                "base_sla_hours": base_sla,
                "escalation_path": escalations_override.get(sid, raw_step.get("escalation_path", "Operations Lead")),
                "description": raw_step.get("description", ""),
                "policy_ids": step_policy_ids,
                "status": "pending",
            }
        )
        order += 1

    return generated
