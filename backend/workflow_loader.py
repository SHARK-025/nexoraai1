from __future__ import annotations

from pathlib import Path
from typing import Any
import yaml

from backend.config import WORKFLOWS_DIR


def load_all_workflows(workflows_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    target = workflows_dir or WORKFLOWS_DIR
    workflows: dict[str, dict[str, Any]] = {}
    if not target.exists():
        return workflows

    for path in sorted(target.glob("*.yaml")) + sorted(target.glob("*.yml")):
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        if isinstance(data, dict) and data.get("id"):
            data["_source_file"] = path.name
            data["_raw_yaml"] = path.read_text(encoding="utf-8")
            workflows[data["id"]] = data
    return workflows


def get_workflow(workflow_id: str) -> dict[str, Any]:
    workflows = load_all_workflows()
    if workflow_id not in workflows:
        raise KeyError(f"Workflow '{workflow_id}' not found in {WORKFLOWS_DIR}")
    return workflows[workflow_id]
