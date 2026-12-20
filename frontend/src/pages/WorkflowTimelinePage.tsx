import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  Bell,
  Bot,
  CheckCircle2,
  Clock,
  CopyCheck,
  FileCheck2,
  HelpCircle,
  Loader2,
  Mail,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  UserCheck,
  XCircle,
} from "lucide-react";
import { api, formatCurrency, formatDateTime, formatDuration } from "../api";
import type { PolicyDecision, RequestDetail, WorkflowStep } from "../types";
import { RiskBadge, SeverityBadge, StatusBadge, UrgencyBadge } from "../components/StatusBadge";
import { WhyModal } from "../components/WhyModal";
import { ActionModal, type ActionMode } from "../components/ActionModal";
import { EmptyState } from "../components/EmptyState";
import { useAppContext } from "../contexts/AppContext";

const STEP_RING_STYLE: Record<string, string> = {
  done: "border-status-done bg-status-done text-primary-foreground",
  completed: "border-status-done bg-status-done text-primary-foreground",
  waiting_for_human: "border-status-waiting bg-status-waiting text-primary-foreground",
  delayed: "border-status-delayed bg-status-delayed text-primary-foreground",
  running: "border-status-running bg-status-running text-primary-foreground",
  rejected: "border-status-rejected bg-status-rejected text-primary-foreground",
  pending: "border-border bg-muted text-muted-foreground",
  skipped: "border-border bg-muted text-muted-foreground",
};

const STEP_CARD_STYLE: Record<string, string> = {
  delayed: "border-status-delayed/40 bg-status-delayed-bg/35",
  waiting_for_human: "border-status-waiting/40 bg-status-waiting-bg/35",
  done: "border-border bg-card",
  running: "border-status-running/40 bg-status-running-bg/30",
  rejected: "border-status-rejected/40 bg-status-rejected-bg/30",
  pending: "border-border bg-muted/30",
  skipped: "border-border bg-muted/20 opacity-75",
};

export function WorkflowTimelinePage({ onDataChanged }: { onDataChanged: () => void }) {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { role, roleActorName, toast } = useAppContext();
  const [data, setData] = useState<RequestDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [acting, setActing] = useState(false);
  const [activeTab, setActiveTab] = useState<"timeline" | "trail" | "tools" | "audit">("timeline");
  const [modalState, setModalState] = useState<{
    open: boolean;
    mode: ActionMode;
    step: WorkflowStep | null;
  }>({ open: false, mode: "approve", step: null });
  const [whyOpen, setWhyOpen] = useState<{
    open: boolean;
    title: string;
    subtitle?: string;
    decisions: PolicyDecision[];
  }>({ open: false, title: "", decisions: [] });

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getRequest(id);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load workflow");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const handleConfirmAction = async (payload: {
    actor: string;
    comment: string;
    overrideAction?: "approve" | "reject";
  }) => {
    if (!data || !modalState.step) return;
    setActing(true);
    try {
      let updated: RequestDetail;
      if (modalState.mode === "override") {
        updated = await api.overrideStep(
          data.id,
          modalState.step.step_id,
          payload.actor,
          payload.comment,
          payload.overrideAction || "approve"
        );
        toast(`Admin override logged for ${modalState.step.name}.`, "success");
      } else if (modalState.mode === "info") {
        updated = await api.requestInfoStep(
          data.id,
          modalState.step.step_id,
          payload.actor,
          payload.comment,
          role
        );
        toast(`Placed ${modalState.step.name} on hold & notified requester.`, "info");
      } else if (modalState.mode === "reject") {
        updated = await api.rejectStep(data.id, modalState.step.step_id, payload.actor, payload.comment, role);
        toast(`Rejected ${modalState.step.name}. Notification email sent.`, "info");
      } else {
        updated = await api.approveStep(data.id, modalState.step.step_id, payload.actor, payload.comment, role);
        toast(`Approved ${modalState.step.name}. Engine resumed.`, "success");
      }
      setData(updated);
      setModalState({ open: false, mode: "approve", step: null });
      onDataChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Action failed", "error");
    } finally {
      setActing(false);
    }
  };

  const handleAutoEscalate = async () => {
    if (!data) return;
    setActing(true);
    try {
      const updated = await api.autoEscalate(data.id, 18);
      setData(updated);
      onDataChanged();
      toast("SLA breach simulated & delegate approver notified via Slack + Email!", "info");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not escalate step", "error");
    } finally {
      setActing(false);
    }
  };

  const openStepWhy = (step: WorkflowStep) => {
    if (!data) return;
    const matched = data.decisions.filter(
      (d) => (d.step_ids || []).includes(step.step_id) || step.policy_ids.includes(d.policy_id)
    );
    setWhyOpen({
      open: true,
      title: `Why "${step.name}" is in this workflow`,
      subtitle: `${data.id} · Approver: ${step.approver} · SLA: ${step.sla_hours}h`,
      decisions: matched,
    });
  };

  if (loading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-8 w-64 rounded-lg bg-muted" />
        <div className="h-32 rounded-2xl bg-muted" />
        <div className="h-64 rounded-2xl bg-muted" />
      </div>
    );
  }

  if (error && !data) {
    return (
      <EmptyState
        icon={<AlertTriangle className="h-5 w-5 text-status-delayed" />}
        title="Could not load workflow"
        description={error}
        action={
          <button
            type="button"
            onClick={() => navigate("/history")}
            className="rounded-xl bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground cursor-pointer"
          >
            Back to Execution History
          </button>
        }
      />
    );
  }

  if (!data) return null;

  const hasWaiting = data.steps.some((s) => s.status === "waiting_for_human");
  const hasDelayed = data.steps.some((s) => s.status === "delayed");
  const toolIcon = (name: string) => {
    if (name === "send_email") return <Mail className="h-4 w-4 text-primary" />;
    if (name === "send_notification") return <Bell className="h-4 w-4 text-status-waiting" />;
    if (name === "create_purchase_order") return <FileCheck2 className="h-4 w-4 text-status-done" />;
    return <Terminal className="h-4 w-4 text-muted-foreground" />;
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3">
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="inline-flex w-fit items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground cursor-pointer"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back
        </button>

        <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4 rounded-2xl border border-border bg-card p-5 shadow-sm">
          <div className="space-y-2 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-semibold text-primary bg-accent px-2 py-0.5 rounded">
                {data.id}
              </span>
              <span className="rounded-md bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                {data.workflow_name}
              </span>
              <StatusBadge status={data.status} />
              <UrgencyBadge urgency={data.urgency} />
              {data.risk_score && (
                <RiskBadge
                  level={data.risk_score.level}
                  score={data.risk_score.score}
                  fastTrack={data.risk_score.fast_track}
                />
              )}
              {data.is_demo && (
                <span className="rounded-md bg-primary/10 text-primary px-2 py-0.5 text-[11px] font-semibold">
                  DEMO
                </span>
              )}
            </div>
            <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-foreground">
              {data.item || data.workflow_name}
            </h1>
            <p className="text-xs text-muted-foreground max-w-2xl leading-relaxed">
              {data.justification || data.raw_text}
            </p>
            <div className="flex flex-wrap gap-x-5 gap-y-1.5 pt-1 text-xs text-muted-foreground">
              <span>
                Vendor: <strong className="text-foreground">{data.vendor || "—"}</strong>
              </span>
              <span>
                Amount: <strong className="text-foreground tabular-nums">{formatCurrency(data.amount)}</strong>
              </span>
              <span>
                Department: <strong className="text-foreground">{data.department || "—"}</strong>
              </span>
              <span>
                Requester: <strong className="text-foreground">{data.requester || "—"}</strong>
              </span>
            </div>
          </div>

          <div className="flex flex-wrap gap-2 shrink-0">
            {hasWaiting && !hasDelayed && (
              <button
                type="button"
                onClick={handleAutoEscalate}
                disabled={acting}
                className="inline-flex items-center gap-1.5 rounded-xl border border-status-delayed/40 bg-status-delayed-bg px-3 py-2 text-xs font-semibold text-status-delayed hover:opacity-90 disabled:opacity-50 cursor-pointer"
              >
                <AlertTriangle className="h-3.5 w-3.5" />
                Simulate Auto-Escalation
              </button>
            )}
            <button
              type="button"
              onClick={() =>
                setWhyOpen({
                  open: true,
                  title: `All Policy Decisions (${data.decisions.length})`,
                  subtitle: `Full RAG citation report for ${data.id}`,
                  decisions: data.decisions,
                })
              }
              className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-background px-3 py-2 text-xs font-semibold text-foreground hover:bg-muted cursor-pointer"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-primary" />
              Why? ({data.decisions.length} policies)
            </button>
          </div>
        </div>
      </div>

      {/* Purchase Order Banner */}
      {data.purchase_orders.length > 0 && (
        <div className="rounded-2xl border border-status-done/35 bg-status-done-bg/45 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-status-done text-primary-foreground">
              <FileCheck2 className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-foreground">
                Purchase Order Issued: <span className="font-mono">{data.purchase_orders[0].po_number}</span>
              </p>
              <p className="text-xs text-muted-foreground">
                {data.purchase_orders[0].item} · {data.purchase_orders[0].vendor} ·{" "}
                {formatCurrency(data.purchase_orders[0].amount)}
              </p>
            </div>
          </div>
          <span className="text-xs font-medium text-status-done">Mock ERP Committed</span>
        </div>
      )}

      {/* On-Hold Clarification Banner */}
      {data.status === "on_hold" && data.follow_up_question && (
        <div className="rounded-2xl border border-status-waiting/40 bg-status-waiting-bg/50 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="text-xs space-y-0.5">
            <p className="font-semibold text-foreground flex items-center gap-1.5">
              <HelpCircle className="h-4 w-4 text-status-waiting" />
              Request On Hold — More Information Requested
            </p>
            <p className="text-foreground/90">“{data.follow_up_question}”</p>
          </div>
          <button
            type="button"
            onClick={async () => {
              const ans = window.prompt("Enter your reply to resume the workflow:");
              if (!ans || !ans.trim()) return;
              try {
                const upd = await api.replyToRequest(data.id, { reply_text: ans.trim() });
                setData(upd);
                onDataChanged();
                toast("Clarification submitted — workflow resumed!", "success");
              } catch (err) {
                toast(err instanceof Error ? err.message : "Failed to reply", "error");
              }
            }}
            className="shrink-0 rounded-xl bg-status-waiting px-3.5 py-2 text-xs font-semibold text-primary-foreground cursor-pointer"
          >
            Reply &amp; Resume
          </button>
        </div>
      )}

      {/* Duplicate / Similar Requests Alert */}
      {data.similar_requests && data.similar_requests.length > 0 && (
        <div className="rounded-2xl border border-status-waiting/35 bg-status-waiting-bg/35 p-4 space-y-2">
          <p className="text-xs font-semibold text-foreground flex items-center gap-2">
            <CopyCheck className="h-4 w-4 text-status-waiting" />
            Similar Historical Requests ({data.similar_requests.length})
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            {data.similar_requests.map((m) => (
              <button
                key={m.request_id}
                type="button"
                onClick={() => navigate(`/requests/${m.request_id}`)}
                className="rounded-xl border border-border bg-card p-2.5 text-left text-xs hover:border-primary/40 transition-colors cursor-pointer"
              >
                <p className="font-mono text-[11px] font-semibold text-primary">{m.request_id}</p>
                <p className="text-foreground/90 mt-0.5 line-clamp-2">{m.message}</p>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Delay Prediction */}
      {data.delay_prediction && (
        <div
          className={`rounded-2xl border p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
            data.delay_prediction.risk_level === "high"
              ? "border-status-delayed/30 bg-status-delayed-bg/40"
              : "border-status-waiting/30 bg-status-waiting-bg/35"
          }`}
        >
          <div className="flex items-start gap-3">
            <Clock className="h-5 w-5 shrink-0 mt-0.5 text-status-delayed" />
            <div className="text-xs space-y-0.5">
              <p className="font-semibold text-foreground">
                Delay Prediction: Likely stall at {data.delay_prediction.likely_stall_step_name} (
                {Math.round(data.delay_prediction.breach_probability * 100)}% SLA breach risk)
              </p>
              <p className="text-muted-foreground">
                Expected wait {data.delay_prediction.predicted_wait_hours}h vs {data.delay_prediction.sla_hours}h SLA.{" "}
                {data.delay_prediction.recommendation}
              </p>
            </div>
          </div>
          <span className="shrink-0 rounded-full border border-border bg-card px-2.5 py-1 text-[11px] font-mono text-muted-foreground tabular-nums">
            n={data.delay_prediction.sample_size} historical
          </span>
        </div>
      )}

      {/* Tabs + Color Legend */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="inline-flex flex-wrap rounded-xl border border-border bg-card p-1 w-fit">
          {[
            { id: "timeline", label: `Timeline (${data.steps.length})` },
            { id: "trail", label: `Decision Trail` },
            { id: "tools", label: `Tool Logs (${data.tool_logs.length})` },
            { id: "audit", label: `Events (${data.events.length})` },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id as typeof activeTab)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                activeTab === t.id
                  ? "bg-foreground text-background"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
          <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-status-pending" />Pending</span>
          <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-status-waiting" />Waiting</span>
          <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-status-done" />Done</span>
          <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-status-delayed" />Delayed</span>
        </div>
      </div>

      {/* TIMELINE TAB */}
      {activeTab === "timeline" && (
        <div className="space-y-4">
          {data.steps.map((step, idx) => {
            const canAct = step.status === "waiting_for_human" || step.status === "delayed";
            return (
              <div key={step.step_id} className="relative flex gap-3 sm:gap-4">
                {idx < data.steps.length - 1 && (
                  <div className="absolute left-[18px] top-10 -bottom-4 w-0.5 bg-border" aria-hidden="true" />
                )}
                <div
                  className={`relative z-10 flex h-9 w-9 shrink-0 items-center justify-center rounded-full border-2 text-xs font-semibold ${
                    STEP_RING_STYLE[step.status] || STEP_RING_STYLE.pending
                  }`}
                >
                  {step.status === "done" ? (
                    <CheckCircle2 className="h-4 w-4" />
                  ) : step.status === "delayed" ? (
                    <AlertTriangle className="h-4 w-4" />
                  ) : step.status === "rejected" ? (
                    <XCircle className="h-4 w-4" />
                  ) : step.status === "running" ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    step.step_order
                  )}
                </div>

                <div
                  className={`flex-1 min-w-0 rounded-2xl border p-4 shadow-sm space-y-3 ${
                    STEP_CARD_STYLE[step.status] || STEP_CARD_STYLE.pending
                  }`}
                >
                  <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-semibold text-foreground">{step.name}</h3>
                        <StatusBadge status={step.status} compact />
                        <span className="inline-flex items-center gap-1 rounded-md bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                          {step.requires_human ? <UserCheck className="h-3 w-3" /> : <Bot className="h-3 w-3" />}
                          {step.requires_human ? "Human Gate" : "Automated"}
                        </span>
                      </div>
                      <p className="text-xs text-muted-foreground">{step.description}</p>
                    </div>

                    <button
                      type="button"
                      onClick={() => openStepWhy(step)}
                      className="self-start shrink-0 rounded-lg border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground hover:bg-accent transition-colors cursor-pointer"
                    >
                      Why?
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground">
                    {step.task_id && (
                      <span>Task: <strong className="font-mono text-[11px] text-foreground">{step.task_id}</strong></span>
                    )}
                    <span>Dept: <strong className="text-foreground">{step.department}</strong></span>
                    <span>Approver: <strong className="text-foreground">{step.approver}</strong></span>
                    <span>
                      SLA: <strong className="text-foreground tabular-nums">{step.sla_hours}h</strong>
                      {step.duration_hours != null && (
                        <span className={`ml-1 font-semibold tabular-nums ${step.sla_breached ? "text-status-delayed" : "text-status-done"}`}>
                          (took {formatDuration(step.duration_hours)})
                        </span>
                      )}
                    </span>
                    {step.deadline && (
                      <span>Deadline: <strong className="text-foreground font-mono text-[11px]">{formatDateTime(step.deadline)}</strong></span>
                    )}
                    <span>
                      Escalation: <strong className="text-foreground">{step.escalation_path}</strong>
                      {step.escalation_status && step.escalation_status !== "none" && (
                        <span className="ml-1 uppercase text-[10px] font-semibold text-status-delayed">
                          [{step.escalation_status}]
                        </span>
                      )}
                    </span>
                  </div>

                  {step.decision_by && (
                    <div className="rounded-xl bg-background/80 border border-border px-3 py-2 text-xs">
                      <span className="font-semibold text-foreground">{step.decision_by}</span>
                      {step.decision_comment && (
                        <span className="text-muted-foreground"> — “{step.decision_comment}”</span>
                      )}
                      {step.completed_at && (
                        <span className="ml-2 font-mono text-[11px] text-muted-foreground">
                          {formatDateTime(step.completed_at)}
                        </span>
                      )}
                    </div>
                  )}

                  {canAct && (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => setModalState({ open: true, mode: "approve", step })}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-status-done px-3.5 py-2 text-xs font-semibold text-primary-foreground hover:opacity-95 cursor-pointer"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => setModalState({ open: true, mode: "reject", step })}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-status-rejected/30 bg-status-rejected-bg px-3.5 py-2 text-xs font-semibold text-status-rejected hover:opacity-90 cursor-pointer"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Reject
                      </button>
                      <button
                        type="button"
                        onClick={() => setModalState({ open: true, mode: "info", step })}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-background px-3.5 py-2 text-xs font-medium text-foreground hover:bg-muted cursor-pointer"
                      >
                        <HelpCircle className="h-3.5 w-3.5 text-primary" />
                        Request Info
                      </button>
                      {role === "Admin" && (
                        <button
                          type="button"
                          onClick={() => setModalState({ open: true, mode: "override", step })}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-status-waiting/40 bg-status-waiting-bg px-3.5 py-2 text-xs font-semibold text-status-waiting hover:opacity-90 cursor-pointer"
                        >
                          <ShieldAlert className="h-3.5 w-3.5" />
                          Override with Justification
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* DECISION TRAIL TAB */}
      {activeTab === "trail" && (
        <section className="space-y-4">
          <div className="rounded-2xl border border-primary/20 bg-accent/40 p-4 flex items-start gap-3">
            <Scale className="h-5 w-5 text-primary shrink-0 mt-0.5" />
            <div className="text-xs">
              <p className="font-semibold text-foreground">Explainable Decision Trail</p>
              <p className="text-muted-foreground mt-0.5">
                Every workflow step mapped directly to its governing policy ID, clause ID, exact clause text, and plain-English reasoning.
              </p>
            </div>
          </div>

          {(data.decision_trail || []).map((t) => (
            <div key={t.step_id} className="rounded-2xl border border-border bg-card p-4 sm:p-5 shadow-sm space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-muted font-mono text-xs font-semibold text-foreground">
                    {t.step_order}
                  </span>
                  <h3 className="text-sm font-semibold text-foreground">{t.step_name}</h3>
                  <StatusBadge status={t.status} compact />
                </div>
                <span className="text-xs text-muted-foreground">{t.department}</span>
              </div>
              <p className="text-xs text-foreground/90 bg-muted/40 rounded-lg px-3 py-2 border border-border/60">
                {t.plain_english_summary}
              </p>
              {t.policies.length > 0 && (
                <div className="space-y-2">
                  {t.policies.map((p, idx) => (
                    <div key={`${p.clause_id}-${idx}`} className="rounded-xl border border-border bg-background p-3 space-y-1.5 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-semibold text-primary bg-accent px-2 py-0.5 rounded">
                            {p.policy_id}
                          </span>
                          <span className="font-mono text-muted-foreground">{p.clause_id}</span>
                          <span className="font-semibold text-foreground">{p.clause_title}</span>
                        </div>
                        <SeverityBadge severity={p.severity} />
                      </div>
                      <blockquote className="border-l-2 border-primary/40 pl-3 text-muted-foreground leading-relaxed">
                        {p.clause_text}
                      </blockquote>
                      <p>
                        <strong className="text-foreground">Plain-English Reasoning:</strong>{" "}
                        <span className="text-muted-foreground">{p.reasoning}</span> →{" "}
                        <span className="font-medium text-primary">{p.action}</span>
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </section>
      )}

      {/* TOOL LOGS TAB */}
      {activeTab === "tools" && (
        <div className="space-y-3">
          {data.tool_logs.length === 0 ? (
            <EmptyState
              icon={<Terminal className="h-5 w-5" />}
              title="No mock tool calls logged yet"
              description="Run Demo or submit a new request to inspect live email, Slack, and PO tool logs."
            />
          ) : (
            data.tool_logs.map((tl) => (
              <div key={tl.id} className="rounded-2xl border border-border bg-card p-4 space-y-2 shadow-sm">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {toolIcon(tl.tool_name)}
                    <span className="font-mono text-xs font-semibold text-foreground">{tl.tool_name}()</span>
                    <span className="rounded bg-status-done-bg px-1.5 py-0.5 text-[10px] font-semibold text-status-done uppercase">
                      {tl.status}
                    </span>
                  </div>
                  <span className="font-mono text-[11px] text-muted-foreground">{formatDateTime(tl.timestamp)}</span>
                </div>
                <p className="text-xs text-foreground">{String(tl.result?.summary || "")}</p>
                <details className="rounded-lg bg-muted/50 border border-border">
                  <summary className="cursor-pointer px-3 py-1.5 text-[11px] font-medium text-muted-foreground">
                    Inspect payload &amp; result JSON
                  </summary>
                  <pre className="overflow-x-auto px-3 pb-2.5 text-[11px] font-mono text-foreground">
                    {JSON.stringify({ payload: tl.payload, result: tl.result }, null, 2)}
                  </pre>
                </details>
              </div>
            ))
          )}
        </div>
      )}

      {/* EVENTS AUDIT TAB */}
      {activeTab === "audit" && (
        <div className="rounded-2xl border border-border bg-card overflow-hidden shadow-sm">
          <ul className="divide-y divide-border">
            {data.events.map((ev) => (
              <li key={ev.id} className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-4 py-3 text-xs">
                <div className="space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`font-mono text-[11px] font-semibold px-1.5 py-0.5 rounded ${
                        ev.event_type === "admin_override"
                          ? "bg-status-waiting-bg text-status-waiting"
                          : "bg-accent text-primary"
                      }`}
                    >
                      {ev.event_type}
                    </span>
                    <span className="font-medium text-foreground">{ev.actor}</span>
                  </div>
                  <p className="text-muted-foreground">{ev.message}</p>
                </div>
                <span className="font-mono text-[11px] text-muted-foreground whitespace-nowrap">
                  {formatDateTime(ev.timestamp)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <WhyModal
        open={whyOpen.open}
        title={whyOpen.title}
        subtitle={whyOpen.subtitle}
        decisions={whyOpen.decisions}
        onClose={() => setWhyOpen((prev) => ({ ...prev, open: false }))}
      />

      {modalState.step && (
        <ActionModal
          open={modalState.open}
          mode={modalState.mode}
          requestId={data.id}
          stepName={modalState.step.name}
          defaultActor={modalState.mode === "override" ? roleActorName : modalState.step.approver}
          busy={acting}
          onClose={() => setModalState({ open: false, mode: "approve", step: null })}
          onConfirm={handleConfirmAction}
        />
      )}
    </div>
  );
}
