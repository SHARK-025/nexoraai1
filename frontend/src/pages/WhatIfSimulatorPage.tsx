import { useCallback, useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Info, Loader2, SlidersHorizontal } from "lucide-react";
import { api, formatCurrency } from "../api";
import type { WhatIfResult } from "../types";
import { useAppContext } from "../contexts/AppContext";

export function WhatIfSimulatorPage() {
  const { toast } = useAppContext();
  const [threshold, setThreshold] = useState(4500);
  const [slaHours, setSlaHours] = useState(24);
  const [escPct, setEscPct] = useState(75);
  const [mgrTargetMin, setMgrTargetMin] = useState(30);
  const [result, setResult] = useState<WhatIfResult | null>(null);
  const [loading, setLoading] = useState(false);

  const runSim = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.runWhatIf({
        workflow_id: "procurement",
        finance_threshold: threshold,
        finance_sla_hours: slaHours,
        auto_escalate_pct: escPct / 100,
      });
      setResult(res);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Simulation failed", "error");
    } finally {
      setLoading(false);
    }
  }, [threshold, slaHours, escPct, toast]);

  useEffect(() => {
    const t = setTimeout(runSim, 180);
    return () => clearTimeout(t);
  }, [runSim]);

  const currentMgrMin = 120;
  const mgrSavedMin = Math.max(0, currentMgrMin - mgrTargetMin);
  const totalBaseHours = (result?.baseline_avg_hours || 46) + currentMgrMin / 60;
  const totalSimHours = (result?.new_avg_hours || 12) + mgrTargetMin / 60;

  const chartData = [
    { label: "Current Workflow", hours: Number(totalBaseHours.toFixed(1)) },
    { label: "Simulated Workflow", hours: Number(totalSimHours.toFixed(1)) },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground flex items-center gap-2">
            <SlidersHorizontal className="h-6 w-6 text-primary" />
            What-if Workflow Simulator
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Test hypothetical policy thresholds, approval times, and escalation triggers against historical data. Real workflow records are never modified.
          </p>
        </div>
        {loading && <Loader2 className="h-4 w-4 animate-spin text-primary" />}
      </div>

      <div className="rounded-2xl border border-cyan/30 bg-cyan/10 p-3.5 flex items-center gap-2.5 text-xs text-foreground">
        <Info className="h-4 w-4 text-cyan shrink-0" />
        <span>
          <strong>Read-Only Simulation:</strong> Finance metrics replay actual historical SQLite requests (n={result?.sample_size || 0}); Manager-time savings use the stated baseline assumption ({currentMgrMin}m → {mgrTargetMin}m).
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Controls */}
        <section className="rounded-2xl border border-border bg-card p-6 shadow-sm space-y-5">
          <h2 className="text-sm font-semibold text-foreground">Simulation Parameters</h2>

          <label className="block space-y-1.5 text-xs">
            <div className="flex justify-between font-medium">
              <span>Finance Approval Threshold</span>
              <span className="font-mono font-semibold text-primary">{formatCurrency(threshold)}</span>
            </div>
            <input type="range" min={1500} max={6000} step={250} value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} className="w-full accent-primary cursor-pointer" />
            <span className="text-[11px] text-muted-foreground">Baseline: $3,000 (₹30,000 normalized tier)</span>
          </label>

          <label className="block space-y-1.5 text-xs">
            <div className="flex justify-between font-medium">
              <span>Finance Target SLA</span>
              <span className="font-mono font-semibold text-primary">{slaHours}h</span>
            </div>
            <input type="range" min={8} max={48} step={4} value={slaHours} onChange={(e) => setSlaHours(Number(e.target.value))} className="w-full accent-primary cursor-pointer" />
            <span className="text-[11px] text-muted-foreground">Baseline: 24h</span>
          </label>

          <label className="block space-y-1.5 text-xs">
            <div className="flex justify-between font-medium">
              <span>Hypothetical Manager Approval Time</span>
              <span className="font-mono font-semibold text-primary">{mgrTargetMin} min</span>
            </div>
            <input type="range" min={15} max={120} step={15} value={mgrTargetMin} onChange={(e) => setMgrTargetMin(Number(e.target.value))} className="w-full accent-primary cursor-pointer" />
            <span className="text-[11px] text-muted-foreground">Baseline assumption: {currentMgrMin} min (saves {mgrSavedMin} min/req)</span>
          </label>

          <label className="block space-y-1.5 text-xs">
            <div className="flex justify-between font-medium">
              <span>Backup Auto-Escalation Trigger</span>
              <span className="font-mono font-semibold text-primary">{escPct}% of SLA</span>
            </div>
            <input type="range" min={50} max={100} step={5} value={escPct} onChange={(e) => setEscPct(Number(e.target.value))} className="w-full accent-primary cursor-pointer" />
          </label>
        </section>

        {/* Results */}
        <section className="rounded-2xl border border-border bg-card p-6 shadow-sm space-y-5">
          <h2 className="text-sm font-semibold text-foreground">Projected Operational Impact</h2>

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl border border-status-done/30 bg-status-done-bg/40 p-3.5">
              <p className="text-[11px] text-muted-foreground">Est. Time Saved / Req</p>
              <p className="text-2xl font-bold text-status-done tabular-nums">
                -{(totalBaseHours - totalSimHours).toFixed(1)}h
              </p>
            </div>
            <div className="rounded-xl border border-primary/25 bg-accent/60 p-3.5">
              <p className="text-[11px] text-muted-foreground">Projected Breach Rate</p>
              <p className="text-2xl font-bold text-primary tabular-nums">{result?.new_breach_rate ?? 0}%</p>
              <p className="text-[10px] text-muted-foreground">was {result?.baseline_breach_rate ?? 0}%</p>
            </div>
            <div className="rounded-xl border border-border bg-background p-3.5">
              <p className="text-[11px] text-muted-foreground">Bypass Finance Workload</p>
              <p className="text-xl font-bold text-foreground tabular-nums">{result?.bypass_pct ?? 0}%</p>
              <p className="text-[10px] text-muted-foreground">{result?.bypassed_requests ?? 0}/{result?.sample_size ?? 0} requests</p>
            </div>
            <div className="rounded-xl border border-border bg-background p-3.5">
              <p className="text-[11px] text-muted-foreground">Total Hours Reclaimed</p>
              <p className="text-xl font-bold text-foreground tabular-nums">{result?.total_hours_saved ?? 0}h</p>
            </div>
          </div>

          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis dataKey="label" tick={{ fill: "var(--muted-foreground)", fontSize: 12 }} />
                <YAxis tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} unit="h" />
                <Tooltip contentStyle={{ backgroundColor: "var(--card)", borderColor: "var(--border)", borderRadius: "10px", fontSize: "12px" }} />
                <Bar dataKey="hours" name="Avg Workflow Duration (h)" fill="var(--primary)" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>
    </div>
  );
}
