from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class CreateRequestPayload(BaseModel):
    text: str = Field(..., min_length=2, description="Natural language business request")
    workflow_id: str = Field(default="procurement", description="Config-driven workflow ID")
    requester_hint: str | None = None
    overrides: dict[str, Any] | None = None


class ReplyRequestPayload(BaseModel):
    reply_text: str = Field(..., min_length=1, description="Follow-up answer supplying missing fields")
    overrides: dict[str, Any] | None = None


class ApprovalActionPayload(BaseModel):
    approver: str = Field(default="Finance Controller", min_length=1)
    comment: str = Field(default="")
    role: str | None = Field(default=None, description="Optional caller role for RBAC enforcement")


class RequestInfoPayload(BaseModel):
    approver: str = Field(default="Department Manager", min_length=1)
    question: str = Field(..., min_length=3, description="Clarifying question for requester")
    role: str | None = Field(default=None)


class AdminOverridePayload(BaseModel):
    admin_name: str = Field(default="Platform Admin", min_length=1)
    justification: str = Field(..., min_length=5, description="Required justification for Admin override")
    action: str = Field(default="approve", pattern="^(approve|reject)$")


class SimulateDelayPayload(BaseModel):
    extra_hours: float = Field(default=18.0, ge=1.0, le=240.0)


class WhatIfPayload(BaseModel):
    workflow_id: str = "procurement"
    finance_threshold: float = Field(default=4500.0, ge=500.0, le=20000.0)
    finance_sla_hours: float = Field(default=24.0, ge=4.0, le=96.0)
    auto_escalate_pct: float = Field(default=0.75, ge=0.4, le=1.0)


class ApplySuggestionPayload(BaseModel):
    workflow_id: str = "procurement"
    step_id: str = "finance_approval"
    suggestion_type: str = "raise_threshold"
    new_sla_hours: float | None = None
    new_threshold: float | None = None
    actor: str = "Admin"


class PredictDelayPayload(BaseModel):
    workflow_id: str = "procurement"
    department: str = "Engineering"
    amount: float = 0.0
    urgency: str = "medium"
    vendor: str | None = None
    vendor_approved: bool = True
    step_ids: list[str] | None = None
