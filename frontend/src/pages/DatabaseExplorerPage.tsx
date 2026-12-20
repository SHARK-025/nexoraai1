import { useCallback, useEffect, useState } from "react";
import { Database, Play, RefreshCw, ShieldCheck, Table2 } from "lucide-react";
import { useAppContext } from "../contexts/AppContext";

const API = ((import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "")) || "/api";

interface TableMeta {
  name: string;
  row_count: number;
  columns: string[];
}

export function DatabaseExplorerPage() {
  const { toast } = useAppContext();
  const [meta, setMeta] = useState<{
    engine: string;
    db_file: string;
    table_count: number;
    total_rows: number;
    tables: TableMeta[];
  } | null>(null);
  const [selectedTable, setSelectedTable] = useState<string>("requests");
  const [tableData, setTableData] = useState<{
    columns: string[];
    total_rows: number;
    rows: Array<Record<string, unknown>>;
  } | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [loading, setLoading] = useState(true);

  const [sql, setSql] = useState(
    "SELECT id, requester, department, item, amount, status FROM requests ORDER BY created_at DESC LIMIT 15"
  );
  const [queryResult, setQueryResult] = useState<{
    columns: string[];
    row_count: number;
    rows: Array<Record<string, unknown>>;
  } | null>(null);
  const [queryBusy, setQueryBusy] = useState(false);

  const loadTables = useCallback(async () => {
    try {
      const res = await fetch(`${API}/db/tables`);
      if (!res.ok) throw new Error(`API error (${res.status})`);
      const data = await res.json();
      setMeta(data);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to load database tables", "error");
    }
  }, [toast]);

  const loadRows = useCallback(
    async (tbl: string) => {
      if (!tbl) return;
      try {
        const res = await fetch(`${API}/db/tables/${encodeURIComponent(tbl)}?limit=40`);
        if (!res.ok) throw new Error(`API error (${res.status})`);
        const data = await res.json();
        setTableData(data);
      } catch (err) {
        toast(err instanceof Error ? err.message : "Failed to load rows", "error");
      } finally {
        setLoading(false);
      }
    },
    [toast]
  );

  useEffect(() => {
    loadTables();
    loadRows(selectedTable);
  }, [loadTables, loadRows, selectedTable]);

  useEffect(() => {
    if (!autoRefresh) return;
    const id = setInterval(() => {
      loadTables();
      loadRows(selectedTable);
    }, 3000);
    return () => clearInterval(id);
  }, [autoRefresh, loadTables, loadRows, selectedTable]);

  const runSql = async () => {
    setQueryBusy(true);
    try {
      const res = await fetch(`${API}/db/query`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sql }),
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.detail || "SQL error");
      setQueryResult(body);
      toast(`Query returned ${body.row_count} row(s).`, "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "SQL query failed", "error");
    } finally {
      setQueryBusy(false);
    }
  };

  const renderCell = (val: unknown) => {
    if (val === null || val === undefined) return <span className="text-muted-foreground/60 italic">NULL</span>;
    const s = typeof val === "object" ? JSON.stringify(val) : String(val);
    return s.length > 80 ? `${s.slice(0, 80)}…` : s;
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground flex items-center gap-2">
            <Database className="h-6 w-6 text-cyan" />
            Live Database Explorer
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Supabase-style live SQLite Table Editor (<span className="font-mono text-xs">{meta?.db_file || "flowsense.db"}</span>) — watch rows update live as you approve, reject, or submit requests.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-2 rounded-xl border border-border bg-card px-3 py-2 text-xs font-medium text-foreground cursor-pointer">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
              className="accent-primary"
            />
            <span>Live Auto-Refresh (3s)</span>
          </label>
          <button
            type="button"
            onClick={() => {
              loadTables();
              loadRows(selectedTable);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-primary px-3.5 py-2 text-xs font-semibold text-primary-foreground cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh Now
          </button>
        </div>
      </div>

      {/* Summary Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="rounded-2xl border border-border bg-card p-3.5">
          <p className="text-[11px] text-muted-foreground">Database Engine</p>
          <p className="text-sm font-semibold text-foreground mt-1">{meta?.engine || "SQLite 3"}</p>
        </div>
        <div className="rounded-2xl border border-border bg-card p-3.5">
          <p className="text-[11px] text-muted-foreground">Tables</p>
          <p className="text-xl font-bold text-foreground mt-0.5 tabular-nums">{meta?.table_count ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-border bg-card p-3.5">
          <p className="text-[11px] text-muted-foreground">Total Live Rows</p>
          <p className="text-xl font-bold text-cyan mt-0.5 tabular-nums">{meta?.total_rows ?? 0}</p>
        </div>
        <div className="rounded-2xl border border-status-done/30 bg-status-done-bg/40 p-3.5">
          <p className="text-[11px] text-status-done flex items-center gap-1 font-medium">
            <ShieldCheck className="h-3.5 w-3.5" /> Safety Mode
          </p>
          <p className="text-sm font-semibold text-foreground mt-1">Read-Only Inspector</p>
        </div>
      </div>

      {/* Supabase-style Table List + Rows Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <aside className="lg:col-span-3 rounded-2xl border border-border bg-card p-3 space-y-1 max-h-[520px] overflow-y-auto">
          <p className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            SQL Tables
          </p>
          {(meta?.tables || []).map((t) => (
            <button
              key={t.name}
              type="button"
              onClick={() => {
                setLoading(true);
                setSelectedTable(t.name);
              }}
              className={`w-full flex items-center justify-between rounded-xl px-3 py-2 text-xs font-medium cursor-pointer transition-colors ${
                selectedTable === t.name
                  ? "bg-primary text-primary-foreground"
                  : "text-foreground hover:bg-muted"
              }`}
            >
              <span className="inline-flex items-center gap-2 truncate">
                <Table2 className="h-3.5 w-3.5 shrink-0" />
                <span className="font-mono truncate">{t.name}</span>
              </span>
              <span className="font-mono text-[10px] opacity-85 tabular-nums">{t.row_count}</span>
            </button>
          ))}
        </aside>

        <section className="lg:col-span-9 rounded-2xl border border-border bg-card overflow-hidden shadow-sm">
          <div className="px-4 py-3 border-b border-border bg-muted/40 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="font-mono text-sm font-semibold text-primary">{selectedTable}</span>
              <span className="text-xs text-muted-foreground tabular-nums">
                ({tableData?.total_rows ?? 0} total rows · showing latest {tableData?.rows.length ?? 0})
              </span>
            </div>
            {autoRefresh && (
              <span className="inline-flex items-center gap-1.5 text-[11px] text-status-done font-medium">
                <span className="h-2 w-2 rounded-full bg-status-done animate-pulse" />
                Live sync active
              </span>
            )}
          </div>

          {loading ? (
            <div className="p-8 text-xs text-muted-foreground">Loading rows…</div>
          ) : !tableData || tableData.rows.length === 0 ? (
            <div className="p-8 text-xs text-muted-foreground">No rows in this table yet.</div>
          ) : (
            <div className="overflow-x-auto max-h-[460px]">
              <table className="w-full text-left text-[11px]">
                <thead className="bg-muted/50 border-b border-border sticky top-0 text-muted-foreground font-mono">
                  <tr>
                    {tableData.columns.map((c) => (
                      <th key={c} className="px-3 py-2 font-semibold whitespace-nowrap">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border font-mono">
                  {tableData.rows.map((r, i) => (
                    <tr key={i} className="hover:bg-muted/30">
                      {tableData.columns.map((c) => (
                        <td key={c} className="px-3 py-2 whitespace-nowrap max-w-[260px] truncate text-foreground">
                          {renderCell(r[c])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      {/* Live Read-Only SQL Runner */}
      <section className="rounded-2xl border border-border bg-card p-5 space-y-3 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-foreground">SQL Query Editor (Read-Only SELECT)</h2>
          <div className="flex flex-wrap gap-1.5">
            {[
              { label: "Latest Requests", q: "SELECT id, requester, department, item, amount, status FROM requests ORDER BY created_at DESC LIMIT 10" },
              { label: "Purchase Orders", q: "SELECT po_number, vendor, department, amount, status FROM purchase_orders ORDER BY created_at DESC LIMIT 10" },
              { label: "Recent Audit Events", q: "SELECT request_id, event_type, actor, message, timestamp FROM events ORDER BY id DESC LIMIT 10" },
            ].map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={() => setSql(p.q)}
                className="rounded-lg border border-border bg-muted/50 px-2.5 py-1 text-[11px] font-medium text-foreground hover:bg-accent cursor-pointer"
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        <textarea
          rows={3}
          value={sql}
          onChange={(e) => setSql(e.target.value)}
          aria-label="Read-only SQL query editor"
          className="w-full rounded-xl border border-border bg-background p-3 font-mono text-xs text-foreground focus:border-primary focus:outline-none"
        />
        <button
          type="button"
          disabled={queryBusy}
          onClick={runSql}
          className="inline-flex items-center gap-1.5 rounded-xl bg-foreground px-4 py-2 text-xs font-semibold text-background cursor-pointer disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5 fill-current" />
          Run Query
        </button>

        {queryResult && (
          <div className="overflow-x-auto rounded-xl border border-border max-h-72 mt-2">
            <table className="w-full text-left text-[11px] font-mono">
              <thead className="bg-muted/50 border-b border-border text-muted-foreground">
                <tr>
                  {queryResult.columns.map((c) => (
                    <th key={c} className="px-3 py-2 whitespace-nowrap">{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {queryResult.rows.map((r, i) => (
                  <tr key={i} className="hover:bg-muted/25">
                    {queryResult.columns.map((c) => (
                      <td key={c} className="px-3 py-2 whitespace-nowrap text-foreground">{renderCell(r[c])}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
