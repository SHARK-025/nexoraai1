import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Download, FileSearch, Printer, Search } from "lucide-react";
import { api, formatDateTime } from "../api";
import type { AuditLogRow } from "../types";
import { EmptyState } from "../components/EmptyState";
import { useAppContext } from "../contexts/AppContext";

export function AuditLogPage() {
  const navigate = useNavigate();
  const { toast } = useAppContext();
  const [rows, setRows] = useState<AuditLogRow[]>([]);
  const [actors, setActors] = useState<string[]>([]);
  const [actions, setActions] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [requestFilter, setRequestFilter] = useState("");
  const [actorFilter, setActorFilter] = useState("all");
  const [actionFilter, setActionFilter] = useState("all");
  const [fromTs, setFromTs] = useState("");
  const [toTs, setToTs] = useState("");
  const [search, setSearch] = useState("");
  const [selectedEvent, setSelectedEvent] = useState<AuditLogRow | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getAudit({
        request_id: requestFilter.trim() || undefined,
        actor: actorFilter !== "all" ? actorFilter : undefined,
        action: actionFilter !== "all" ? actionFilter : undefined,
        from_ts: fromTs || undefined,
        to_ts: toTs || undefined,
        search: search.trim() || undefined,
      });
      setRows(res.events);
      setActors(res.actors);
      setActions(res.actions);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to load audit log", "error");
    } finally {
      setLoading(false);
    }
  }, [requestFilter, actorFilter, actionFilter, fromTs, toTs, search, toast]);

  useEffect(() => {
    const t = setTimeout(load, 150);
    return () => clearTimeout(t);
  }, [load]);

  const handleExportCsv = () => {
    const url = api.auditExportUrl({
      request_id: requestFilter.trim() || undefined,
      actor: actorFilter !== "all" ? actorFilter : undefined,
      action: actionFilter !== "all" ? actionFilter : undefined,
      search: search.trim() || undefined,
    });
    window.open(url, "_blank", "noopener,noreferrer");
    toast("Exporting filtered Audit Log as CSV…", "success");
  };

  const handleExportPdf = () => {
    toast("Opening print dialog — choose 'Save as PDF' to export.", "info");
    window.print();
  };

  const actionColor = (action: string) => {
    if (action === "admin_override") return "bg-status-waiting-bg text-status-waiting border-status-waiting/30";
    if (action === "sla_breached" || action === "human_rejected" || action === "auto_escalated")
      return "bg-status-delayed-bg text-status-delayed border-status-delayed/30";
    if (action === "human_approved" || action === "workflow_completed")
      return "bg-status-done-bg text-status-done border-status-done/25";
    if (action === "config_updated") return "bg-accent text-primary border-primary/25";
    return "bg-muted text-foreground border-border";
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Audit Log</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Immutable UTC-timestamped ledger of every AI decision, tool call, approval, escalation, and Admin override.
          </p>
        </div>

        <div className="flex flex-wrap gap-2 print:hidden">
          <button
            type="button"
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-card px-3.5 py-2 text-xs font-semibold text-foreground hover:bg-muted cursor-pointer"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
          <button
            type="button"
            onClick={handleExportPdf}
            className="inline-flex items-center gap-1.5 rounded-xl bg-foreground px-3.5 py-2 text-xs font-semibold text-background hover:opacity-90 cursor-pointer"
          >
            <Printer className="h-3.5 w-3.5" />
            Export PDF
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 rounded-2xl border border-border bg-card p-4 shadow-sm print:hidden">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            aria-label="Search audit messages"
            placeholder="Search messages..."
            className="w-full rounded-xl border border-border bg-background pl-9 pr-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
          />
        </div>
        <input
          type="text"
          value={requestFilter}
          onChange={(e) => setRequestFilter(e.target.value)}
          aria-label="Filter by request ID"
          placeholder="Request ID (e.g. DEMO-...)"
          className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
        />
        <select
          value={actorFilter}
          onChange={(e) => setActorFilter(e.target.value)}
          aria-label="Filter by actor"
          className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
        >
          <option value="all">All Actors</option>
          {actors.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
        <select
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          aria-label="Filter by action type"
          className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
        >
          <option value="all">All Actions</option>
          {actions.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
        <input
          type="date"
          value={fromTs}
          onChange={(e) => setFromTs(e.target.value)}
          aria-label="Filter from date"
          className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground"
        />
        <input
          type="date"
          value={toTs}
          onChange={(e) => setToTs(e.target.value)}
          aria-label="Filter to date"
          className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground"
        />
      </div>

      {loading ? (
        <div className="space-y-2 animate-pulse">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="h-12 rounded-xl bg-muted" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <EmptyState
          icon={<FileSearch className="h-5 w-5" />}
          title="No matching audit events"
          description="Try clearing your actor, request, or action filter."
        />
      ) : (
        <div className="rounded-2xl border border-border bg-card overflow-hidden shadow-sm">
          <div className="px-4 py-2.5 border-b border-border bg-muted/40 flex items-center justify-between text-xs text-muted-foreground">
            <span>Showing {rows.length} timestamped events</span>
            <span className="font-mono text-[11px]">UTC ISO-8601</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-muted/30 border-b border-border text-[11px] uppercase tracking-wider text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Event ID</th>
                  <th className="px-4 py-2.5 font-medium">Timestamp</th>
                  <th className="px-4 py-2.5 font-medium">Request</th>
                  <th className="px-4 py-2.5 font-medium">Action</th>
                  <th className="px-4 py-2.5 font-medium">Actor</th>
                  <th className="px-4 py-2.5 font-medium">Message</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((ev) => (
                  <tr
                    key={ev.id}
                    onClick={() => setSelectedEvent(ev)}
                    className="hover:bg-muted/30 transition-colors cursor-pointer"
                  >
                    <td className="px-4 py-2.5 font-mono text-[11px] font-semibold text-foreground whitespace-nowrap">
                      {ev.event_id || `EVT-${String(ev.id).padStart(5, "0")}`}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-muted-foreground whitespace-nowrap">
                      {formatDateTime(ev.timestamp)}
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => navigate(`/requests/${ev.request_id}`)}
                        className="font-mono font-semibold text-primary hover:underline cursor-pointer"
                      >
                        {ev.request_id}
                      </button>
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span
                        className={`inline-flex rounded-md border px-2 py-0.5 font-mono text-[10px] font-semibold ${actionColor(
                          ev.event_type
                        )}`}
                      >
                        {ev.event_type}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-medium text-foreground whitespace-nowrap">
                      {ev.actor}
                    </td>
                    <td className="px-4 py-2.5 text-muted-foreground min-w-[260px] leading-relaxed">
                      {ev.message}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {selectedEvent && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-sidebar/50 backdrop-blur-sm p-4 print:hidden"
          onClick={() => setSelectedEvent(null)}
        >
          <div
            className="w-full max-w-lg rounded-2xl border border-border bg-card p-5 shadow-2xl space-y-3 text-xs"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-foreground">
                Event Inspector — <span className="font-mono text-primary">{selectedEvent.event_id}</span>
              </h2>
              <button
                type="button"
                onClick={() => setSelectedEvent(null)}
                className="text-muted-foreground hover:text-foreground font-semibold cursor-pointer"
              >
                Close
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2 bg-background border border-border rounded-xl p-3">
              <div><span className="text-muted-foreground block text-[10px]">Request</span><strong className="font-mono text-primary">{selectedEvent.request_id}</strong></div>
              <div><span className="text-muted-foreground block text-[10px]">Action</span><strong className="font-mono">{selectedEvent.event_type}</strong></div>
              <div><span className="text-muted-foreground block text-[10px]">Actor</span><strong>{selectedEvent.actor}</strong></div>
              <div><span className="text-muted-foreground block text-[10px]">Timestamp</span><strong className="font-mono">{formatDateTime(selectedEvent.timestamp)}</strong></div>
            </div>
            <p className="text-foreground leading-relaxed">{selectedEvent.message}</p>
            <pre className="max-h-56 overflow-auto rounded-xl border border-border bg-muted/40 p-3 font-mono text-[11px] text-foreground">
              {JSON.stringify(selectedEvent.metadata || {}, null, 2)}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
