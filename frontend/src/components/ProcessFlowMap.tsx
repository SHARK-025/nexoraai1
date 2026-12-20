import { AlertTriangle, ArrowRight, Bot, UserCheck } from "lucide-react";
import type { StepStat } from "../types";
import { formatDuration } from "../api";

export function ProcessFlowMap({
  nodes,
  selectedStepId,
  onSelectStep,
}: {
  nodes: StepStat[];
  selectedStepId?: string | null;
  onSelectStep?: (step: StepStat) => void;
}) {
  if (!nodes.length) return null;

  return (
    <div className="overflow-x-auto pb-2">
      <div className="flex items-stretch gap-2 min-w-max py-2">
        {nodes.map((node, idx) => {
          const isSelected = selectedStepId === node.step_id;
          const borderClass = node.is_bottleneck
            ? "border-status-delayed bg-status-delayed-bg/50 ring-1 ring-status-delayed/30"
            : node.requires_human
            ? "border-status-waiting/40 bg-status-waiting-bg/30"
            : "border-status-done/30 bg-status-done-bg/25";

          return (
            <div key={node.step_id} className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => onSelectStep?.(node)}
                className={`group relative w-44 rounded-xl border p-3.5 text-left transition-all hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer ${borderClass} ${
                  isSelected ? "ring-2 ring-primary" : ""
                }`}
              >
                {node.is_bottleneck && (
                  <span className="absolute -top-2.5 right-2.5 inline-flex items-center gap-1 rounded-full bg-status-delayed px-2 py-0.5 text-[10px] font-semibold text-primary-foreground shadow-sm">
                    <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                    Bottleneck
                  </span>
                )}
                <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground mb-1.5">
                  <span className="inline-flex items-center gap-1 font-medium">
                    {node.requires_human ? (
                      <UserCheck className="h-3.5 w-3.5 text-foreground" aria-hidden="true" />
                    ) : (
                      <Bot className="h-3.5 w-3.5 text-status-done" aria-hidden="true" />
                    )}
                    {node.requires_human ? "Human" : "Auto"}
                  </span>
                  <span className="font-mono tabular-nums text-[11px]">{node.count} runs</span>
                </div>

                <p className="text-xs font-semibold text-foreground leading-snug line-clamp-2 min-h-[2rem]">
                  {node.name}
                </p>

                <div className="mt-2.5 flex items-baseline justify-between border-t border-border/60 pt-2">
                  <div>
                    <span className="text-[10px] uppercase tracking-wider text-muted-foreground block">Avg</span>
                    <span
                      className={`text-sm font-bold tabular-nums ${
                        node.is_bottleneck ? "text-status-delayed" : "text-foreground"
                      }`}
                    >
                      {formatDuration(node.avg_hours)}
                    </span>
                  </div>
                  <div className="text-right">
                    <span className="text-[10px] uppercase tracking-wider text-muted-foreground block">SLA</span>
                    <span className="text-xs font-medium text-muted-foreground tabular-nums">
                      {formatDuration(node.sla_hours)}
                    </span>
                  </div>
                </div>
                {node.requires_human && (
                  <div className="mt-1.5 flex items-center justify-between text-[10px]">
                    <span className="text-muted-foreground">Breach rate</span>
                    <span
                      className={`font-semibold tabular-nums ${
                        node.breach_rate >= 30 ? "text-status-delayed" : "text-status-done"
                      }`}
                    >
                      {node.breach_rate.toFixed(0)}%
                    </span>
                  </div>
                )}
              </button>

              {idx < nodes.length - 1 && (
                <div className="flex flex-col items-center text-muted-foreground px-0.5" aria-hidden="true">
                  <ArrowRight className="h-4 w-4" />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
