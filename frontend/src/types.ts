export type WorkflowStatus =
  | "needs_info"
  | "on_hold"
  | "pending"
  | "running"
  | "waiting_for_human"
  | "done"
  | "completed"
  | "delayed"
  | "rejected"
  | "skipped";

export interface HealthInfo {
  status: string;
  service: string;
  ai_provider?: string;
  groq_configured?: boolean;
  groq_model?: string | null;
  groq_state?: string;
  gemini_configured: boolean;
  gemini_model: string;
  workflows_loaded: string[];
  policies_loaded: number;
  clauses_indexed: number;
}

export interface WorkflowField {
  name: string;
  label: string;
  type: string;
  hint?: string;
  values?: string[];
  follow_up?: string;
  default?: string;
}

export interface WorkflowDefinition {
  id: string;
  name: string;
  description: string;
  version: string;
  icon: string;
  category: string;
  example_prompts: string[];
  required_fields: WorkflowField[];
  optional_fields: WorkflowField[];
  steps: Array<{
    id: string;
    name: string;
    department: string;
    approver: string;
    type: string;
    sla_hours: number;
    escalation_path: string;
    always_include?: boolean;
    include_when?: string;
    description?: string;
  }>;
  source_file: string;
  raw_yaml: string;
}

export interface PolicyDecision {
  decision_id: string;
  policy_id: string;
  policy_title: string;
  clause_id: string;
  clause_title: string;
  clause_text: string;
  matched_reason: string;
  resulting_action: string;
  severity: "info" | "warning" | "high" | "critical";
  retrieval_score: number;
  retrieval_method: string;
  step_ids?: string[];
}

export interface WorkflowStep {
  id: number;
  request_id: string;
  step_id: string;
  step_order: number;
  name: string;
  department: string;
  approver: string;
  step_type: string;
  tool_name?: string | null;
  sensitive: boolean;
  requires_human: boolean;
  sla_hours: number;
  base_sla_hours: number;
  escalation_path: string;
  description: string;
  status: WorkflowStatus;
  sla_breached: boolean;
  decision_by?: string | null;
  decision_comment?: string | null;
  policy_ids: string[];
  started_at?: string | null;
  completed_at?: string | null;
  duration_hours?: number | null;
  task_id?: string;
  deadline?: string | null;
  escalation_status?: "none" | "at_risk" | "escalated";
}

export interface AuditEvent {
  id: number;
  event_id?: string;
  request_id: string;
  step_id?: string | null;
  event_type: string;
  actor: string;
  message: string;
  metadata: Record<string, unknown>;
  timestamp: string;
}

export interface ToolLog {
  id: number;
  request_id: string;
  step_id: string;
  tool_name: string;
  status: string;
  payload: Record<string, unknown>;
  result: Record<string, unknown>;
  timestamp: string;
}

export interface PurchaseOrder {
  po_number: string;
  request_id: string;
  item: string;
  vendor: string;
  department: string;
  requester: string;
  amount: number;
  status: string;
  approved_by: string[];
  created_at: string;
}

export interface DelayPrediction {
  likely_stall_step_id: string;
  likely_stall_step_name: string;
  risk_level: "low" | "medium" | "high";
  breach_probability: number;
  predicted_wait_hours: number;
  sla_hours: number;
  sample_size: number;
  factors: string[];
  recommendation: string;
  step_risks: Array<{
    step_id: string;
    name: string;
    department: string;
    predicted_hours: number;
    sla_hours: number;
    breach_probability: number;
    sample_size: number;
  }>;
}

export interface RequestSummary {
  id: string;
  workflow_id: string;
  workflow_name: string;
  raw_text: string;
  status: WorkflowStatus;
  item: string | null;
  vendor: string | null;
  amount: number | null;
  urgency: string | null;
  requester: string | null;
  department: string | null;
  justification: string | null;
  extraction_mode: string;
  missing_fields: string[];
  follow_up_question: string | null;
  is_demo: boolean;
  is_historical: boolean;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  breach_count?: number;
  total_hours?: number;
}

export interface RiskScore {
  score: number;
  level: "low" | "medium" | "high";
  fast_track: boolean;
  routing_note: string;
  factors: string[];
}

export interface SimilarRequest {
  request_id: string;
  item: string | null;
  vendor: string | null;
  department: string | null;
  requester: string | null;
  amount: number;
  status: string;
  days_ago: number;
  similarity: number;
  message: string;
}

export interface DecisionTrailItem {
  step_id: string;
  step_order: number;
  step_name: string;
  department: string;
  status: string;
  requires_human: boolean;
  plain_english_summary: string;
  policies: Array<{
    policy_id: string;
    policy_title: string;
    clause_id: string;
    clause_title: string;
    clause_text: string;
    reasoning: string;
    action: string;
    severity: string;
  }>;
}

export interface WhatIfResult {
  sample_size: number;
  baseline_threshold: number;
  new_threshold: number;
  baseline_sla_hours: number;
  new_sla_hours: number;
  auto_escalate_pct?: number;
  baseline_avg_hours: number;
  new_avg_hours: number;
  hours_saved_per_request: number;
  total_hours_saved: number;
  bypassed_requests: number;
  bypass_pct: number;
  remaining_in_finance?: number;
  baseline_breach_rate: number;
  new_breach_rate: number;
  breach_rate_delta: number;
  remaining_breach_rate?: number;
  summary: string;
}

export interface AuditLogRow extends AuditEvent {
  workflow_name?: string | null;
  item?: string | null;
}

export interface RequestDetail extends RequestSummary {
  extracted: Record<string, unknown>;
  delay_prediction: DelayPrediction | null;
  steps: WorkflowStep[];
  decisions: PolicyDecision[];
  events: AuditEvent[];
  tool_logs: ToolLog[];
  purchase_orders: PurchaseOrder[];
  risk_score?: RiskScore;
  similar_requests?: SimilarRequest[];
  decision_trail?: DecisionTrailItem[];
}

export interface InboxItem {
  request_id: string;
  workflow_id: string;
  workflow_name: string;
  step_id: string;
  step_name: string;
  step_department: string;
  approver: string;
  status: WorkflowStatus;
  sla_hours: number;
  escalation_path: string;
  sla_breached: boolean;
  elapsed_hours: number | null;
  started_at: string | null;
  item: string | null;
  vendor: string | null;
  amount: number | null;
  urgency: string | null;
  requester: string | null;
  department: string | null;
  justification: string | null;
  is_demo: boolean;
  policy_ids: string[];
  decisions: PolicyDecision[];
  risk_score?: RiskScore;
}

export interface StepStat {
  step_id: string;
  name: string;
  department: string;
  step_type: string;
  requires_human: boolean;
  avg_order: number;
  count: number;
  avg_hours: number;
  median_hours: number;
  p90_hours: number;
  sla_hours: number;
  breach_count: number;
  breach_rate: number;
  is_bottleneck: boolean;
  ratio_to_sla: number;
}

export interface BottleneckItem extends StepStat {
  severity: "warning" | "critical";
  suggestion: {
    type: string;
    title: string;
    description: string;
    estimated_impact: string;
  };
}

export interface InsightsData {
  kpis: {
    total_requests: number;
    completed_requests: number;
    waiting_for_human: number;
    active_workflows?: number;
    pending_approvals?: number;
    delayed_requests: number;
    rejected_requests: number;
    completion_rate_pct?: number;
    sla_compliance_pct: number;
    avg_cycle_hours: number;
    bottleneck_count: number;
    primary_bottleneck: string | null;
  };
  step_stats: StepStat[];
  bottlenecks: BottleneckItem[];
  process_flow: {
    nodes: StepStat[];
    edges: Array<{ from: string; to: string; volume: number }>;
  };
  department_budgets: Array<{
    department: string;
    cap: number;
    spent: number;
    utilization_pct: number;
    request_count: number;
    avg_amount: number;
  }>;
  department_workload?: Array<{
    department: string;
    total: number;
    completed: number;
    pending: number;
    delayed: number;
  }>;
  status_breakdown?: Array<{
    status: string;
    label: string;
    count: number;
  }>;
  recent_activity?: Array<{
    event_id: string;
    request_id: string;
    event_type: string;
    actor: string;
    message: string;
    timestamp: string;
  }>;
  workflow_breakdown: Array<{
    workflow_id: string;
    workflow_name: string;
    count: number;
  }>;
}

export interface PolicyClause {
  clause_id: string;
  title: string;
  text: string;
  keywords: string[];
  action: string;
  severity: "info" | "warning" | "high" | "critical";
  condition: Record<string, unknown>;
}

export interface PolicyDocument {
  policy_id: string;
  title: string;
  category: string;
  workflows: string[];
  version: string;
  effective_date: string;
  owner: string;
  summary: string;
  approved_vendors?: string[];
  department_budgets?: Record<string, { cap: number; spent: number }>;
  triggered_request_count?: number;
  clauses: PolicyClause[];
}

export interface PolicySearchResult {
  policy_id: string;
  policy_title: string;
  category: string;
  owner: string;
  clause_id: string;
  title: string;
  text: string;
  action: string;
  severity: string;
  score: number;
  retrieval_method: string;
}
