import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  FileCheck2,
  HelpCircle,
  Loader2,
  Mail,
  Play,
  Search,
  ShieldCheck,
  Sparkles,
  Terminal,
  Users,
  XCircle,
} from "lucide-react";
import { useAppContext } from "../contexts/AppContext";

const API = ((import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "")) || "/api";

async function kitFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let msg = `API error (${res.status})`;
    try {
      const b = await res.json();
      msg = b.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

const inr = (v: number | null | undefined) =>
  v == null ? "—" : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(v);

interface KitCheck {
  policy_id: string;
  policy_title: string;
  status: string;
  relevant_data: string;
  explanation: string;
}

interface KitApproval {
  approver_id: string;
  approver_name: string;
  approver_role: string;
  original_name: string;
  gate?: string;
  status: string;
  notes: string[];
}

interface KitAnalysis {
  employee: { id: string; name: string; department: string; role: string };
  budget: { department: string; allocated_inr: number; spent_inr: number; remaining_inr: number };
  parsed: {
    intent: string;
    amount_inr: number | null;
    amount_note: string | null;
    vendor: { id: string; name: string; status: string; note: string } | null;
    quotes_provided: number;
    is_urgent: boolean;
    ai_source: string;
    ai_summary?: string;
    related_request_id?: string | null;
  };
  checks: KitCheck[];
  approval_chain: KitApproval[];
  splitting_matches: Array<{ request_id: string; subject: string; amount_inr: number; days_apart: number }>;
  combined_amount_inr: number | null;
  flags: string[];
  recommended_status: string;
}

interface KitInboxItem {
  id: string;
  received_at: string;
  from: string;
  from_id: string;
  subject: string;
  body: string;
  department: string;
  employee_role: string;
  status: string;
  po_issued: boolean;
  decision_by: string | null;
  decision_reason: string | null;
  analyzed: boolean;
  analysis: KitAnalysis | null;
}

interface KitAnalytics {
  total_cases: number;
  total_rows: number;
  summary: {
    median_internal_wait_hours: number;
    avg_internal_wait_hours: number;
    median_vendor_wait_hours: number;
    avg_vendor_wait_hours: number;
    approval_sla_compliance_pct: number;
    top_internal_bottleneck: { step: string; median_wait_hours: number; sla_breach_pct: number } | null;
    vendor_delivery: { step: string; median_wait_hours: number } | null;
  };
  steps: Array<{
    step: string;
    is_vendor: boolean;
    delay_type: string;
    count: number;
    median_wait_hours: number;
    avg_wait_hours: number;
    median_proc_hours: number;
    sla_breach_pct: number;
  }>;
  monthly_trends: Array<{
    month: string;
    cases: number;
    avg_internal_wait_hours: number;
    avg_vendor_wait_hours: number;
  }>;
}

export function HackathonInboxPage() {
  const { toast } = useAppContext();
  const [tab, setTab] = useState<"inbox" | "analytics" | "org" | "tools">("inbox");
  const [items, setItems] = useState<KitInboxItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>("R001");
  const [search, setSearch] = useState("");
  const [flagFilter, setFlagFilter] = useState("all");
  const [deptFilter, setDeptFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [approverId, setApproverId] = useState("E05");
  const [approverName, setApproverName] = useState("Ms Fernandes");
  const [reason, setReason] = useState("");

  const [analytics, setAnalytics] = useState<KitAnalytics | null>(null);
  const [orgData, setOrgData] = useState<{
    company: { company: string; employees: number };
    employees: Array<{ id: string; name: string; department: string; role: string; reports_to: string | null; on_leave_from: string | null; on_leave_to: string | null; delegate: string | null }>;
    budgets: Array<{ department: string; allocated_inr: number; spent_inr: number; remaining_inr: number }>;
    vendors: Array<{ id: string; name: string; category: string; status: string; note: string }>;
  } | null>(null);
  const [policies, setPolicies] = useState<Array<{ id: string; display_id: string; title: string; rules: string[] }>>([]);
  const [toolsLog, setToolsLog] = useState<Array<Record<string, unknown>>>([]);

  const loadInbox = useCallback(async () => {
    setLoading(true);
    try {
      const sp = new URLSearchParams();
      if (search.trim()) sp.set("search", search.trim());
      if (flagFilter !== "all") sp.set("flag", flagFilter);
      if (deptFilter !== "all") sp.set("department", deptFilter);
      const res = await kitFetch<{ items: KitInboxItem[] }>(`/kit/inbox?${sp.toString()}`);
      setItems(res.items);
      if (res.items.length > 0 && !res.items.some((i) => i.id === selectedId)) {
        setSelectedId(res.items[0].id);
      }
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to load Hackathon Inbox", "error");
    } finally {
      setLoading(false);
    }
  }, [search, flagFilter, deptFilter, selectedId, toast]);

  useEffect(() => {
    loadInbox();
  }, [loadInbox]);

  useEffect(() => {
    if (tab === "analytics" && !analytics) {
      kitFetch<KitAnalytics>("/kit/analytics").then(setAnalytics).catch(() => {});
    } else if (tab === "org" && !orgData) {
      kitFetch<typeof orgData>("/kit/org").then(setOrgData).catch(() => {});
      kitFetch<{ policies: typeof policies }>("/kit/policies").then((r) => setPolicies(r.policies)).catch(() => {});
    } else if (tab === "tools") {
      kitFetch<{ entries: Array<Record<string, unknown>> }>("/kit/tools/log").then((r) => setToolsLog(r.entries)).catch(() => {});
    }
  }, [tab, analytics, orgData]);

  // Also fetch employees once so approver picker uses exact employees.csv
  useEffect(() => {
    kitFetch<typeof orgData>("/kit/org").then(setOrgData).catch(() => {});
  }, []);

  const selected = items.find((i) => i.id === selectedId) || items[0] || null;

  const analyzeOne = async (rid: string, useGroq = true) => {
    setBusy(true);
    try {
      await kitFetch(`/kit/inbox/${rid}/analyze?use_groq=${useGroq}`, { method: "POST" });
      toast(`Analyzed ${rid} against P01–P10 (${useGroq ? "Groq + Deterministic" : "Deterministic"}).`, "success");
      await loadInbox();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Analysis failed", "error");
    } finally {
      setBusy(false);
    }
  };

  const analyzeAll = async () => {
    setBusy(true);
    try {
      const res = await kitFetch<{ analyzed_count: number }>("/kit/inbox/analyze-all", { method: "POST" });
      toast(`Batch analyzed ${res.analyzed_count} requests! Zero auto-approvals applied.`, "success");
      await loadInbox();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Batch analysis failed", "error");
    } finally {
      setBusy(false);
    }
  };

  const takeDecision = async (action: "approve" | "reject" | "request_info" | "issue_po") => {
    if (!selected) return;
    setBusy(true);
    try {
      await kitFetch(`/kit/inbox/${selected.id}/decision`, {
        method: "POST",
        body: JSON.stringify({ action, approver_id: approverId, approver_name: approverName, reason: reason.trim() }),
      });
      toast(`${selected.id}: ${action.replace("_", " ")} recorded in SQLite & tools_log.jsonl.`, "success");
      setReason("");
      await loadInbox();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Decision blocked", "error");
    } finally {
      setBusy(false);
    }
  };

  const checkTone = (st: string) => {
    if (st === "FAIL" || st === "BLOCKED") return "border-status-delayed/40 bg-status-delayed-bg/40 text-status-delayed";
    if (st === "FLAG") return "border-status-waiting/40 bg-status-waiting-bg/40 text-status-waiting";
    if (st === "PASS") return "border-status-done/35 bg-status-done-bg/35 text-status-done";
    return "border-border bg-muted/50 text-foreground";
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">
              Meridian Components — Hackathon Kit
            </h1>
            <span className="rounded-full bg-cyan/15 border border-cyan/35 px-2.5 py-0.5 text-[11px] font-semibold text-foreground">
              ps2_mock_company
            </span>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Source-of-truth integration: 31 imported requests (R001–R031), policies P01–P10, 18 employees with leave/delegates, 10 vendors, and 300 real historical cases.
          </p>
        </div>

        <button
          type="button"
          onClick={analyzeAll}
          disabled={busy}
          className="inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground shadow-sm hover:opacity-95 disabled:opacity-50 cursor-pointer w-fit"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
          Analyze All (31)
        </button>
      </div>

      {/* Tabs */}
      <div className="inline-flex flex-wrap rounded-xl border border-border bg-card p-1 gap-1">
        {[
          { id: "inbox", label: "Request Inbox (31)", Icon: Mail },
          { id: "analytics", label: "Past Cases Mining (300)", Icon: ShieldCheck },
          { id: "org", label: "Org Data & P01–P10", Icon: Building2 },
          { id: "tools", label: "tools_log.jsonl", Icon: Terminal },
        ].map(({ id, label, Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id as typeof tab)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer transition-colors ${
              tab === id ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {label}
          </button>
        ))}
      </div>

      {/* TAB 1: 31 IMPORTED REQUESTS */}
      {tab === "inbox" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 rounded-2xl border border-border bg-card p-3.5 shadow-sm">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search R001, Apex, laptop, Rohan..."
                className="w-full rounded-xl border border-border bg-background pl-9 pr-3 py-2 text-xs text-foreground"
              />
            </div>
            <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)} className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground">
              <option value="all">All Departments</option>
              {["Engineering", "IT", "Finance", "Procurement", "HR", "Operations", "Admin"].map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
            <select value={flagFilter} onChange={(e) => setFlagFilter(e.target.value)} className="rounded-xl border border-border bg-background px-3 py-2 text-xs text-foreground">
              <option value="all">All Flags / Scenarios</option>
              <option value="blacklisted_vendor">Blacklisted Vendor (R005, R028)</option>
              <option value="purchase_splitting">Purchase Splitting (R009, R010)</option>
              <option value="pending_onboarding_incomplete">Pending Vendor Docs (R004)</option>
              <option value="security_review_required">IT Security Review (R011)</option>
              <option value="budget_exceeded">Budget Exceeded (R006, R017)</option>
              <option value="leave_delegation">Leave / Delegation (R007, R008, R017)</option>
              <option value="segregation_of_duties">Segregation of Duties (R007)</option>
              <option value="policy_question">Policy Question (R014)</option>
              <option value="follow_up">Follow-up (R031)</option>
            </select>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Request List */}
            <div className="lg:col-span-5 rounded-2xl border border-border bg-card overflow-hidden shadow-sm max-h-[680px] overflow-y-auto divide-y divide-border">
              {loading ? (
                <div className="p-6 text-xs text-muted-foreground">Loading 31 imported requests…</div>
              ) : items.length === 0 ? (
                <div className="p-6 text-xs text-muted-foreground">No requests match your filter.</div>
              ) : (
                items.map((item) => {
                  const active = selected?.id === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelectedId(item.id)}
                      className={`w-full p-3.5 text-left transition-colors cursor-pointer ${
                        active ? "bg-accent border-l-4 border-primary" : "hover:bg-muted/35"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-bold text-primary">{item.id}</span>
                        <span className="text-[10px] font-semibold uppercase rounded-full px-2 py-0.5 bg-muted text-foreground">
                          {item.status.replace(/_/g, " ")}
                        </span>
                      </div>
                      <p className="text-xs font-semibold text-foreground mt-1 truncate">{item.subject}</p>
                      <p className="text-[11px] text-muted-foreground mt-0.5">
                        {item.from} ({item.from_id}) · {item.department}
                      </p>
                      {item.analysis?.flags && item.analysis.flags.length > 0 && (
                        <div className="flex flex-wrap gap-1 mt-1.5">
                          {item.analysis.flags.slice(0, 3).map((f) => (
                            <span
                              key={f}
                              className="rounded px-1.5 py-0.5 text-[9px] font-semibold bg-status-waiting-bg text-status-waiting"
                            >
                              {f.replace(/_/g, " ")}
                            </span>
                          ))}
                        </div>
                      )}
                    </button>
                  );
                })
              )}
            </div>

            {/* Decision Trace Inspector */}
            <div className="lg:col-span-7 space-y-4">
              {selected ? (
                <div className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-sm font-bold text-primary">{selected.id}</span>
                        <span className="rounded-full bg-muted px-2.5 py-0.5 text-[11px] font-semibold uppercase text-foreground">
                          {selected.status.replace(/_/g, " ")}
                        </span>
                        {selected.po_issued && (
                          <span className="rounded-full bg-status-done-bg text-status-done px-2.5 py-0.5 text-[11px] font-semibold">
                            Mock PO Issued
                          </span>
                        )}
                      </div>
                      <h2 className="text-lg font-semibold text-foreground mt-1">{selected.subject}</h2>
                      <p className="text-xs text-muted-foreground">
                        From <strong>{selected.from}</strong> ({selected.from_id} · {selected.employee_role}, {selected.department}) · {selected.received_at}
                      </p>
                    </div>

                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => analyzeOne(selected.id, true)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-foreground px-3.5 py-2 text-xs font-semibold text-background hover:opacity-90 disabled:opacity-50 cursor-pointer"
                    >
                      <Sparkles className="h-3.5 w-3.5 text-cyan" />
                      {selected.analyzed ? "Re-Analyze (Groq)" : "Analyze (Groq + P01–P10)"}
                    </button>
                  </div>

                  <blockquote className="rounded-xl border border-border bg-background p-3.5 text-xs text-foreground leading-relaxed">
                    {selected.body}
                  </blockquote>

                  {selected.analysis ? (
                    <>
                      {/* Extracted Summary */}
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                        <div className="rounded-xl bg-muted/40 border border-border p-2.5">
                          <span className="text-[10px] text-muted-foreground block">Intent</span>
                          <strong className="text-foreground capitalize">{selected.analysis.parsed.intent.replace(/_/g, " ")}</strong>
                        </div>
                        <div className="rounded-xl bg-muted/40 border border-border p-2.5">
                          <span className="text-[10px] text-muted-foreground block">Amount (INR)</span>
                          <strong className="text-foreground tabular-nums">{inr(selected.analysis.parsed.amount_inr)}</strong>
                        </div>
                        <div className="rounded-xl bg-muted/40 border border-border p-2.5">
                          <span className="text-[10px] text-muted-foreground block">Vendor</span>
                          <strong className="text-foreground truncate block">
                            {selected.analysis.parsed.vendor?.name || "Unspecified"}
                          </strong>
                        </div>
                        <div className="rounded-xl bg-muted/40 border border-border p-2.5">
                          <span className="text-[10px] text-muted-foreground block">Dept Q4 Remaining</span>
                          <strong className="text-foreground tabular-nums">{inr(selected.analysis.budget.remaining_inr)}</strong>
                        </div>
                      </div>

                      {selected.analysis.parsed.ai_summary && (
                        <div className="rounded-xl border border-primary/20 bg-accent/50 p-3 text-xs flex items-start gap-2">
                          <Sparkles className="h-4 w-4 text-primary shrink-0 mt-0.5" />
                          <div>
                            <span className="font-mono text-[10px] text-primary uppercase font-semibold">
                              Source: {selected.analysis.parsed.ai_source}
                            </span>
                            <p className="text-foreground mt-0.5">{selected.analysis.parsed.ai_summary}</p>
                          </div>
                        </div>
                      )}

                      {/* Splitting Alert */}
                      {selected.analysis.splitting_matches.length > 0 && (
                        <div className="rounded-xl border border-status-waiting/40 bg-status-waiting-bg/45 p-3 text-xs space-y-1">
                          <p className="font-semibold text-foreground flex items-center gap-1.5">
                            <AlertTriangle className="h-4 w-4 text-status-waiting" />
                            P-05 Purchase Splitting Detected — 7-day Combined: {inr(selected.analysis.combined_amount_inr)}
                          </p>
                          {selected.analysis.splitting_matches.map((m) => (
                            <p key={m.request_id} className="text-foreground/90">
                              Linked: <button type="button" onClick={() => setSelectedId(m.request_id)} className="font-mono font-semibold text-primary underline cursor-pointer">{m.request_id}</button> ({m.subject}, {inr(m.amount_inr)}, {m.days_apart}d apart)
                            </p>
                          ))}
                        </div>
                      )}

                      {/* Approval Chain with Leave & SoD */}
                      {selected.analysis.approval_chain.length > 0 && (
                        <div className="space-y-2">
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                            Required Human Approval Chain (P-01 / P-07 / P-08)
                          </h3>
                          <div className="space-y-1.5">
                            {selected.analysis.approval_chain.map((a, idx) => (
                              <div key={idx} className="rounded-xl border border-border bg-background p-2.5 text-xs space-y-1">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <span className="font-semibold text-foreground">
                                    {idx + 1}. {a.gate || "Approval"} → {a.approver_name} ({a.approver_id})
                                  </span>
                                  <span className="font-mono text-[10px] rounded bg-muted px-1.5 py-0.5 text-muted-foreground">
                                    {a.status}
                                  </span>
                                </div>
                                {a.notes.map((n, ni) => (
                                  <p key={ni} className="text-[11px] text-status-waiting font-medium">{n}</p>
                                ))}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* P01-P10 Checks Table */}
                      <div className="space-y-2">
                        <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                          Deterministic Policy Decisions (P-01 to P-10)
                        </h3>
                        <div className="space-y-1.5">
                          {selected.analysis.checks.map((c, idx) => (
                            <div key={idx} className={`rounded-xl border p-2.5 text-xs ${checkTone(c.status)}`}>
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-semibold">{c.policy_id} · {c.policy_title}</span>
                                <span className="font-mono text-[10px] font-bold uppercase">{c.status}</span>
                              </div>
                              <p className="text-[11px] opacity-90 mt-0.5">{c.relevant_data}</p>
                              <p className="text-xs text-foreground mt-1">{c.explanation}</p>
                            </div>
                          ))}
                        </div>
                      </div>

                      {/* Human Authorisation Controls */}
                      <div className="rounded-xl border border-border bg-muted/35 p-3.5 space-y-3">
                        <p className="text-xs font-semibold text-foreground">
                          Human Authorisation Controls (P-09 &amp; mock_tools.py guardrail)
                        </p>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          <select
                            value={approverId}
                            onChange={(e) => {
                              const emp = orgData?.employees.find((x) => x.id === e.target.value);
                              setApproverId(e.target.value);
                              if (emp) setApproverName(emp.name);
                            }}
                            aria-label="Acting human approver"
                            className="rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground"
                          >
                            {(orgData?.employees || []).map((e) => (
                              <option key={e.id} value={e.id}>
                                {e.id} — {e.name} ({e.role})
                              </option>
                            ))}
                          </select>
                          <input
                            type="text"
                            value={reason}
                            onChange={(e) => setReason(e.target.value)}
                            placeholder="Reason / question (required for reject & info)"
                            className="rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground"
                          />
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <button type="button" disabled={busy} onClick={() => takeDecision("approve")} className="inline-flex items-center gap-1 rounded-xl bg-status-done px-3 py-2 text-xs font-semibold text-primary-foreground cursor-pointer disabled:opacity-50">
                            <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                          </button>
                          <button type="button" disabled={busy} onClick={() => takeDecision("reject")} className="inline-flex items-center gap-1 rounded-xl bg-status-rejected px-3 py-2 text-xs font-semibold text-primary-foreground cursor-pointer disabled:opacity-50">
                            <XCircle className="h-3.5 w-3.5" /> Reject
                          </button>
                          <button type="button" disabled={busy} onClick={() => takeDecision("request_info")} className="inline-flex items-center gap-1 rounded-xl border border-border bg-card px-3 py-2 text-xs font-medium text-foreground cursor-pointer disabled:opacity-50">
                            <HelpCircle className="h-3.5 w-3.5 text-primary" /> Ask Info
                          </button>
                          <button type="button" disabled={busy} onClick={() => takeDecision("issue_po")} className="inline-flex items-center gap-1 rounded-xl bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground cursor-pointer disabled:opacity-50">
                            <FileCheck2 className="h-3.5 w-3.5" /> Release Mock PO
                          </button>
                        </div>
                        {selected.decision_by && (
                          <p className="text-[11px] text-muted-foreground">
                            Last recorded decision: <strong className="text-foreground">{selected.decision_by}</strong> — “{selected.decision_reason}”
                          </p>
                        )}
                      </div>
                    </>
                  ) : (
                    <div className="rounded-xl border border-dashed border-border p-6 text-center text-xs text-muted-foreground">
                      This imported request has not been analyzed yet. Click <strong>Analyze (Groq + P01–P10)</strong> or <strong>Analyze All (31)</strong> above.
                    </div>
                  )}
                </div>
              ) : null}
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: REAL HISTORICAL PROCESS MINING (300 CASES) */}
      {tab === "analytics" && (
        <div className="space-y-5">
          {!analytics ? (
            <div className="h-64 rounded-2xl bg-muted animate-pulse" />
          ) : (
            <>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
                <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
                  <p className="text-xs text-muted-foreground">Historical Cases</p>
                  <p className="text-2xl font-bold text-foreground mt-1 tabular-nums">{analytics.total_cases}</p>
                  <p className="text-[11px] text-muted-foreground">{analytics.total_rows} step rows in past_cases.csv</p>
                </div>
                <div className="rounded-2xl border border-status-delayed/35 bg-status-delayed-bg/30 p-4 shadow-sm">
                  <p className="text-xs text-status-delayed font-medium">Top Internal Bottleneck</p>
                  <p className="text-lg font-bold text-foreground mt-1">{analytics.summary.top_internal_bottleneck?.step}</p>
                  <p className="text-[11px] text-status-delayed font-semibold tabular-nums">
                    {analytics.summary.top_internal_bottleneck?.median_wait_hours}h median wait
                  </p>
                </div>
                <div className="rounded-2xl border border-cyan/40 bg-cyan/10 p-4 shadow-sm">
                  <p className="text-xs text-foreground font-medium">External Vendor Delivery</p>
                  <p className="text-2xl font-bold text-foreground mt-1 tabular-nums">
                    {analytics.summary.vendor_delivery?.median_wait_hours ?? 0}h
                  </p>
                  <p className="text-[11px] text-muted-foreground">Separate from internal approvals</p>
                </div>
                <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
                  <p className="text-xs text-muted-foreground">Approval SLA (≤48h / P-06)</p>
                  <p className="text-2xl font-bold text-foreground mt-1 tabular-nums">
                    {analytics.summary.approval_sla_compliance_pct}%
                  </p>
                  <p className="text-[11px] text-muted-foreground">Internal approval steps only</p>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-2">
                  <h2 className="text-sm font-semibold text-foreground">
                    Median Waiting Time per Step (Internal vs External Vendor)
                  </h2>
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.steps} margin={{ bottom: 28 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                        <XAxis dataKey="step" tick={{ fill: "var(--muted-foreground)", fontSize: 10 }} angle={-20} textAnchor="end" height={54} />
                        <YAxis tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} unit="h" />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "var(--card)",
                            borderColor: "var(--border)",
                            borderRadius: "10px",
                            color: "var(--foreground)",
                            fontSize: "12px",
                          }}
                        />
                        <Bar dataKey="median_wait_hours" name="Median Wait (h)" radius={[6, 6, 0, 0]}>
                          {analytics.steps.map((s) => (
                            <Cell key={s.step} fill={s.is_vendor ? "var(--cyan)" : "var(--primary)"} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </section>

                <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-2">
                  <h2 className="text-sm font-semibold text-foreground">
                    Monthly Wait Trend: Internal Approvals vs Vendor Delivery
                  </h2>
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={analytics.monthly_trends}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                        <XAxis dataKey="month" tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} />
                        <YAxis tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} unit="h" />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "var(--card)",
                            borderColor: "var(--border)",
                            borderRadius: "10px",
                            color: "var(--foreground)",
                            fontSize: "12px",
                          }}
                        />
                        <Legend />
                        <Line type="monotone" dataKey="avg_internal_wait_hours" name="Internal Wait (h)" stroke="var(--primary)" strokeWidth={2.5} />
                        <Line type="monotone" dataKey="avg_vendor_wait_hours" name="Vendor Delivery (h)" stroke="var(--cyan)" strokeWidth={2.5} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </section>
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 3: SOURCE-OF-TRUTH ORG DATA & POLICIES */}
      {tab === "org" && orgData && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
              <h2 className="text-sm font-semibold text-foreground flex items-center gap-2">
                <Users className="h-4 w-4 text-primary" />
                employees.csv ({orgData.employees.length})
              </h2>
              <div className="overflow-x-auto max-h-80">
                <table className="w-full text-left text-xs">
                  <thead className="bg-muted/40 text-[10px] uppercase text-muted-foreground sticky top-0">
                    <tr><th className="px-2 py-2">ID</th><th className="px-2 py-2">Name</th><th className="px-2 py-2">Dept / Role</th><th className="px-2 py-2">Leave / Delegate</th></tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {orgData.employees.map((e) => (
                      <tr key={e.id}>
                        <td className="px-2 py-1.5 font-mono font-semibold text-primary">{e.id}</td>
                        <td className="px-2 py-1.5 font-medium">{e.name}</td>
                        <td className="px-2 py-1.5 text-muted-foreground">{e.department} · {e.role}</td>
                        <td className="px-2 py-1.5 text-[11px]">
                          {e.on_leave_from ? (
                            <span className="text-status-waiting font-medium">
                              Leave {e.on_leave_from}→{e.on_leave_to} {e.delegate ? `(Del: ${e.delegate})` : "(NO DELEGATE)"}
                            </span>
                          ) : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="space-y-5">
              <div className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
                <h2 className="text-sm font-semibold text-foreground">budgets_2026Q4.csv</h2>
                <div className="space-y-2 text-xs">
                  {orgData.budgets.map((b) => (
                    <div key={b.department} className="flex items-center justify-between border-b border-border/60 pb-1.5 tabular-nums">
                      <span className="font-semibold text-foreground">{b.department}</span>
                      <span className="text-muted-foreground">Rem: <strong className="text-foreground">{inr(b.remaining_inr)}</strong> / {inr(b.allocated_inr)}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-2">
                <h2 className="text-sm font-semibold text-foreground">vendors.csv ({orgData.vendors.length})</h2>
                <div className="space-y-1.5 text-xs">
                  {orgData.vendors.map((v) => (
                    <div key={v.id} className="flex items-center justify-between gap-2">
                      <span><strong className="font-mono text-primary mr-1">{v.id}</strong>{v.name}</span>
                      <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                        v.status === "approved" ? "bg-status-done-bg text-status-done" :
                        v.status === "blacklisted" ? "bg-status-delayed-bg text-status-delayed" :
                        "bg-status-waiting-bg text-status-waiting"
                      }`}>{v.status}</span>
                    </div>
                  ))}
                </div>
              </div>
            </section>
          </div>

          <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {policies.map((p) => (
              <div key={p.id} className="rounded-2xl border border-border bg-card p-4 shadow-sm space-y-1.5 text-xs">
                <p className="font-semibold text-foreground"><span className="font-mono text-primary mr-2">{p.display_id}</span>{p.title}</p>
                <ul className="list-disc list-inside text-muted-foreground space-y-0.5">
                  {p.rules.map((r, i) => <li key={i}>{r}</li>)}
                </ul>
              </div>
            ))}
          </section>
        </div>
      )}

      {/* TAB 4: MOCK TOOLS LOG */}
      {tab === "tools" && (
        <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-foreground">tools_log.jsonl (Supplied mock_tools.py contract)</h2>
            <span className="text-xs text-muted-foreground tabular-nums">{toolsLog.length} entries</span>
          </div>
          <pre className="max-h-96 overflow-auto rounded-xl border border-border bg-background p-4 text-[11px] font-mono text-foreground">
            {toolsLog.length === 0 ? "No mock tool events logged yet." : toolsLog.map((e) => JSON.stringify(e)).join("\n")}
          </pre>
        </section>
      )}
    </div>
  );
}
