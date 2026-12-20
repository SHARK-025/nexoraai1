import type {
  AuditLogRow,
  HealthInfo,
  InboxItem,
  InsightsData,
  PolicyDocument,
  PolicySearchResult,
  RequestDetail,
  RequestSummary,
  WhatIfResult,
  WorkflowDefinition,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") || "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    ...init,
  });
  if (!res.ok) {
    let msg = `API error (${res.status})`;
    try {
      const body = await res.json();
      msg = body.detail || body.message || msg;
    } catch {
      // ignore non-json
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthInfo>("/health"),

  listWorkflows: () => request<{ workflows: WorkflowDefinition[] }>("/workflows"),

  listPolicies: () =>
    request<{
      policies: PolicyDocument[];
      approved_vendors: string[];
      department_budgets: Record<string, { cap: number; spent: number }>;
      retrieval_mode: string;
    }>("/policies"),

  searchPolicies: (q: string, workflowId?: string) => {
    const params = new URLSearchParams({ q });
    if (workflowId && workflowId !== "all") params.set("workflow_id", workflowId);
    return request<{ query: string; results: PolicySearchResult[]; count: number }>(
      `/policies/search?${params.toString()}`
    );
  },

  previewRequest: (payload: { text: string; workflow_id: string; overrides?: Record<string, unknown> }) =>
    request<{
      workflow_id: string;
      workflow_name: string;
      extracted: Record<string, unknown>;
      missing_fields: string[];
      invalid_amount: boolean;
      follow_up_question: string | null;
      extraction_mode: string;
      risk_score: { score: number; level: string; fast_track: boolean; routing_note: string; factors: string[] };
      similar_requests: Array<{ request_id: string; message: string }>;
    }>("/requests/preview", { method: "POST", body: JSON.stringify(payload) }),

  requestsExportUrl: (params?: { workflow_id?: string; status?: string }) => {
    const sp = new URLSearchParams();
    if (params?.workflow_id && params.workflow_id !== "all") sp.set("workflow_id", params.workflow_id);
    if (params?.status && params.status !== "all") sp.set("status", params.status);
    const qs = sp.toString();
    return `${API_BASE}/requests/export${qs ? `?${qs}` : ""}`;
  },

  getCommandCenter: (params?: { department?: string; request_id?: string; event_type?: string }) => {
    const sp = new URLSearchParams();
    if (params?.department && params.department !== "all") sp.set("department", params.department);
    if (params?.request_id) sp.set("request_id", params.request_id);
    if (params?.event_type && params.event_type !== "all") sp.set("event_type", params.event_type);
    const qs = sp.toString();
    return request<{
      ai_status: { configured: boolean; model: string | null; state: string; last_error: string | null };
      kpis: {
        total_incoming: number;
        analyzing: number;
        policies_evaluated: number;
        pending_approvals: number;
        active_executions: number;
        delayed_or_failed: number;
      };
      activity_stream: Array<{
        event_id: string;
        request_id: string;
        step_id: string | null;
        event_type: string;
        actor: string;
        message: string;
        timestamp: string;
        department: string | null;
        item: string | null;
      }>;
      filters: { departments: string[]; event_types: string[] };
    }>(`/command-center${qs ? `?${qs}` : ""}`);
  },

  getEscalations: () =>
    request<{
      overdue_count: number;
      tasks: Array<{
        request_id: string;
        step_id: string;
        step_name: string;
        department: string;
        primary_approver: string;
        backup_approver: string;
        waiting_hours: number;
        sla_hours: number;
        is_overdue: boolean;
        status: string;
        item: string | null;
        amount: number | null;
        urgency: string | null;
        requester: string | null;
        reason: string;
      }>;
      history: Array<{
        id: number;
        request_id: string;
        step_id: string;
        department: string;
        primary_approver: string;
        backup_approver: string;
        waiting_hours: number;
        sla_hours: number;
        reason: string;
        status: string;
        created_at: string;
      }>;
      notifications: Array<{
        id: number;
        request_id: string;
        channel: string;
        recipient: string;
        title: string;
        message: string;
        severity: string;
        created_at: string;
      }>;
    }>("/escalations"),

  notifyEscalationBackup: (requestId: string, stepId: string, approver: string, comment: string) =>
    request<Record<string, unknown>>(`/escalations/${requestId}/${stepId}/notify`, {
      method: "POST",
      body: JSON.stringify({ approver, comment }),
    }),

  getWorkloads: () =>
    request<{
      departments: Array<{
        department: string;
        assigned: number;
        pending: number;
        completed: number;
        overdue: number;
        avg_hours: number;
      }>;
    }>("/workloads"),

  getAiSummary: () =>
    request<{ summary: string; source: string; live_ai: boolean; fallback_reason?: string | null }>(
      "/insights/ai-summary"
    ),

  createRequest: (payload: {
    text: string;
    workflow_id: string;
    requester_hint?: string;
    overrides?: Record<string, unknown>;
  }) =>
    request<RequestDetail>("/requests", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  replyToRequest: (
    requestId: string,
    payload: { reply_text: string; overrides?: Record<string, unknown> }
  ) =>
    request<RequestDetail>(`/requests/${requestId}/reply`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runDemo: () => request<RequestDetail>("/requests/demo", { method: "POST" }),

  listRequests: (params?: {
    status?: string;
    workflow_id?: string;
    department?: string;
    delayed_only?: boolean;
    search?: string;
  }) => {
    const sp = new URLSearchParams();
    if (params?.status) sp.set("status", params.status);
    if (params?.workflow_id) sp.set("workflow_id", params.workflow_id);
    if (params?.department) sp.set("department", params.department);
    if (params?.delayed_only) sp.set("delayed_only", "true");
    if (params?.search) sp.set("search", params.search);
    const qs = sp.toString();
    return request<{ requests: RequestSummary[]; count: number }>(`/requests${qs ? `?${qs}` : ""}`);
  },

  getRequest: (id: string) => request<RequestDetail>(`/requests/${id}`),

  getPolicyRequests: (policyId: string) =>
    request<{
      policy_id: string;
      count: number;
      requests: Array<{
        id: string;
        item: string | null;
        department: string | null;
        amount: number | null;
        status: string;
        created_at: string;
        clause_id: string;
        resulting_action: string;
        matched_reason: string;
      }>;
    }>(`/policies/${encodeURIComponent(policyId)}/requests`),

  approveStep: (requestId: string, stepId: string, approver: string, comment: string, role?: string) =>
    request<RequestDetail>(`/requests/${requestId}/steps/${stepId}/approve`, {
      method: "POST",
      body: JSON.stringify({ approver, comment, role }),
    }),

  rejectStep: (requestId: string, stepId: string, approver: string, comment: string, role?: string) =>
    request<RequestDetail>(`/requests/${requestId}/steps/${stepId}/reject`, {
      method: "POST",
      body: JSON.stringify({ approver, comment, role }),
    }),

  requestInfoStep: (requestId: string, stepId: string, approver: string, question: string, role?: string) =>
    request<RequestDetail>(`/requests/${requestId}/steps/${stepId}/request-info`, {
      method: "POST",
      body: JSON.stringify({ approver, question, role }),
    }),

  simulateDelay: (requestId: string, extraHours = 18) =>
    request<RequestDetail>(`/requests/${requestId}/simulate-delay`, {
      method: "POST",
      body: JSON.stringify({ extra_hours: extraHours }),
    }),

  autoEscalate: (requestId: string, extraHours = 14) =>
    request<RequestDetail>(`/requests/${requestId}/auto-escalate`, {
      method: "POST",
      body: JSON.stringify({ extra_hours: extraHours }),
    }),

  overrideStep: (
    requestId: string,
    stepId: string,
    adminName: string,
    justification: string,
    action: "approve" | "reject" = "approve"
  ) =>
    request<RequestDetail>(`/requests/${requestId}/steps/${stepId}/override`, {
      method: "POST",
      body: JSON.stringify({ admin_name: adminName, justification, action }),
    }),

  getInbox: (role?: string) => {
    const qs = role ? `?role=${encodeURIComponent(role)}` : "";
    return request<{ items: InboxItem[]; count: number; total_pending?: number; role?: string }>(
      `/inbox${qs}`
    );
  },

  getAudit: (params?: { request_id?: string; actor?: string; action?: string; search?: string; from_ts?: string; to_ts?: string }) => {
    const sp = new URLSearchParams();
    if (params?.request_id) sp.set("request_id", params.request_id);
    if (params?.actor) sp.set("actor", params.actor);
    if (params?.action) sp.set("action", params.action);
    if (params?.search) sp.set("search", params.search);
    if (params?.from_ts) sp.set("from_ts", params.from_ts);
    if (params?.to_ts) sp.set("to_ts", params.to_ts);
    const qs = sp.toString();
    return request<{ events: AuditLogRow[]; count: number; actors: string[]; actions: string[] }>(
      `/audit${qs ? `?${qs}` : ""}`
    );
  },

  auditExportUrl: (params?: { request_id?: string; actor?: string; action?: string; search?: string }) => {
    const sp = new URLSearchParams();
    if (params?.request_id) sp.set("request_id", params.request_id);
    if (params?.actor) sp.set("actor", params.actor);
    if (params?.action) sp.set("action", params.action);
    if (params?.search) sp.set("search", params.search);
    const qs = sp.toString();
    return `${API_BASE}/audit/export${qs ? `?${qs}` : ""}`;
  },

  getInsights: (workflowId?: string) => {
    const qs = workflowId && workflowId !== "all" ? `?workflow_id=${encodeURIComponent(workflowId)}` : "";
    return request<InsightsData>(`/insights${qs}`);
  },

  runWhatIf: (payload: {
    workflow_id: string;
    finance_threshold: number;
    finance_sla_hours: number;
    auto_escalate_pct: number;
  }) =>
    request<WhatIfResult>("/insights/what-if", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  applySuggestion: (payload: {
    workflow_id: string;
    step_id: string;
    suggestion_type: string;
    new_sla_hours?: number;
    new_threshold?: number;
    actor?: string;
  }) =>
    request<{ ok: boolean; workflow_id: string; source_file: string; changes: string[]; updated_at: string }>(
      "/insights/apply-suggestion",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
};

export function formatCurrency(amount: number | null | undefined, currency?: string | null): string {
  if (amount == null || Number.isNaN(amount)) return "—";
  const cur = (currency || "USD").toUpperCase() === "INR" ? "INR" : "USD";
  return new Intl.NumberFormat(cur === "INR" ? "en-IN" : "en-US", {
    style: "currency",
    currency: cur,
    maximumFractionDigits: amount % 1 === 0 ? 0 : 2,
  }).format(amount);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDuration(hours: number | null | undefined): string {
  if (hours == null || Number.isNaN(hours)) return "—";
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))}m`;
  return `${hours.toFixed(1)}h`;
}
