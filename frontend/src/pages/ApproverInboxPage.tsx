import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  HelpCircle,
  Inbox as InboxIcon,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  XCircle,
} from "lucide-react";
import { api, formatCurrency, formatDuration } from "../api";
import type { InboxItem, PolicyDecision } from "../types";
import { RiskBadge, StatusBadge, UrgencyBadge } from "../components/StatusBadge";
import { WhyModal } from "../components/WhyModal";
import { ActionModal, type ActionMode } from "../components/ActionModal";
import { EmptyState } from "../components/EmptyState";
import { useAppContext } from "../contexts/AppContext";

export function ApproverInboxPage({ onDataChanged }: { onDataChanged: () => void }) {
  const navigate = useNavigate();
  const { role, roleActorName, toast } = useAppContext();
  const [items, setItems] = useState<InboxItem[]>([]);
  const [totalPending, setTotalPending] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | "delayed" | "urgent" | "high_value">("all");
  const [busy, setBusy] = useState(false);
  const [modal, setModal] = useState<{
    open: boolean;
    mode: ActionMode;
    item: InboxItem | null;
  }>({ open: false, mode: "approve", item: null });
  const [whyOpen, setWhyOpen] = useState<{
    open: boolean;
    title: string;
    subtitle?: string;
    decisions: PolicyDecision[];
  }>({ open: false, title: "", decisions: [] });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getInbox(role);
      setItems(res.items);
      setTotalPending(res.total_pending ?? res.count);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load inbox";
      setError(msg);
      toast(msg, "error");
    } finally {
      setLoading(false);
    }
  }, [role, toast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleConfirm = async (payload: {
    actor: string;
    comment: string;
    overrideAction?: "approve" | "reject";
  }) => {
    if (!modal.item) return;
    setBusy(true);
    try {
      if (modal.mode === "override") {
        await api.overrideStep(
          modal.item.request_id,
          modal.item.step_id,
          payload.actor,
          payload.comment,
          payload.overrideAction || "approve"
        );
        toast(`Admin override applied on ${modal.item.request_id}.`, "success");
      } else if (modal.mode === "info") {
        await api.requestInfoStep(
          modal.item.request_id,
          modal.item.step_id,
          payload.actor,
          payload.comment,
          role
        );
        toast(`Placed ${modal.item.request_id} on hold & notified requester.`, "info");
      } else if (modal.mode === "reject") {
        await api.rejectStep(modal.item.request_id, modal.item.step_id, payload.actor, payload.comment, role);
        toast(`Rejected ${modal.item.request_id} with reason recorded.`, "info");
      } else {
        await api.approveStep(modal.item.request_id, modal.item.step_id, payload.actor, payload.comment, role);
        toast(`Approved ${modal.item.request_id}. Workflow advanced.`, "success");
      }
      setModal({ open: false, mode: "approve", item: null });
      await load();
      onDataChanged();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Action failed", "error");
    } finally {
      setBusy(false);
    }
  };

  const filtered = items.filter((item) => {
    if (filter === "delayed") return item.status === "delayed" || item.sla_breached;
    if (filter === "urgent") return item.urgency === "high" || item.urgency === "critical";
    if (filter === "high_value") return (item.amount || 0) >= 3000;
    return true;
  });

  const delayedCount = items.filter((i) => i.status === "delayed" || i.sla_breached).length;

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-tight text-foreground">Approver Inbox</h1>
              <span className="inline-flex items-center gap-1 rounded-full bg-accent border border-primary/20 px-2.5 py-0.5 text-xs font-semibold text-primary">
                <UserCheck className="h-3.5 w-3.5" />
                {role} View
              </span>
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              Showing {items.length} of {totalPending} total pending approval{totalPending === 1 ? "" : "s"} for role{" "}
              <strong className="text-foreground">{role}</strong>
              {delayedCount > 0 ? ` · ${delayedCount} breaching SLA` : ""}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter inbox items">
          {[
            { id: "all", label: `All (${items.length})` },
            { id: "delayed", label: `Delayed (${delayedCount})` },
            { id: "urgent", label: "Urgent" },
            { id: "high_value", label: "≥ $3,000" },
          ].map((chip) => (
            <button
              key={chip.id}
              type="button"
              role="tab"
              aria-selected={filter === chip.id}
              onClick={() => setFilter(chip.id as typeof filter)}
              className={`rounded-full px-3 py-1.5 text-xs font-medium border transition-colors cursor-pointer ${
                filter === chip.id
                  ? "bg-foreground text-background border-foreground"
                  : "bg-card text-muted-foreground border-border hover:text-foreground"
              }`}
            >
              {chip.label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-status-delayed/30 bg-status-delayed-bg px-4 py-2.5 text-xs text-status-delayed">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 animate-pulse">
          {[1, 2].map((k) => (
            <div key={k} className="h-56 rounded-2xl bg-muted" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<InboxIcon className="h-5 w-5" />}
          title={role === "Employee" ? "Employees have no approval gates" : "All caught up for this role"}
          description={
            role === "Employee"
              ? `There are ${totalPending} pending approval(s) assigned to Manager / Finance. Switch the Role dropdown in the top bar to review them.`
              : `No pending ${role} approvals match this filter. Switch roles or click Run Demo.`
          }
          action={
            <button
              type="button"
              onClick={() => navigate(role === "Employee" ? "/" : "/history")}
              className="rounded-xl bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground cursor-pointer"
            >
              {role === "Employee" ? "Submit a Request" : "View Execution History"}
            </button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filtered.map((item) => {
            const key = `${item.request_id}:${item.step_id}`;
            const isDelayed = item.status === "delayed" || item.sla_breached;

            return (
              <article
                key={key}
                className={`rounded-2xl border p-4 sm:p-5 shadow-sm flex flex-col justify-between gap-4 ${
                  isDelayed ? "border-status-delayed/45 bg-status-delayed-bg/25" : "border-border bg-card"
                }`}
              >
                <div className="space-y-3">
                  {isDelayed && (
                    <div className="flex items-center gap-2 rounded-xl bg-status-delayed text-primary-foreground px-3 py-2 text-xs font-semibold">
                      <AlertTriangle className="h-4 w-4 shrink-0" />
                      <span>
                        SLA Breached · Waiting {formatDuration(item.elapsed_hours)} vs {item.sla_hours}h SLA
                      </span>
                    </div>
                  )}

                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-xs font-semibold text-primary">{item.request_id}</span>
                        <StatusBadge status={item.status} compact />
                        <UrgencyBadge urgency={item.urgency} />
                      </div>
                      <h2 className="text-base font-semibold text-foreground leading-snug">
                        {item.item || item.workflow_name}
                      </h2>
                      <p className="text-xs text-muted-foreground">
                        Gate: <strong className="text-foreground">{item.step_name}</strong> · {item.approver}
                      </p>
                      {item.risk_score && (
                        <RiskBadge
                          level={item.risk_score.level}
                          score={item.risk_score.score}
                          fastTrack={item.risk_score.fast_track}
                        />
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => navigate(`/requests/${item.request_id}`)}
                      aria-label={`View timeline for ${item.request_id}`}
                      className="rounded-lg border border-border bg-background p-2 text-muted-foreground hover:text-foreground cursor-pointer shrink-0"
                    >
                      <ArrowUpRight className="h-4 w-4" />
                    </button>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5 rounded-xl bg-background border border-border p-3 text-xs">
                    <div>
                      <span className="text-muted-foreground block text-[11px]">Amount</span>
                      <span className="font-semibold text-foreground tabular-nums">
                        {formatCurrency(item.amount)}
                      </span>
                    </div>
                    <div>
                      <span className="text-muted-foreground block text-[11px]">Vendor</span>
                      <span className="font-medium text-foreground truncate block">{item.vendor || "—"}</span>
                    </div>
                    <div>
                      <span className="text-muted-foreground block text-[11px]">Requester</span>
                      <span className="font-medium text-foreground truncate block">{item.requester || "—"}</span>
                    </div>
                    <div>
                      <span className="text-muted-foreground block text-[11px]">Department</span>
                      <span className="font-medium text-foreground truncate block">{item.department || "—"}</span>
                    </div>
                  </div>

                  {item.justification && (
                    <p className="text-xs text-muted-foreground leading-relaxed line-clamp-2">
                      “{item.justification}”
                    </p>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                    <span className="truncate">Escalate: {item.escalation_path}</span>
                    <button
                      type="button"
                      onClick={() =>
                        setWhyOpen({
                          open: true,
                          title: `Why "${item.step_name}" requires approval`,
                          subtitle: `${item.request_id} · ${item.workflow_name}`,
                          decisions: item.decisions.filter(
                            (d) => item.policy_ids.length === 0 || item.policy_ids.includes(d.policy_id)
                          ),
                        })
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground hover:bg-accent cursor-pointer shrink-0"
                    >
                      <ShieldCheck className="h-3.5 w-3.5 text-primary" />
                      Why?
                    </button>
                  </div>
                </div>

                {/* Touch-friendly mobile actions */}
                <div className="space-y-2 pt-3 border-t border-border/70">
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => setModal({ open: true, mode: "approve", item })}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-status-done px-3 py-3 text-xs font-semibold text-primary-foreground hover:opacity-95 active:scale-[0.98] cursor-pointer"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      Approve
                    </button>
                    <button
                      type="button"
                      onClick={() => setModal({ open: true, mode: "reject", item })}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-status-rejected/30 bg-status-rejected-bg px-3 py-3 text-xs font-semibold text-status-rejected hover:opacity-90 active:scale-[0.98] cursor-pointer"
                    >
                      <XCircle className="h-4 w-4" />
                      Reject
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => setModal({ open: true, mode: "info", item })}
                    className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl border border-border bg-background px-3 py-2 text-xs font-medium text-foreground hover:bg-muted cursor-pointer"
                  >
                    <HelpCircle className="h-3.5 w-3.5 text-primary" />
                    Request More Information
                  </button>
                  {role === "Admin" && (
                    <button
                      type="button"
                      onClick={() => setModal({ open: true, mode: "override", item })}
                      className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl border border-status-waiting/40 bg-status-waiting-bg px-3 py-2.5 text-xs font-semibold text-status-waiting hover:opacity-90 cursor-pointer"
                    >
                      <ShieldAlert className="h-4 w-4" />
                      Admin Override with Justification
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}

      <WhyModal
        open={whyOpen.open}
        title={whyOpen.title}
        subtitle={whyOpen.subtitle}
        decisions={whyOpen.decisions}
        onClose={() => setWhyOpen((prev) => ({ ...prev, open: false }))}
      />

      {modal.item && (
        <ActionModal
          open={modal.open}
          mode={modal.mode}
          requestId={modal.item.request_id}
          stepName={modal.item.step_name}
          defaultActor={modal.mode === "override" ? roleActorName : modal.item.approver}
          busy={busy}
          onClose={() => setModal({ open: false, mode: "approve", item: null })}
          onConfirm={handleConfirm}
        />
      )}
    </div>
  );
}
