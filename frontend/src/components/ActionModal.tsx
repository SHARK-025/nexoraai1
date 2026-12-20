import { useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, HelpCircle, Loader2, ShieldAlert, X, XCircle } from "lucide-react";

export type ActionMode = "approve" | "reject" | "override" | "info";

interface ActionModalProps {
  open: boolean;
  mode: ActionMode;
  requestId: string;
  stepName: string;
  defaultActor: string;
  busy?: boolean;
  onClose: () => void;
  onConfirm: (payload: { actor: string; comment: string; overrideAction?: "approve" | "reject" }) => void;
}

export function ActionModal({
  open,
  mode,
  requestId,
  stepName,
  defaultActor,
  busy = false,
  onClose,
  onConfirm,
}: ActionModalProps) {
  const [actor, setActor] = useState(defaultActor);
  const [comment, setComment] = useState("");
  const [overrideAction, setOverrideAction] = useState<"approve" | "reject">("approve");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setActor(defaultActor);
      setComment("");
      setOverrideAction("approve");
      setErr(null);
    }
  }, [open, defaultActor, mode]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const isReject = mode === "reject";
  const isOverride = mode === "override";
  const isInfo = mode === "info";

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!actor.trim()) {
      setErr("Approver name is required.");
      return;
    }
    if (isReject && !comment.trim()) {
      setErr("Please provide a clear reason when rejecting a request.");
      return;
    }
    if (isInfo && comment.trim().length < 3) {
      setErr("Please enter the clarifying question for the requester.");
      return;
    }
    if (isOverride && comment.trim().length < 5) {
      setErr("Admin override requires a documented justification (at least 5 characters).");
      return;
    }
    setErr(null);
    onConfirm({
      actor: actor.trim(),
      comment: comment.trim(),
      overrideAction: isOverride ? overrideAction : undefined,
    });
  };

  const title = isOverride
    ? "Admin Override with Justification"
    : isInfo
    ? "Request More Information"
    : isReject
    ? "Reject Step — Reason Required"
    : "Approve Step";

  const HeaderIcon = isOverride ? ShieldAlert : isInfo ? HelpCircle : isReject ? XCircle : CheckCircle2;
  const headerTone =
    isOverride || isInfo
      ? "bg-status-waiting-bg text-status-waiting"
      : isReject
      ? "bg-status-rejected-bg text-status-rejected"
      : "bg-status-done-bg text-status-done";

  return (
    <div
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-foreground/45 backdrop-blur-[2px] p-0 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="action-modal-title"
      onClick={onClose}
    >
      <form
        onSubmit={handleSubmit}
        onClick={(e) => e.stopPropagation()}
        className="w-full sm:max-w-md rounded-t-2xl sm:rounded-2xl border border-border bg-card shadow-2xl overflow-hidden"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4 bg-muted/40">
          <div className="flex items-start gap-3">
            <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${headerTone}`}>
              <HeaderIcon className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h2 id="action-modal-title" className="text-sm font-semibold text-foreground">
                {title}
              </h2>
              <p className="text-xs text-muted-foreground mt-0.5">
                {requestId} · {stepName}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          {isOverride && (
            <div className="rounded-xl border border-status-waiting/35 bg-status-waiting-bg/50 p-3 text-xs text-foreground">
              This action is permanently recorded in the <strong>Audit Log</strong> as{" "}
              <span className="font-mono text-[11px]">admin_override</span> with your name and justification.
            </div>
          )}

          {isOverride && (
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-foreground block">Override Decision</label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setOverrideAction("approve")}
                  className={`rounded-lg border px-3 py-2 text-xs font-semibold cursor-pointer ${
                    overrideAction === "approve"
                      ? "border-status-done bg-status-done-bg text-status-done"
                      : "border-border bg-background text-muted-foreground"
                  }`}
                >
                  Force Approve
                </button>
                <button
                  type="button"
                  onClick={() => setOverrideAction("reject")}
                  className={`rounded-lg border px-3 py-2 text-xs font-semibold cursor-pointer ${
                    overrideAction === "reject"
                      ? "border-status-rejected bg-status-rejected-bg text-status-rejected"
                      : "border-border bg-background text-muted-foreground"
                  }`}
                >
                  Force Reject
                </button>
              </div>
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="modal-actor" className="text-xs font-medium text-foreground block">
              {isOverride ? "Admin Name" : "Approver Name"}
            </label>
            <input
              id="modal-actor"
              type="text"
              value={actor}
              onChange={(e) => setActor(e.target.value)}
              className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="modal-comment" className="text-xs font-medium text-foreground block">
              {isOverride
                ? "Override Justification (required)"
                : isInfo
                ? "Question for Requester (required)"
                : isReject
                ? "Rejection Reason (required)"
                : "Comment (optional)"}
            </label>
            <textarea
              id="modal-comment"
              rows={3}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder={
                isOverride
                  ? "Explain the executive exception or business urgency..."
                  : isInfo
                  ? "What additional detail do you need before approving?"
                  : isReject
                  ? "State why this request cannot be approved..."
                  : "Optional context for the audit log..."
              }
              className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30 resize-y"
            />
          </div>

          {err && (
            <p role="alert" className="text-xs font-medium text-status-delayed">
              {err}
            </p>
          )}
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-border px-5 py-3 bg-muted/20">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-border bg-card px-4 py-2 text-xs font-medium text-foreground hover:bg-muted cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold text-primary-foreground hover:opacity-95 disabled:opacity-50 cursor-pointer ${
              isOverride || isInfo
                ? "bg-status-waiting"
                : isReject
                ? "bg-status-rejected"
                : "bg-status-done"
            }`}
          >
            {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {isOverride ? "Confirm Override" : isInfo ? "Put On Hold & Ask" : isReject ? "Confirm Reject" : "Confirm Approve"}
          </button>
        </div>
      </form>
    </div>
  );
}
