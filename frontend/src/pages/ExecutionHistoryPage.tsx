import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Download, History as HistoryIcon, Search } from "lucide-react";
import { api, formatCurrency, formatDateTime, formatDuration } from "../api";
import type { RequestSummary, WorkflowDefinition } from "../types";
import { StatusBadge, UrgencyBadge } from "../components/StatusBadge";
import { EmptyState } from "../components/EmptyState";

export function ExecutionHistoryPage({ workflows }: { workflows: WorkflowDefinition[] }) {
  const navigate = useNavigate();
  const [rows, setRows] = useState<RequestSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [workflowId, setWorkflowId] = useState("all");
  const [delayedOnly, setDelayedOnly] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listRequests({
        status,
        workflow_id: workflowId,
        delayed_only: delayedOnly,
        search: search.trim() || undefined,
      });
      setRows(res.requests);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch history");
    } finally {
      setLoading(false);
    }
  }, [status, workflowId, delayedOnly, search]);

  useEffect(() => {
    const t = setTimeout(load, 150);
    return () => clearTimeout(t);
  }, [load]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Execution History</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Complete audit ledger of live and seeded historical workflow runs across all configured workflows.
          </p>
        </div>
        <a
          href={api.requestsExportUrl({ workflow_id: workflowId, status })}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex w-fit items-center gap-1.5 rounded-xl border border-border bg-card px-3.5 py-2 text-xs font-semibold text-foreground hover:bg-muted"
        >
          <Download className="h-3.5 w-3.5" />
          Export CSV
        </a>
      </div>

      {/* Filters */}
      <div className="rounded-2xl border border-border bg-card p-4 shadow-sm flex flex-col md:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            aria-label="Search execution history"
            placeholder="Search by ID, item, vendor, requester, or department..."
            className="w-full rounded-xl border border-border bg-background pl-9 pr-3 py-2 text-sm text-foreground placeholder:text-muted-foreground/70 focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
          />
        </div>

        <select
          value={workflowId}
          onChange={(e) => setWorkflowId(e.target.value)}
          aria-label="Filter by workflow"
          className="rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
        >
          <option value="all">All Workflows</option>
          {workflows.map((wf) => (
            <option key={wf.id} value={wf.id}>
              {wf.name}
            </option>
          ))}
        </select>

        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          aria-label="Filter by status"
          className="rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
        >
          <option value="all">All Statuses</option>
          <option value="delayed">Delayed</option>
          <option value="waiting_for_human">Waiting for Human</option>
          <option value="completed">Completed</option>
          <option value="rejected">Rejected</option>
          <option value="needs_info">Needs Info</option>
        </select>

        <label className="inline-flex items-center gap-2 rounded-xl border border-border bg-background px-3 py-2 text-xs font-medium text-foreground cursor-pointer select-none whitespace-nowrap">
          <input
            type="checkbox"
            checked={delayedOnly}
            onChange={(e) => setDelayedOnly(e.target.checked)}
            className="rounded border-border accent-primary"
          />
          Delayed only
        </label>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-status-delayed/30 bg-status-delayed-bg px-4 py-2.5 text-xs text-status-delayed">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-2 animate-pulse">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="h-14 rounded-xl bg-muted" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <EmptyState
          icon={<HistoryIcon className="h-5 w-5" />}
          title="No matching workflow runs"
          description="Try clearing your search or status filter."
        />
      ) : (
        <>
          {/* Desktop Table */}
          <div className="hidden md:block rounded-2xl border border-border bg-card overflow-hidden shadow-sm">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-muted/60 text-muted-foreground border-b border-border uppercase tracking-wider text-[11px]">
                  <tr>
                    <th className="px-4 py-3 font-medium">Request</th>
                    <th className="px-4 py-3 font-medium">Workflow</th>
                    <th className="px-4 py-3 font-medium">Department</th>
                    <th className="px-4 py-3 font-medium">Amount</th>
                    <th className="px-4 py-3 font-medium">Urgency</th>
                    <th className="px-4 py-3 font-medium">Status</th>
                    <th className="px-4 py-3 font-medium">Cycle</th>
                    <th className="px-4 py-3 font-medium">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {rows.map((r) => (
                    <tr
                      key={r.id}
                      onClick={() => navigate(`/requests/${r.id}`)}
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          navigate(`/requests/${r.id}`);
                        }
                      }}
                      className="hover:bg-muted/40 transition-colors cursor-pointer focus-visible:outline-none focus-visible:bg-accent"
                    >
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-semibold text-primary">{r.id}</span>
                          {r.is_demo && (
                            <span className="rounded bg-accent px-1.5 py-0.5 text-[10px] font-semibold text-primary">
                              DEMO
                            </span>
                          )}
                        </div>
                        <p className="font-medium text-foreground mt-0.5 truncate max-w-xs">
                          {r.item || r.raw_text}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-muted-foreground whitespace-nowrap">{r.workflow_name}</td>
                      <td className="px-4 py-3 text-foreground whitespace-nowrap">{r.department || "—"}</td>
                      <td className="px-4 py-3 font-semibold text-foreground tabular-nums whitespace-nowrap">
                        {formatCurrency(r.amount)}
                      </td>
                      <td className="px-4 py-3">
                        <UrgencyBadge urgency={r.urgency} />
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-1.5">
                          <StatusBadge status={r.status} compact />
                          {(r.breach_count || 0) > 0 && (
                            <span
                              title={`${r.breach_count} SLA breach(es)`}
                              className="inline-flex items-center gap-0.5 text-[10px] font-semibold text-status-delayed"
                            >
                              <AlertTriangle className="h-3 w-3" />
                              {r.breach_count}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3 font-mono text-muted-foreground tabular-nums whitespace-nowrap">
                        {formatDuration(r.total_hours)}
                      </td>
                      <td className="px-4 py-3 text-muted-foreground whitespace-nowrap">
                        {formatDateTime(r.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Mobile Card List */}
          <div className="md:hidden space-y-3">
            {rows.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => navigate(`/requests/${r.id}`)}
                className="w-full rounded-2xl border border-border bg-card p-4 text-left shadow-sm space-y-2 cursor-pointer"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-primary">{r.id}</span>
                  <StatusBadge status={r.status} compact />
                </div>
                <p className="text-sm font-semibold text-foreground">{r.item || r.workflow_name}</p>
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                  <span>
                    {r.department || "—"} · {r.workflow_name}
                  </span>
                  <span className="font-semibold text-foreground tabular-nums">{formatCurrency(r.amount)}</span>
                </div>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
