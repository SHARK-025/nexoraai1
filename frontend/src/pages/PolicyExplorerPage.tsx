import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { BookOpen, Code2, Loader2, Search, ShieldCheck } from "lucide-react";
import { api, formatCurrency } from "../api";
import type { PolicyDocument, PolicySearchResult, WorkflowDefinition } from "../types";
import { SeverityBadge, StatusBadge } from "../components/StatusBadge";

export function PolicyExplorerPage({ workflows }: { workflows: WorkflowDefinition[] }) {
  const navigate = useNavigate();
  const [policies, setPolicies] = useState<PolicyDocument[]>([]);
  const [approvedVendors, setApprovedVendors] = useState<string[]>([]);
  const [retrievalMode, setRetrievalMode] = useState("keyword_tfidf");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [ragResults, setRagResults] = useState<PolicySearchResult[] | null>(null);
  const [wfFilter, setWfFilter] = useState("all");
  const [catFilter, setCatFilter] = useState("all");
  const [viewMode, setViewMode] = useState<"policies" | "configs">("policies");
  const [expandedPolicy, setExpandedPolicy] = useState<string | null>(null);
  const [triggeredReqs, setTriggeredReqs] = useState<
    Record<string, Array<{ id: string; item: string | null; department: string | null; amount: number | null; status: string; clause_id: string }>>
  >({});

  const toggleTriggered = async (policyId: string) => {
    if (expandedPolicy === policyId) {
      setExpandedPolicy(null);
      return;
    }
    setExpandedPolicy(policyId);
    if (!triggeredReqs[policyId]) {
      try {
        const res = await api.getPolicyRequests(policyId);
        setTriggeredReqs((prev) => ({ ...prev, [policyId]: res.requests }));
      } catch {
        // leave empty on failure
      }
    }
  };

  useEffect(() => {
    api
      .listPolicies()
      .then((res) => {
        setPolicies(res.policies);
        setApprovedVendors(res.approved_vendors);
        setRetrievalMode(res.retrieval_mode);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load policies"))
      .finally(() => setLoading(false));
  }, []);

  const handleSearch = async (e: FormEvent) => {
    e.preventDefault();
    if (!query.trim()) {
      setRagResults(null);
      return;
    }
    setSearching(true);
    try {
      const res = await api.searchPolicies(query.trim(), wfFilter);
      setRagResults(res.results);
    } catch (err) {
      setError(err instanceof Error ? err.message : "RAG search failed");
    } finally {
      setSearching(false);
    }
  };

  const categories = Array.from(new Set(policies.map((p) => p.category)));
  const filteredPolicies = policies.filter(
    (p) => (wfFilter === "all" || p.workflows.includes(wfFilter)) && (catFilter === "all" || p.category === catFilter)
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Policy Explorer</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Browse enterprise rules in <span className="font-mono text-xs">/policies</span>, test live RAG retrieval, and inspect zero-code YAML workflow definitions.
          </p>
        </div>

        <div className="inline-flex rounded-xl border border-border bg-card p-1 w-fit">
          <button
            type="button"
            onClick={() => setViewMode("policies")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer ${
              viewMode === "policies" ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <BookOpen className="h-3.5 w-3.5" />
            Policies ({policies.length})
          </button>
          <button
            type="button"
            onClick={() => setViewMode("configs")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer ${
              viewMode === "configs" ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <Code2 className="h-3.5 w-3.5" />
            Workflow YAML ({workflows.length})
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-status-delayed/30 bg-status-delayed-bg px-4 py-2.5 text-xs text-status-delayed">
          {error}
        </div>
      )}

      {viewMode === "policies" ? (
        <>
          {/* Live RAG Search */}
          <form onSubmit={handleSearch} className="rounded-2xl border border-border bg-card p-4 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="rag-search-input" className="text-xs font-semibold text-foreground flex items-center gap-1.5">
                <ShieldCheck className="h-4 w-4 text-primary" />
                Test Policy RAG Retrieval
              </label>
              <span className="font-mono text-[11px] rounded bg-muted px-2 py-0.5 text-muted-foreground">
                mode: {retrievalMode}
              </span>
            </div>

            <div className="flex flex-col sm:flex-row gap-2.5">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                <input
                  id="rag-search-input"
                  type="search"
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    if (!e.target.value.trim()) setRagResults(null);
                  }}
                  placeholder="e.g., laptop over $3000 non-approved vendor urgent"
                  className="w-full rounded-xl border border-border bg-background pl-9 pr-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
                />
              </div>
              <select
                value={wfFilter}
                onChange={(e) => setWfFilter(e.target.value)}
                aria-label="Filter policies by workflow"
                className="rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground"
              >
                <option value="all">All Workflows</option>
                {workflows.map((wf) => (
                  <option key={wf.id} value={wf.id}>
                    {wf.name}
                  </option>
                ))}
              </select>
              <select
                value={catFilter}
                onChange={(e) => setCatFilter(e.target.value)}
                aria-label="Filter policies by category"
                className="rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground"
              >
                <option value="all">All Categories</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat.replace(/_/g, " ")}
                  </option>
                ))}
              </select>
              <button
                type="submit"
                disabled={searching}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:opacity-95 disabled:opacity-50 cursor-pointer"
              >
                {searching ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
                Retrieve Clauses
              </button>
            </div>

            {ragResults && (
              <div className="pt-2 space-y-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  Top {ragResults.length} Retrieved Clauses
                </p>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {ragResults.map((r) => (
                    <div key={r.clause_id} className="rounded-xl border border-primary/25 bg-accent/40 p-3 space-y-1.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-primary">{r.clause_id}</span>
                        <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                          score {r.score.toFixed(2)}
                        </span>
                      </div>
                      <p className="font-semibold text-foreground">{r.title}</p>
                      <p className="text-muted-foreground leading-relaxed">{r.text}</p>
                      <p className="text-primary font-medium">→ {r.action}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </form>

          {/* Approved Vendors Strip */}
          {approvedVendors.length > 0 && (
            <div className="rounded-2xl border border-border bg-card p-4 flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-foreground mr-1">Approved Vendors (POL-002):</span>
              {approvedVendors.map((v) => (
                <span
                  key={v}
                  className="rounded-full bg-status-done-bg text-status-done border border-status-done/20 px-2.5 py-0.5 text-xs font-medium"
                >
                  {v}
                </span>
              ))}
            </div>
          )}

          {loading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 animate-pulse">
              {[1, 2, 3, 4].map((i) => (
                <div key={i} className="h-44 rounded-2xl bg-muted" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {filteredPolicies.map((pol) => (
                <article key={pol.policy_id} className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-primary bg-accent px-2 py-0.5 rounded">
                          {pol.policy_id}
                        </span>
                        <span className="text-[11px] text-muted-foreground">v{pol.version} · {pol.owner}</span>
                      </div>
                      <h2 className="mt-1.5 text-base font-semibold text-foreground">{pol.title}</h2>
                    </div>
                    <div className="flex flex-wrap justify-end gap-1">
                      {pol.workflows.map((wf) => (
                        <span key={wf} className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                          {wf}
                        </span>
                      ))}
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">{pol.summary}</p>
                  <div className="space-y-2 pt-1">
                    {pol.clauses.map((c) => (
                      <div key={c.clause_id} className="rounded-xl border border-border bg-background p-3 space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[11px] font-semibold text-foreground">{c.clause_id} · {c.title}</span>
                          <SeverityBadge severity={c.severity} />
                        </div>
                        <p className="text-xs text-muted-foreground leading-relaxed">{c.text}</p>
                        <p className="text-[11px] font-medium text-primary">Action: {c.action}</p>
                      </div>
                    ))}
                  </div>
                  <div className="pt-2 border-t border-border/70 flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[11px] text-muted-foreground tabular-nums">
                      Triggered on <strong className="text-foreground">{pol.triggered_request_count ?? 0}</strong> requests
                    </span>
                    <button
                      type="button"
                      onClick={() => toggleTriggered(pol.policy_id)}
                      className="rounded-lg border border-border bg-background px-2.5 py-1 text-xs font-medium text-foreground hover:bg-accent cursor-pointer"
                    >
                      {expandedPolicy === pol.policy_id ? "Hide Triggered Requests" : "View Triggered Requests"}
                    </button>
                  </div>
                  {expandedPolicy === pol.policy_id && (
                    <div className="rounded-xl border border-border bg-muted/40 p-3 space-y-1.5 text-xs">
                      {(triggeredReqs[pol.policy_id] || []).length === 0 ? (
                        <p className="text-muted-foreground">No requests have triggered this policy yet.</p>
                      ) : (
                        (triggeredReqs[pol.policy_id] || []).slice(0, 6).map((tr) => (
                          <button
                            key={`${pol.policy_id}-${tr.id}-${tr.clause_id}`}
                            type="button"
                            onClick={() => navigate(`/requests/${tr.id}`)}
                            className="w-full flex items-center justify-between gap-2 rounded-lg bg-card border border-border px-2.5 py-1.5 text-left hover:border-primary/40 cursor-pointer"
                          >
                            <div className="min-w-0 truncate">
                              <span className="font-mono font-semibold text-primary mr-2">{tr.id}</span>
                              <span className="text-foreground">{tr.item || tr.department}</span>
                            </div>
                            <div className="flex items-center gap-2 shrink-0">
                              <span className="font-semibold tabular-nums">{formatCurrency(tr.amount)}</span>
                              <StatusBadge status={tr.status} compact />
                            </div>
                          </button>
                        ))
                      )}
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {workflows.map((wf) => (
            <div key={wf.id} className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-foreground">{wf.name}</h2>
                  <p className="text-xs text-muted-foreground font-mono">workflows/{wf.source_file}</p>
                </div>
                <span className="rounded-full bg-accent text-primary px-2.5 py-0.5 text-xs font-semibold">
                  {wf.steps.length} steps
                </span>
              </div>
              <pre className="max-h-96 overflow-auto rounded-xl border border-border bg-background p-3.5 text-[11px] font-mono text-foreground leading-relaxed">
                {wf.raw_yaml}
              </pre>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
