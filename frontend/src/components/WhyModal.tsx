import { useEffect } from "react";
import { ShieldCheck, X } from "lucide-react";
import type { PolicyDecision } from "../types";
import { SeverityBadge } from "./StatusBadge";

interface WhyModalProps {
  open: boolean;
  title: string;
  subtitle?: string;
  decisions: PolicyDecision[];
  onClose: () => void;
}

export function WhyModal({ open, title, subtitle, decisions, onClose }: WhyModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-foreground/40 backdrop-blur-[2px] p-0 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="why-modal-title"
      onClick={onClose}
    >
      <div
        className="w-full sm:max-w-xl max-h-[85vh] overflow-hidden rounded-t-2xl sm:rounded-2xl border border-border bg-card shadow-2xl flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-border px-5 py-4 bg-muted/40">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-accent text-primary">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h2 id="why-modal-title" className="text-base font-semibold text-foreground">
                {title}
              </h2>
              {subtitle && <p className="text-xs text-muted-foreground mt-0.5">{subtitle}</p>}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close policy explanation dialog"
            className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="overflow-y-auto p-5 space-y-3">
          {decisions.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              This step is included by the workflow YAML configuration to guarantee audit completeness.
            </p>
          ) : (
            decisions.map((d) => (
              <div
                key={`${d.decision_id}-${d.clause_id}`}
                className="rounded-xl border border-border bg-background p-4 space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-primary bg-accent px-2 py-0.5 rounded">
                      {d.policy_id}
                    </span>
                    <span className="font-mono text-xs text-muted-foreground">{d.clause_id}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <SeverityBadge severity={d.severity} />
                    <span className="text-[11px] font-mono text-muted-foreground tabular-nums">
                      score {(d.retrieval_score * 100).toFixed(0)}%
                    </span>
                  </div>
                </div>
                <p className="text-sm font-semibold text-foreground">
                  {d.policy_title} — {d.clause_title}
                </p>
                <blockquote className="border-l-2 border-primary/40 pl-3 text-xs text-muted-foreground leading-relaxed">
                  {d.clause_text}
                </blockquote>
                <div className="pt-1 space-y-1 text-xs">
                  <p>
                    <span className="font-medium text-foreground">Why it matched:</span>{" "}
                    <span className="text-muted-foreground">{d.matched_reason}</span>
                  </p>
                  <p>
                    <span className="font-medium text-foreground">Resulting action:</span>{" "}
                    <span className="font-medium text-primary">{d.resulting_action}</span>
                  </p>
                </div>
                <p className="text-[11px] text-muted-foreground pt-1">
                  Retrieved via <span className="font-mono">{d.retrieval_method}</span>
                </p>
              </div>
            ))
          )}
        </div>

        <div className="border-t border-border px-5 py-3 flex justify-end bg-muted/20">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg bg-foreground text-background px-4 py-1.5 text-sm font-medium hover:opacity-90 transition-opacity focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Got it
          </button>
        </div>
      </div>
    </div>
  );
}
