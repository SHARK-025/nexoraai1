import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  Loader2,
  MinusCircle,
  XCircle,
} from "lucide-react";
import type { WorkflowStatus } from "../types";

const CONFIG: Record<
  string,
  { label: string; className: string; Icon: typeof Clock; pulse?: boolean }
> = {
  pending: {
    label: "Pending",
    className: "bg-status-pending-bg text-status-pending border-status-pending/20",
    Icon: Clock,
  },
  running: {
    label: "Running",
    className: "bg-status-running-bg text-status-running border-status-running/20",
    Icon: Loader2,
    pulse: true,
  },
  waiting_for_human: {
    label: "Waiting for Human",
    className: "bg-status-waiting-bg text-status-waiting border-status-waiting/25",
    Icon: Clock,
  },
  needs_info: {
    label: "Needs Info",
    className: "bg-status-waiting-bg text-status-waiting border-status-waiting/25",
    Icon: HelpCircle,
  },
  on_hold: {
    label: "On Hold (Info Requested)",
    className: "bg-status-waiting-bg text-status-waiting border-status-waiting/35",
    Icon: HelpCircle,
  },
  done: {
    label: "Done",
    className: "bg-status-done-bg text-status-done border-status-done/20",
    Icon: CheckCircle2,
  },
  completed: {
    label: "Completed",
    className: "bg-status-done-bg text-status-done border-status-done/20",
    Icon: CheckCircle2,
  },
  delayed: {
    label: "Delayed (SLA Breach)",
    className: "bg-status-delayed-bg text-status-delayed border-status-delayed/30",
    Icon: AlertTriangle,
  },
  rejected: {
    label: "Rejected",
    className: "bg-status-rejected-bg text-status-rejected border-status-rejected/25",
    Icon: XCircle,
  },
  skipped: {
    label: "Skipped",
    className: "bg-muted text-muted-foreground border-border",
    Icon: MinusCircle,
  },
};

export function StatusBadge({
  status,
  compact = false,
}: {
  status: WorkflowStatus | string;
  compact?: boolean;
}) {
  const cfg = CONFIG[status] || CONFIG.pending;
  const Icon = cfg.Icon;
  const text = compact && status === "waiting_for_human" ? "Needs Approval" : compact && status === "delayed" ? "Delayed" : cfg.label;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${cfg.className}`}
    >
      <Icon className={`h-3.5 w-3.5 shrink-0 ${cfg.pulse ? "animate-spin" : ""}`} aria-hidden="true" />
      <span>{text}</span>
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  const styles: Record<string, string> = {
    critical: "bg-status-delayed-bg text-status-delayed border-status-delayed/30",
    high: "bg-status-waiting-bg text-status-waiting border-status-waiting/30",
    warning: "bg-status-waiting-bg text-status-waiting border-status-waiting/20",
    info: "bg-accent text-accent-foreground border-primary/15",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide ${
        styles[severity] || styles.info
      }`}
    >
      {severity}
    </span>
  );
}

export function UrgencyBadge({ urgency }: { urgency: string | null | undefined }) {
  const u = (urgency || "medium").toLowerCase();
  const styles: Record<string, string> = {
    critical: "bg-status-delayed-bg text-status-delayed border-status-delayed/30",
    high: "bg-status-waiting-bg text-status-waiting border-status-waiting/30",
    medium: "bg-status-running-bg text-status-running border-status-running/20",
    low: "bg-muted text-muted-foreground border-border",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium capitalize ${
        styles[u] || styles.medium
      }`}
    >
      {u}
    </span>
  );
}

export function RiskBadge({
  level,
  score,
  fastTrack,
}: {
  level: "low" | "medium" | "high" | string;
  score?: number;
  fastTrack?: boolean;
}) {
  const l = (level || "medium").toLowerCase();
  const styles: Record<string, string> = {
    high: "bg-status-delayed-bg text-status-delayed border-status-delayed/30",
    medium: "bg-status-waiting-bg text-status-waiting border-status-waiting/30",
    low: "bg-status-done-bg text-status-done border-status-done/25",
  };
  return (
    <span className="inline-flex items-center gap-1.5 flex-wrap">
      <span
        className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-semibold capitalize ${
          styles[l] || styles.medium
        }`}
      >
        <span>{l} Risk</span>
        {score != null && <span className="font-mono tabular-nums opacity-80">({score})</span>}
      </span>
      {fastTrack && (
        <span className="inline-flex items-center rounded-md bg-accent border border-primary/20 px-1.5 py-0.5 text-[10px] font-semibold text-primary">
          Fast-Track
        </span>
      )}
    </span>
  );
}
