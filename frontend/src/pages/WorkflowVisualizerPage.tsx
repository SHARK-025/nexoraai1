import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  GitBranch,
  Loader2,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { api, formatDateTime, formatDuration } from "../api";
import type { RequestDetail, RequestSummary, WorkflowStep } from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { useAppContext } from "../contexts/AppContext";

export function WorkflowVisualizerPage() {
  const navigate = useNavigate();
  const { toast } = useAppContext();
  const [list, setList] = useState<RequestSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [detail, setDetail] = useState<RequestDetail | null>(null);
  const [selectedStep, setSelectedStep] = useState<WorkflowStep | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listRequests({ status: "all" })
      .then((res) => {
        setList(res.requests);
        const first = res.requests.find((r) => r.status === "delayed") || res.requests[0];
        if (first) setSelectedId(first.id);
      })
      .catch((err) => toast(err instanceof Error ? err.message : "Failed to load workflows", "error"))
      .finally(() => setLoading(false));
  }, [toast]);

  const loadDetail = useCallback(async (id: string) => {
    if (!id) return;
    try {
      const res = await api.getRequest(id);
      setDetail(res);
      setSelectedStep(res.steps.find((s) => s.status === "delayed" || s.status === "waiting_for_human") || res.steps[0] || null);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to load workflow detail", "error");
    }
  }, [toast]);

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const nodeStyle = (status: string) => {
    switch (status) {
      case "done":
      case "completed":
        return "border-status-done bg-status-done-bg/45 text-status-done";
      case "delayed":
        return "border-status-delayed bg-status-delayed-bg/60 text-status-delayed ring-2 ring-status-delayed/25";
      case "waiting_for_human":
      case "on_hold":
        return "border-status-waiting bg-status-waiting-bg/50 text-status-waiting";
      case "running":
        return "border-status-running bg-status-running-bg/50 text-status-running";
      case "rejected":
        return "border-status-rejected bg-status-rejected-bg/50 text-status-rejected";
      default:
        return "border-border bg-card text-muted-foreground";
    }
  };

  const nodeIcon = (status: string) => {
    if (status === "done" || status === "completed") return <CheckCircle2 className="h-4 w-4" />;
    if (status === "delayed") return <AlertTriangle className="h-4 w-4" />;
    if (status === "rejected") return <XCircle className="h-4 w-4" />;
    if (status === "running") return <Loader2 className="h-4 w-4 animate-spin" />;
    return <Clock className="h-4 w-4" />;
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground flex items-center gap-2">
            <GitBranch className="h-6 w-6 text-primary" />
            Workflow Visualizer
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Interactive node-graph reflecting actual persisted workflow states. Click any node to inspect owner, timing, and policy dependencies.
          </p>
        </div>

        <select
          value={selectedId}
          onChange={(e) => setSelectedId(e.target.value)}
          aria-label="Select workflow request to visualize"
          className="rounded-xl border border-border bg-card px-3.5 py-2 text-xs font-medium text-foreground max-w-sm"
        >
          {list.slice(0, 40).map((r) => (
            <option key={r.id} value={r.id}>
              {r.id} — {r.item || r.workflow_name} ({r.status})
            </option>
          ))}
        </select>
      </div>

      {loading || !detail ? (
        <div className="h-64 rounded-2xl bg-muted animate-pulse" />
      ) : (
        <>
          <div className="rounded-2xl border border-border bg-card p-6 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-semibold text-primary bg-accent px-2 py-0.5 rounded">
                  {detail.id}
                </span>
                <StatusBadge status={detail.status} />
                <span className="text-xs text-muted-foreground">{detail.workflow_name}</span>
              </div>
              <button
                type="button"
                onClick={() => navigate(`/requests/${detail.id}`)}
                className="text-xs font-semibold text-primary hover:underline cursor-pointer"
              >
                Open Full Timeline →
              </button>
            </div>

            {/* Interactive Connected Nodes */}
            <div className="overflow-x-auto pb-3">
              <div className="flex items-stretch gap-2 min-w-max py-2">
                {/* Synthetic Start Node */}
                <div className="flex items-center gap-2">
                  <div className="w-40 rounded-2xl border-2 border-primary bg-accent/60 p-3.5 text-left">
                    <div className="flex items-center gap-1.5 text-primary text-xs font-semibold">
                      <CheckCircle2 className="h-4 w-4" />
                      <span>Submitted</span>
                    </div>
                    <p className="mt-1.5 text-xs font-semibold text-foreground truncate">
                      {detail.requester || "Employee"}
                    </p>
                    <p className="text-[11px] text-muted-foreground mt-0.5">{detail.department}</p>
                  </div>
                  <ArrowRight className="h-4 w-4 text-muted-foreground shrink-0" />
                </div>

                {detail.steps.map((step, idx) => {
                  const active = selectedStep?.step_id === step.step_id;
                  return (
                    <div key={step.step_id} className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setSelectedStep(step)}
                        className={`w-44 rounded-2xl border-2 p-3.5 text-left transition-all hover:shadow-md cursor-pointer ${nodeStyle(
                          step.status
                        )} ${active ? "scale-[1.03] shadow-md ring-2 ring-primary/40" : ""}`}
                      >
                        <div className="flex items-center justify-between text-xs font-semibold">
                          <span className="inline-flex items-center gap-1.5">
                            {nodeIcon(step.status)}
                            <span className="capitalize">{step.status.replace(/_/g, " ")}</span>
                          </span>
                        </div>
                        <p className="mt-2 text-xs font-semibold text-foreground leading-snug line-clamp-2 min-h-[2rem]">
                          {step.name}
                        </p>
                        <p className="text-[10px] text-muted-foreground mt-1 truncate">{step.department}</p>
                      </button>
                      {idx < detail.steps.length - 1 && (
                        <ArrowRight className="h-4 w-4 text-muted-foreground shrink-0" />
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Node Detail Inspector */}
          {selectedStep && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <div className="lg:col-span-2 rounded-2xl border border-border bg-card p-5 shadow-sm space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-mono text-[11px] text-primary font-semibold">
                      {selectedStep.task_id || selectedStep.step_id}
                    </p>
                    <h2 className="text-lg font-semibold text-foreground">{selectedStep.name}</h2>
                  </div>
                  <StatusBadge status={selectedStep.status} />
                </div>

                <p className="text-xs text-muted-foreground leading-relaxed">{selectedStep.description}</p>

                <dl className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                  <div className="rounded-xl border border-border bg-background p-3">
                    <dt className="text-muted-foreground text-[11px]">Department</dt>
                    <dd className="font-semibold text-foreground mt-0.5">{selectedStep.department}</dd>
                  </div>
                  <div className="rounded-xl border border-border bg-background p-3">
                    <dt className="text-muted-foreground text-[11px]">Assigned Approver</dt>
                    <dd className="font-semibold text-foreground mt-0.5">{selectedStep.approver}</dd>
                  </div>
                  <div className="rounded-xl border border-border bg-background p-3">
                    <dt className="text-muted-foreground text-[11px]">Duration / SLA</dt>
                    <dd className="font-semibold text-foreground mt-0.5 tabular-nums">
                      {formatDuration(selectedStep.duration_hours)} / {selectedStep.sla_hours}h
                    </dd>
                  </div>
                  <div className="rounded-xl border border-border bg-background p-3">
                    <dt className="text-muted-foreground text-[11px]">Started</dt>
                    <dd className="font-mono text-[11px] text-foreground mt-0.5">
                      {formatDateTime(selectedStep.started_at)}
                    </dd>
                  </div>
                  <div className="rounded-xl border border-border bg-background p-3">
                    <dt className="text-muted-foreground text-[11px]">Completed</dt>
                    <dd className="font-mono text-[11px] text-foreground mt-0.5">
                      {formatDateTime(selectedStep.completed_at)}
                    </dd>
                  </div>
                  <div className="rounded-xl border border-border bg-background p-3">
                    <dt className="text-muted-foreground text-[11px]">Escalation Path</dt>
                    <dd className="font-medium text-foreground mt-0.5">{selectedStep.escalation_path}</dd>
                  </div>
                </dl>
              </div>

              <div className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
                <h3 className="text-sm font-semibold text-foreground flex items-center gap-1.5">
                  <ShieldCheck className="h-4 w-4 text-primary" />
                  Policy Dependencies
                </h3>
                {selectedStep.policy_ids.length === 0 ? (
                  <p className="text-xs text-muted-foreground">Configured directly by workflow YAML.</p>
                ) : (
                  <div className="space-y-2">
                    {detail.decisions
                      .filter((d) => selectedStep.policy_ids.includes(d.policy_id))
                      .map((d) => (
                        <div key={d.decision_id} className="rounded-xl border border-border bg-background p-3 text-xs space-y-1">
                          <span className="font-mono font-semibold text-primary">{d.clause_id}</span>
                          <p className="font-medium text-foreground">{d.resulting_action}</p>
                          <p className="text-muted-foreground">{d.matched_reason}</p>
                        </div>
                      ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
