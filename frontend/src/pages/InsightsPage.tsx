import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Lightbulb,
  Loader2,
  SlidersHorizontal,
  Sparkles,
  TrendingUp,
  Wand2,
} from "lucide-react";
import { api, formatCurrency, formatDuration } from "../api";
import type { BottleneckItem, InsightsData, StepStat, WhatIfResult, WorkflowDefinition } from "../types";
import { ProcessFlowMap } from "../components/ProcessFlowMap";
import { useAppContext } from "../contexts/AppContext";

export function InsightsPage({ workflows }: { workflows: WorkflowDefinition[] }) {
  const { roleActorName, toast } = useAppContext();
  const [workflowId, setWorkflowId] = useState("procurement");
  const [data, setData] = useState<InsightsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedStep, setSelectedStep] = useState<StepStat | null>(null);
  const [applyingStep, setApplyingStep] = useState<string | null>(null);
  const [appliedSteps, setAppliedSteps] = useState<Record<string, string[]>>({});
  const [aiSummary, setAiSummary] = useState<{ summary: string; source: string; live_ai: boolean } | null>(null);
  const [workloads, setWorkloads] = useState<
    Array<{ department: string; assigned: number; pending: number; completed: number; overdue: number; avg_hours: number }>
  >([]);

  // What-If Simulator controls
  const [threshold, setThreshold] = useState(4500);
  const [slaHours, setSlaHours] = useState(24);
  const [escPct, setEscPct] = useState(75);
  const [whatIf, setWhatIf] = useState<WhatIfResult | null>(null);
  const [simLoading, setSimLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getInsights(workflowId);
      setData(res);
      setSelectedStep(res.bottlenecks[0] || null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load insights";
      setError(msg);
      toast(msg, "error");
    } finally {
      setLoading(false);
    }
  }, [workflowId, toast]);

  useEffect(() => {
    load();
    api.getWorkloads().then((r) => setWorkloads(r.departments)).catch(() => {});
    api.getAiSummary().then(setAiSummary).catch(() => {});
  }, [load]);

  const runSim = useCallback(async () => {
    setSimLoading(true);
    try {
      const res = await api.runWhatIf({
        workflow_id: workflowId === "all" ? "procurement" : workflowId,
        finance_threshold: threshold,
        finance_sla_hours: slaHours,
        auto_escalate_pct: escPct / 100,
      });
      setWhatIf(res);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Simulation failed", "error");
    } finally {
      setSimLoading(false);
    }
  }, [workflowId, threshold, slaHours, escPct, toast]);

  useEffect(() => {
    const t = setTimeout(runSim, 180);
    return () => clearTimeout(t);
  }, [runSim]);

  const handleApplySuggestion = async (b: BottleneckItem) => {
    setApplyingStep(b.step_id);
    try {
      const res = await api.applySuggestion({
        workflow_id: workflowId === "all" ? "procurement" : workflowId,
        step_id: b.step_id,
        suggestion_type: b.suggestion.type,
        new_sla_hours: b.step_id === "finance_approval" ? Math.max(slaHours, 16) : b.sla_hours,
        new_threshold: b.step_id === "finance_approval" ? threshold : undefined,
        actor: roleActorName,
      });
      setAppliedSteps((prev) => ({ ...prev, [b.step_id]: res.changes }));
      toast(`Updated workflows/${res.source_file}: ${res.changes.join(", ")}`, "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to update config", "error");
    } finally {
      setApplyingStep(null);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 rounded-2xl bg-muted" />
          ))}
        </div>
        <div className="h-72 rounded-2xl bg-muted" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div role="alert" className="rounded-2xl border border-status-delayed/30 bg-status-delayed-bg p-5 text-sm text-status-delayed">
        {error || "No insights available."}
      </div>
    );
  }

  const chartData = data.step_stats.map((s) => ({
    name: s.name.replace(" Approval", "").replace(" Verification", "").replace(" Review", ""),
    avgHours: Number(s.avg_hours.toFixed(1)),
    slaHours: Number(s.sla_hours.toFixed(1)),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Bottleneck Insights</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Process mining from SQLite event logs, interactive What-If policy simulation, and one-click workflow config updates.
          </p>
        </div>

        <select
          value={workflowId}
          onChange={(e) => setWorkflowId(e.target.value)}
          aria-label="Filter insights by workflow"
          className="rounded-xl border border-border bg-card px-3.5 py-2 text-sm font-medium text-foreground focus:border-primary focus:outline-none w-fit"
        >
          {workflows.map((wf) => (
            <option key={wf.id} value={wf.id}>
              {wf.name}
            </option>
          ))}
          <option value="all">All Workflows</option>
        </select>
      </div>

      {/* AI Operational Summary */}
      {aiSummary && (
        <section className="rounded-2xl border border-primary/25 bg-gradient-to-r from-accent via-card to-cyan/10 p-4 sm:p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground">
              <Sparkles className="h-4 w-4" />
            </div>
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-primary">
                  AI Operational Summary
                </h2>
                <span className="font-mono text-[10px] rounded bg-card border border-border px-1.5 py-0.5 text-muted-foreground">
                  {aiSummary.live_ai ? `Live ${aiSummary.source}` : "Deterministic Summary (Fallback)"}
                </span>
              </div>
              <p className="text-xs sm:text-sm text-foreground leading-relaxed">{aiSummary.summary}</p>
            </div>
          </div>
        </section>
      )}

      {/* 8 Real Operational KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Total Requests</span>
            <Activity className="h-4 w-4 text-primary" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-foreground tabular-nums">{data.kpis.total_requests}</p>
          <p className="mt-1 text-[11px] text-muted-foreground">Calculated from SQLite records</p>
        </div>
        <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Pending Approvals</span>
            <Clock className="h-4 w-4 text-status-waiting" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-foreground tabular-nums">
            {data.kpis.pending_approvals ?? data.kpis.waiting_for_human}
          </p>
          <p className="mt-1 text-[11px] text-muted-foreground">Active HITL workflows</p>
        </div>
        <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Completed Workflows</span>
            <CheckCircle2 className="h-4 w-4 text-status-done" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-foreground tabular-nums">{data.kpis.completed_requests}</p>
          <p className="mt-1 text-[11px] text-status-done font-medium tabular-nums">
            {data.kpis.completion_rate_pct ?? 0}% completion rate
          </p>
        </div>
        <div className="rounded-2xl border border-status-delayed/35 bg-status-delayed-bg/30 p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-status-delayed font-medium">
            <span>Delayed / Rejected</span>
            <AlertTriangle className="h-4 w-4" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-foreground tabular-nums">
            {data.kpis.delayed_requests} <span className="text-sm text-muted-foreground font-normal">/ {data.kpis.rejected_requests}</span>
          </p>
          <p className="mt-1 text-[11px] text-status-delayed font-medium">
            Primary stall: {data.kpis.primary_bottleneck || "None"}
          </p>
        </div>
        <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Active Workflows</span>
            <Activity className="h-4 w-4 text-status-running" />
          </div>
          <p className="mt-2 text-xl font-semibold text-foreground tabular-nums">
            {data.kpis.active_workflows ?? data.kpis.waiting_for_human}
          </p>
        </div>
        <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>SLA Compliance</span>
            <CheckCircle2 className="h-4 w-4 text-status-done" />
          </div>
          <p className="mt-2 text-xl font-semibold text-foreground tabular-nums">{data.kpis.sla_compliance_pct}%</p>
        </div>
        <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Avg Approval Time</span>
            <Clock className="h-4 w-4 text-status-waiting" />
          </div>
          <p className="mt-2 text-xl font-semibold text-foreground tabular-nums">
            {formatDuration(data.kpis.avg_cycle_hours)}
          </p>
        </div>
        <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Bottleneck Steps</span>
            <AlertTriangle className="h-4 w-4 text-status-delayed" />
          </div>
          <p className="mt-2 text-xl font-semibold text-foreground tabular-nums">{data.kpis.bottleneck_count}</p>
        </div>
      </div>

      {/* WHAT-IF SIMULATOR */}
      <section className="rounded-2xl border border-primary/25 bg-card p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent text-primary">
              <SlidersHorizontal className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-foreground">What-If Policy Simulator</h2>
              <p className="text-xs text-muted-foreground">
                Replay historical SQLite requests under a new Finance threshold, SLA, or auto-escalation trigger.
              </p>
            </div>
          </div>
          {simLoading && <Loader2 className="h-4 w-4 animate-spin text-primary" />}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 rounded-xl bg-muted/40 border border-border p-4">
          <label className="space-y-1.5 text-xs">
            <div className="flex justify-between font-medium">
              <span className="text-foreground">Finance Threshold</span>
              <span className="font-mono font-semibold text-primary tabular-nums">
                {formatCurrency(threshold)}
              </span>
            </div>
            <input
              type="range"
              min={1500}
              max={6000}
              step={250}
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
              className="w-full accent-primary cursor-pointer"
            />
            <span className="text-[10px] text-muted-foreground block">Baseline: $3,000</span>
          </label>

          <label className="space-y-1.5 text-xs">
            <div className="flex justify-between font-medium">
              <span className="text-foreground">Finance Target SLA</span>
              <span className="font-mono font-semibold text-primary tabular-nums">{slaHours}h</span>
            </div>
            <input
              type="range"
              min={8}
              max={48}
              step={4}
              value={slaHours}
              onChange={(e) => setSlaHours(Number(e.target.value))}
              className="w-full accent-primary cursor-pointer"
            />
            <span className="text-[10px] text-muted-foreground block">Baseline: 24h</span>
          </label>

          <label className="space-y-1.5 text-xs">
            <div className="flex justify-between font-medium">
              <span className="text-foreground">Auto-Escalate Trigger</span>
              <span className="font-mono font-semibold text-primary tabular-nums">{escPct}% of SLA</span>
            </div>
            <input
              type="range"
              min={50}
              max={100}
              step={5}
              value={escPct}
              onChange={(e) => setEscPct(Number(e.target.value))}
              className="w-full accent-primary cursor-pointer"
            />
            <span className="text-[10px] text-muted-foreground block">Notifies delegate approver</span>
          </label>
        </div>

        {whatIf && whatIf.sample_size > 0 && (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="rounded-xl border border-status-done/25 bg-status-done-bg/40 p-3">
              <p className="text-[11px] text-muted-foreground">Est. Time Saved / Req</p>
              <p className="text-xl font-bold text-status-done tabular-nums">
                -{whatIf.hours_saved_per_request}h
              </p>
              <p className="text-[10px] text-muted-foreground tabular-nums">
                {whatIf.baseline_avg_hours}h → {whatIf.new_avg_hours}h avg
              </p>
            </div>
            <div className="rounded-xl border border-primary/20 bg-accent/50 p-3">
              <p className="text-[11px] text-muted-foreground">New SLA Breach Rate</p>
              <p className="text-xl font-bold text-primary tabular-nums">{whatIf.new_breach_rate}%</p>
              <p className="text-[10px] text-muted-foreground tabular-nums">
                was {whatIf.baseline_breach_rate}% ({whatIf.breach_rate_delta > 0 ? "+" : ""}
                {whatIf.breach_rate_delta}%)
              </p>
            </div>
            <div className="rounded-xl border border-border bg-background p-3">
              <p className="text-[11px] text-muted-foreground">Bypass Finance Gate</p>
              <p className="text-xl font-bold text-foreground tabular-nums">{whatIf.bypass_pct}%</p>
              <p className="text-[10px] text-muted-foreground tabular-nums">
                {whatIf.bypassed_requests}/{whatIf.sample_size} historical reqs
              </p>
            </div>
            <div className="rounded-xl border border-border bg-background p-3">
              <p className="text-[11px] text-muted-foreground">Total Hours Reclaimed</p>
              <p className="text-xl font-bold text-foreground tabular-nums">{whatIf.total_hours_saved}h</p>
              <p className="text-[10px] text-muted-foreground">Over sample window</p>
            </div>
          </div>
        )}
      </section>

      {/* Process Flow */}
      <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-foreground">Live Process Flow</h2>
            <p className="text-xs text-muted-foreground">Click any step node to inspect latency distribution.</p>
          </div>
          {selectedStep && (
            <div className="rounded-xl bg-muted px-3 py-1.5 text-xs text-foreground">
              <strong>{selectedStep.name}:</strong> avg {formatDuration(selectedStep.avg_hours)} · p90{" "}
              {formatDuration(selectedStep.p90_hours)} · SLA {formatDuration(selectedStep.sla_hours)}
            </div>
          )}
        </div>
        <ProcessFlowMap
          nodes={data.process_flow.nodes}
          selectedStepId={selectedStep?.step_id}
          onSelectStep={setSelectedStep}
        />
      </section>

      {/* Chart + Bottleneck Cards */}
      <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">
        <section className="xl:col-span-3 rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
          <div>
            <h2 className="text-base font-semibold text-foreground">Average Time vs SLA per Step (hours)</h2>
            <p className="text-xs text-muted-foreground">Actual logged wait durations against configured SLAs.</p>
          </div>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 10, right: 12, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                  angle={-15}
                  textAnchor="end"
                  height={48}
                />
                <YAxis tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} unit="h" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "var(--card)",
                    borderColor: "var(--border)",
                    borderRadius: "12px",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Bar dataKey="avgHours" name="Avg Actual (h)" fill="var(--status-delayed)" radius={[6, 6, 0, 0]} />
                <Bar dataKey="slaHours" name="Target SLA (h)" fill="var(--primary)" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="xl:col-span-2 space-y-3">
          <h2 className="text-base font-semibold text-foreground flex items-center gap-2">
            <Lightbulb className="h-4 w-4 text-status-waiting" />
            Bottleneck Remediation Cards
          </h2>

          {data.bottlenecks.map((b) => {
            const applied = appliedSteps[b.step_id];
            return (
              <div
                key={b.step_id}
                className="rounded-2xl border border-status-delayed/35 bg-card p-4 shadow-sm space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-foreground">Problem: {b.name} Stall</p>
                    <p className="text-xs text-muted-foreground">{b.department}</p>
                  </div>
                  <span className="rounded-full bg-status-delayed-bg px-2.5 py-0.5 text-[11px] font-semibold text-status-delayed tabular-nums">
                    {b.breach_rate.toFixed(0)}% breach
                  </span>
                </div>

                <div className="rounded-xl bg-muted/45 border border-border px-3 py-2 text-xs space-y-0.5">
                  <p className="font-semibold text-foreground">Evidence</p>
                  <p className="text-muted-foreground tabular-nums">
                    Avg <strong>{formatDuration(b.avg_hours)}</strong> vs SLA{" "}
                    <strong>{formatDuration(b.sla_hours)}</strong> (p90 {formatDuration(b.p90_hours)} across{" "}
                    {b.count} runs).
                  </p>
                </div>

                <div className="rounded-xl bg-accent/60 border border-primary/15 p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-primary">{b.suggestion.title}</span>
                    <TrendingUp className="h-3.5 w-3.5 text-primary shrink-0" />
                  </div>
                  <p className="text-xs text-foreground/85 leading-relaxed">{b.suggestion.description}</p>
                  <p className="text-[11px] font-semibold text-status-done">
                    Est. impact: {b.suggestion.estimated_impact}
                  </p>
                </div>

                {applied ? (
                  <div className="rounded-xl border border-status-done/30 bg-status-done-bg/50 px-3 py-2 text-xs text-status-done font-medium flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 shrink-0" />
                    <span>Applied to config: {applied.join(", ")}</span>
                  </div>
                ) : (
                  <button
                    type="button"
                    disabled={applyingStep === b.step_id}
                    onClick={() => handleApplySuggestion(b)}
                    className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-primary px-3.5 py-2.5 text-xs font-semibold text-primary-foreground hover:opacity-95 active:scale-[0.99] disabled:opacity-50 cursor-pointer"
                  >
                    {applyingStep === b.step_id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Wand2 className="h-3.5 w-3.5" />
                    )}
                    Apply Suggestion to Workflow Config
                  </button>
                )}
              </div>
            );
          })}
        </section>
      </div>

      {/* Workflow Status Chart + Department Workload Chart + Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
          <h2 className="text-sm font-semibold text-foreground">Workflow Status Breakdown</h2>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.status_breakdown || []} layout="vertical" margin={{ left: 10, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
                <XAxis type="number" tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} />
                <YAxis type="category" dataKey="label" width={105} tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} />
                <Tooltip contentStyle={{ backgroundColor: "var(--card)", borderColor: "var(--border)", borderRadius: "10px", fontSize: "12px" }} />
                <Bar dataKey="count" name="Requests" fill="var(--primary)" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
          <h2 className="text-sm font-semibold text-foreground">Department Workload</h2>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.department_workload || []} margin={{ left: -12, right: 8, bottom: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis dataKey="department" tick={{ fill: "var(--muted-foreground)", fontSize: 10 }} angle={-20} textAnchor="end" height={44} />
                <YAxis tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} />
                <Tooltip contentStyle={{ backgroundColor: "var(--card)", borderColor: "var(--border)", borderRadius: "10px", fontSize: "12px" }} />
                <Bar dataKey="completed" name="Completed" stackId="a" fill="var(--status-done)" />
                <Bar dataKey="pending" name="Pending" stackId="a" fill="var(--status-waiting)" />
                <Bar dataKey="delayed" name="Delayed" stackId="a" fill="var(--status-delayed)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
          <h2 className="text-sm font-semibold text-foreground">Recent Activity</h2>
          <ul className="divide-y divide-border text-xs max-h-56 overflow-y-auto pr-1">
            {(data.recent_activity || []).map((ev) => (
              <li key={ev.event_id} className="py-2 space-y-0.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[10px] font-semibold text-primary">{ev.request_id}</span>
                  <span className="font-mono text-[10px] text-muted-foreground">{ev.event_type}</span>
                </div>
                <p className="text-muted-foreground line-clamp-2 leading-snug">{ev.message}</p>
              </li>
            ))}
          </ul>
        </section>
      </div>

      {/* Department Workload Monitor (6 Canonical Departments) */}
      {workloads.length > 0 && (
        <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-3">
          <div>
            <h2 className="text-base font-semibold text-foreground">Department Workload Monitor</h2>
            <p className="text-xs text-muted-foreground">
              Real task counts, overdue items, and average processing time across enterprise departments.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-muted/40 border-b border-border text-[11px] uppercase tracking-wider text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5">Department</th>
                  <th className="px-4 py-2.5">Assigned</th>
                  <th className="px-4 py-2.5">Pending</th>
                  <th className="px-4 py-2.5">Completed</th>
                  <th className="px-4 py-2.5">Overdue</th>
                  <th className="px-4 py-2.5">Avg Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border tabular-nums">
                {workloads.map((w) => (
                  <tr key={w.department} className="hover:bg-muted/20">
                    <td className="px-4 py-2.5 font-semibold text-foreground">{w.department}</td>
                    <td className="px-4 py-2.5">{w.assigned}</td>
                    <td className="px-4 py-2.5 text-status-waiting font-medium">{w.pending}</td>
                    <td className="px-4 py-2.5 text-status-done font-medium">{w.completed}</td>
                    <td className="px-4 py-2.5">
                      <span className={w.overdue > 0 ? "text-status-delayed font-semibold" : "text-muted-foreground"}>
                        {w.overdue}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-muted-foreground">{formatDuration(w.avg_hours)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Department Budgets */}
      <section className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-4">
        <div>
          <h2 className="text-base font-semibold text-foreground">Department Quarterly Budget Caps (POL-004)</h2>
          <p className="text-xs text-muted-foreground">
            Departments above 80% utilization automatically trigger Finance Controller review.
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {data.department_budgets.map((d) => {
            const pct = Math.min(d.utilization_pct, 100);
            const warn = d.utilization_pct > 80;
            return (
              <div key={d.department} className="rounded-xl border border-border bg-background p-3.5 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-foreground">{d.department}</span>
                  <span className={`font-semibold tabular-nums ${warn ? "text-status-delayed" : "text-status-done"}`}>
                    {d.utilization_pct.toFixed(1)}%
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${warn ? "bg-status-delayed" : "bg-primary"}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <div className="flex items-center justify-between text-[11px] text-muted-foreground tabular-nums">
                  <span>{formatCurrency(d.spent)} / {formatCurrency(d.cap)}</span>
                  <span>{d.request_count} requests</span>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
