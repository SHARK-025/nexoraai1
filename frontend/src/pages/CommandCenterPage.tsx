import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api, formatDateTime } from "../api";
import { useAppContext } from "../contexts/AppContext";

export function CommandCenterPage() {
  const navigate = useNavigate();
  const { toast } = useAppContext();
  const [department, setDepartment] = useState("all");
  const [requestId, setRequestId] = useState("");
  const [eventType, setEventType] = useState("all");
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<Awaited<ReturnType<typeof api.getCommandCenter>> | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getCommandCenter({
        department,
        request_id: requestId.trim() || undefined,
        event_type: eventType,
      });
      setData(res);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to load AI Command Center", "error");
    } finally {
      setLoading(false);
    }
  }, [department, requestId, eventType, toast]);

  useEffect(() => {
    const t = setTimeout(load, 150);
    return () => clearTimeout(t);
  }, [load]);

  const badgeTone = (et: string) => {
    if (et === "sla_breached" || et === "auto_escalated" || et === "unauthorized_attempt")
      return "bg-status-delayed-bg text-status-delayed border-status-delayed/30";
    if (et === "human_approved" || et === "workflow_completed" || et === "tool_executed")
      return "bg-status-done-bg text-status-done border-status-done/25";
    if (et === "admin_override" || et === "more_info_requested")
      return "bg-status-waiting-bg text-status-waiting border-status-waiting/30";
    return "bg-accent text-primary border-primary/20";
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">AI Command Center</h1>
            <span className="inline-flex items-center gap-1 rounded-full bg-cyan/15 border border-cyan/35 px-2.5 py-0.5 text-[11px] font-semibold text-foreground">
              <Sparkles className="h-3 w-3 text-cyan" />
              {data?.ai_status.configured ? `Groq: ${data.ai_status.model}` : "Local NLP"}
            </span>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Live enterprise operations stream tracking every AI extraction, policy check, approval gate, and execution event.
          </p>
        </div>

        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-card px-3.5 py-2 text-xs font-semibold text-foreground hover:bg-muted cursor-pointer w-fit"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Stream
        </button>
      </div>

      {/* Operational KPIs */}
      {data && (
        <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
          {[
            { label: "Incoming Requests", value: data.kpis.total_incoming, Icon: Activity, color: "text-primary" },
            { label: "Being Analysed", value: data.kpis.analyzing, Icon: Cpu, color: "text-cyan" },
            { label: "Policies Evaluated", value: data.kpis.policies_evaluated, Icon: ShieldCheck, color: "text-primary" },
            { label: "Pending Approvals", value: data.kpis.pending_approvals, Icon: CheckCircle2, color: "text-status-waiting" },
            { label: "Active Executions", value: data.kpis.active_executions, Icon: Sparkles, color: "text-status-running" },
            { label: "Delayed / Flagged", value: data.kpis.delayed_or_failed, Icon: AlertTriangle, color: "text-status-delayed" },
          ].map(({ label, value, Icon, color }) => (
            <div key={label} className="rounded-2xl border border-border bg-card p-4 shadow-sm">
              <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                <span className="truncate">{label}</span>
                <Icon className={`h-4 w-4 shrink-0 ${color}`} />
              </div>
              <p className="mt-2 text-2xl font-semibold text-foreground tabular-nums">{value}</p>
            </div>
          ))}
        </div>
      )}

      {/* Filters */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 rounded-2xl border border-border bg-card p-4 shadow-sm">
        <select
          value={department}
          onChange={(e) => setDepartment(e.target.value)}
          aria-label="Filter stream by department"
          className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground"
        >
          <option value="all">All Departments</option>
          {(data?.filters.departments || []).map((d) => (
            <option key={d} value={d}>{d}</option>
          ))}
        </select>

        <input
          type="text"
          value={requestId}
          onChange={(e) => setRequestId(e.target.value)}
          aria-label="Filter stream by request ID"
          placeholder="Filter by Request ID (e.g. REQ-...)"
          className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground"
        />

        <select
          value={eventType}
          onChange={(e) => setEventType(e.target.value)}
          aria-label="Filter stream by event type"
          className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground"
        >
          <option value="all">All Event Types</option>
          {(data?.filters.event_types || []).map((et) => (
            <option key={et} value={et}>{et}</option>
          ))}
        </select>
      </div>

      {/* Real Event Activity Stream */}
      <section className="rounded-2xl border border-border bg-card shadow-sm overflow-hidden">
        <div className="px-5 py-3.5 border-b border-border bg-muted/30 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-foreground">Live Operational Activity Stream</h2>
          <span className="text-xs text-muted-foreground tabular-nums">
            {data?.activity_stream.length || 0} recorded events
          </span>
        </div>

        {loading && !data ? (
          <div className="p-6 space-y-3 animate-pulse">
            {[1, 2, 3, 4].map((i) => <div key={i} className="h-12 rounded-xl bg-muted" />)}
          </div>
        ) : (
          <ul className="divide-y divide-border">
            {(data?.activity_stream || []).map((ev) => (
              <li
                key={ev.event_id}
                className="px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 hover:bg-muted/25 transition-colors"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {formatDateTime(ev.timestamp)}
                    </span>
                    <button
                      type="button"
                      onClick={() => navigate(`/requests/${ev.request_id}`)}
                      className="font-mono text-[11px] font-semibold text-primary hover:underline cursor-pointer"
                    >
                      {ev.request_id}
                    </button>
                    <span className={`rounded-md border px-2 py-0.5 font-mono text-[10px] font-semibold ${badgeTone(ev.event_type)}`}>
                      {ev.event_type}
                    </span>
                    {ev.department && (
                      <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                        {ev.department}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-foreground leading-relaxed">{ev.message}</p>
                </div>
                <span className="text-[11px] font-medium text-muted-foreground whitespace-nowrap">
                  {ev.actor}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
