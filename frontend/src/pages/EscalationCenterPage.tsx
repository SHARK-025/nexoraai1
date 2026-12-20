import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertOctagon, BellRing, Clock, Loader2, ShieldCheck } from "lucide-react";
import { api, formatCurrency, formatDateTime, formatDuration } from "../api";
import { useAppContext } from "../contexts/AppContext";
import { EmptyState } from "../components/EmptyState";

export function EscalationCenterPage() {
  const navigate = useNavigate();
  const { roleActorName, toast } = useAppContext();
  const [data, setData] = useState<Awaited<ReturnType<typeof api.getEscalations>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getEscalations();
      setData(res);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to load escalation center", "error");
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    load();
  }, [load]);

  const notifyBackup = async (requestId: string, stepId: string, backup: string) => {
    const key = `${requestId}:${stepId}`;
    setBusyKey(key);
    try {
      await api.notifyEscalationBackup(
        requestId,
        stepId,
        roleActorName,
        `SLA escalation alert dispatched to authorized backup approver: ${backup}`
      );
      toast(`Backup approver '${backup}' notified & recorded in Audit Log.`, "success");
      await load();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to notify backup", "error");
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-foreground flex items-center gap-2">
          <AlertOctagon className="h-6 w-6 text-status-delayed" />
          Escalation Center
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Monitor overdue approvals, notify authorized backup approvers, and review escalation history. Escalation never bypasses required human sign-off.
        </p>
      </div>

      <div className="rounded-2xl border border-primary/20 bg-accent/50 p-4 flex items-center gap-3 text-xs">
        <ShieldCheck className="h-5 w-5 text-primary shrink-0" />
        <span className="text-foreground">
          <strong>Human Oversight Preserved (POL-006 / POL-008):</strong> Escalation alerts wake authorized backup approvers — financial commitments remain paused until a human approves.
        </span>
      </div>

      {loading ? (
        <div className="h-48 rounded-2xl bg-muted animate-pulse" />
      ) : (
        <>
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-foreground">
              Active &amp; Overdue Tasks ({data?.overdue_count || 0} overdue)
            </h2>
            {(data?.tasks || []).length === 0 ? (
              <EmptyState
                icon={<Clock className="h-5 w-5" />}
                title="No pending escalation tasks"
                description="All approval queues are clear."
              />
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {(data?.tasks || []).map((t) => {
                  const key = `${t.request_id}:${t.step_id}`;
                  return (
                    <div
                      key={key}
                      className={`rounded-2xl border p-4 shadow-sm space-y-3 ${
                        t.is_overdue
                          ? "border-status-delayed/45 bg-status-delayed-bg/25"
                          : "border-border bg-card"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => navigate(`/requests/${t.request_id}`)}
                              className="font-mono text-xs font-semibold text-primary hover:underline cursor-pointer"
                            >
                              {t.request_id}
                            </button>
                            <span
                              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                                t.is_overdue
                                  ? "bg-status-delayed text-primary-foreground"
                                  : "bg-status-done-bg text-status-done"
                              }`}
                            >
                              {t.status}
                            </span>
                          </div>
                          <h3 className="text-sm font-semibold text-foreground mt-1">{t.step_name}</h3>
                          <p className="text-xs text-muted-foreground">
                            {t.item || t.department} · {formatCurrency(t.amount)}
                          </p>
                        </div>
                        <div className="text-right text-xs tabular-nums">
                          <p className={`font-bold ${t.is_overdue ? "text-status-delayed" : "text-foreground"}`}>
                            {formatDuration(t.waiting_hours)}
                          </p>
                          <p className="text-[10px] text-muted-foreground">SLA: {t.sla_hours}h</p>
                        </div>
                      </div>

                      <div className="text-xs space-y-1 bg-background rounded-xl border border-border p-3">
                        <p><span className="text-muted-foreground">Primary Approver:</span> <strong className="text-foreground">{t.primary_approver}</strong></p>
                        <p><span className="text-muted-foreground">Eligible Backup:</span> <strong className="text-primary">{t.backup_approver}</strong></p>
                        <p className="text-muted-foreground pt-0.5">{t.reason}</p>
                      </div>

                      <button
                        type="button"
                        disabled={busyKey === key}
                        onClick={() => notifyBackup(t.request_id, t.step_id, t.backup_approver)}
                        className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-foreground px-4 py-2 text-xs font-semibold text-background hover:opacity-90 disabled:opacity-50 cursor-pointer"
                      >
                        {busyKey === key ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <BellRing className="h-3.5 w-3.5" />}
                        Notify Backup Approver
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-border bg-card overflow-hidden shadow-sm">
            <div className="px-5 py-3.5 border-b border-border bg-muted/30">
              <h2 className="text-sm font-semibold text-foreground">Escalation History</h2>
            </div>
            {(data?.history || []).length === 0 ? (
              <p className="p-5 text-xs text-muted-foreground">No escalations recorded yet. Trigger one above or click Run Demo.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-muted/20 border-b border-border text-[11px] uppercase tracking-wider text-muted-foreground">
                    <tr>
                      <th className="px-4 py-2.5">Timestamp</th>
                      <th className="px-4 py-2.5">Request</th>
                      <th className="px-4 py-2.5">Backup Notified</th>
                      <th className="px-4 py-2.5">Wait / SLA</th>
                      <th className="px-4 py-2.5">Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {(data?.history || []).map((h) => (
                      <tr key={h.id}>
                        <td className="px-4 py-2.5 font-mono text-[11px] text-muted-foreground whitespace-nowrap">{formatDateTime(h.created_at)}</td>
                        <td className="px-4 py-2.5 font-mono font-semibold text-primary whitespace-nowrap">{h.request_id}</td>
                        <td className="px-4 py-2.5 font-medium text-foreground">{h.backup_approver}</td>
                        <td className="px-4 py-2.5 tabular-nums whitespace-nowrap">{h.waiting_hours}h / {h.sla_hours}h</td>
                        <td className="px-4 py-2.5 text-muted-foreground">{h.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
