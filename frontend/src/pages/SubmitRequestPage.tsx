import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  CheckCircle2,
  CopyCheck,
  HelpCircle,
  KeyRound,
  Laptop,
  Loader2,
  Send,
  ShieldCheck,
  Sparkles,
  Workflow as WorkflowIcon,
} from "lucide-react";
import { api, formatCurrency } from "../api";
import type { PolicyDecision, RequestDetail, WorkflowDefinition } from "../types";
import { RiskBadge, StatusBadge, UrgencyBadge } from "../components/StatusBadge";
import { WhyModal } from "../components/WhyModal";
import { useAppContext } from "../contexts/AppContext";

interface SubmitRequestPageProps {
  workflows: WorkflowDefinition[];
  onDataChanged: () => void;
}

const ONE_CLICK_SAMPLES = [
  {
    id: "laptop",
    label: "Laptop Request (Rahul · ₹50,000)",
    tag: "Demo Scenario · Manager + Finance",
    workflow_id: "procurement",
    Icon: Laptop,
    text: "My laptop is frequently crashing. I need a replacement laptop worth ₹50,000 for my development work, high urgency. Requester: Rahul Sharma (EMP-1042), Engineering.",
  },
  {
    id: "license",
    label: "Software License",
    tag: "SaaS · Low Risk Fast-Track",
    workflow_id: "procurement",
    Icon: KeyRound,
    text: "Please approve 12 Figma Enterprise seats from Figma for $900 for Design, medium urgency, needed for Q4 product prototyping. Requester: Jordan Patel.",
  },
  {
    id: "vendor",
    label: "Vendor Onboarding",
    tag: "Compliance · SOC 2",
    workflow_id: "vendor_onboarding",
    Icon: Building2,
    text: "Onboard CloudPulse Analytics as a new SaaS vendor with annual contract value $12,000, internal data access, urgent for Engineering Q4 telemetry. Requester: Priya Nair.",
  },
];

export function SubmitRequestPage({ workflows, onDataChanged }: SubmitRequestPageProps) {
  const navigate = useNavigate();
  const { toast } = useAppContext();
  const [selectedWfId, setSelectedWfId] = useState<string>(workflows[0]?.id || "procurement");
  const [text, setText] = useState("");
  const [replyText, setReplyText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RequestDetail | null>(null);
  const [whyOpen, setWhyOpen] = useState<{
    open: boolean;
    title: string;
    subtitle?: string;
    decisions: PolicyDecision[];
  }>({ open: false, title: "", decisions: [] });

  const activeWf = workflows.find((w) => w.id === selectedWfId) || workflows[0];

  const submitText = async (rawText: string, workflowId: string) => {
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.createRequest({ text: rawText.trim(), workflow_id: workflowId });
      setResult(res);
      setReplyText("");
      onDataChanged();
      if (res.status === "needs_info") {
        toast("Missing required fields — please answer the follow-up question.", "info");
      } else {
        toast(`Request ${res.id} routed (${res.steps.length} steps generated).`, "success");
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to submit request";
      setError(msg);
      toast(msg, "error");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim() || !activeWf) return;
    await submitText(text, activeWf.id);
  };

  const handleSampleClick = async (sample: (typeof ONE_CLICK_SAMPLES)[number]) => {
    setSelectedWfId(sample.workflow_id);
    setText(sample.text);
    await submitText(sample.text, sample.workflow_id);
  };

  const handleReply = async (e: FormEvent) => {
    e.preventDefault();
    if (!result || !replyText.trim()) return;
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.replyToRequest(result.id, { reply_text: replyText.trim() });
      setResult(res);
      setReplyText("");
      onDataChanged();
      toast(`Request ${res.id} updated.`, "success");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to submit follow-up reply";
      setError(msg);
      toast(msg, "error");
    } finally {
      setSubmitting(false);
    }
  };

  const wfIcon = (icon: string) => {
    if (icon === "laptop") return <Laptop className="h-4 w-4" aria-hidden="true" />;
    if (icon === "building") return <Building2 className="h-4 w-4" aria-hidden="true" />;
    return <WorkflowIcon className="h-4 w-4" aria-hidden="true" />;
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">Submit Request</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Describe what you need in plain English. NEXORA AI extracts structured data, scores risk, checks for duplicates, and routes via policy RAG.
        </p>
      </div>

      {/* 3 One-Click Sample Requests */}
      <div className="space-y-2">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
          One-Click Judge Samples
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {ONE_CLICK_SAMPLES.map((s) => {
            const Icon = s.Icon;
            return (
              <button
                key={s.id}
                type="button"
                disabled={submitting}
                onClick={() => handleSampleClick(s)}
                className="group flex items-start gap-3 rounded-2xl border border-border bg-card p-3.5 text-left shadow-sm hover:border-primary/50 hover:bg-accent/40 active:scale-[0.99] transition-all cursor-pointer disabled:opacity-50"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent text-primary group-hover:bg-primary group-hover:text-primary-foreground transition-colors">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-foreground">{s.label}</p>
                  <p className="text-[11px] text-muted-foreground mt-0.5">{s.tag}</p>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Config-driven Workflow Selector */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {workflows.map((wf) => {
          const active = wf.id === (activeWf?.id || selectedWfId);
          return (
            <button
              key={wf.id}
              type="button"
              onClick={() => {
                setSelectedWfId(wf.id);
                setResult(null);
                setError(null);
              }}
              aria-pressed={active}
              className={`rounded-2xl border p-4 text-left transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                active
                  ? "border-primary bg-accent/60 shadow-sm ring-1 ring-primary/20"
                  : "border-border bg-card hover:border-primary/40 hover:shadow-sm"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`inline-flex h-8 w-8 items-center justify-center rounded-lg ${
                    active ? "bg-primary text-primary-foreground" : "bg-muted text-foreground"
                  }`}
                >
                  {wfIcon(wf.icon)}
                </span>
                <span className="font-mono text-[10px] rounded bg-muted px-1.5 py-0.5 text-muted-foreground">
                  {wf.source_file}
                </span>
              </div>
              <p className="mt-3 text-sm font-semibold text-foreground">{wf.name}</p>
              <p className="mt-1 text-xs text-muted-foreground line-clamp-2">{wf.description}</p>
            </button>
          );
        })}
      </div>

      {/* Main Form + Live Preview */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="lg:col-span-3 space-y-4">
          <form onSubmit={handleSubmit} className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="nl-request-input" className="text-sm font-semibold text-foreground flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-primary" aria-hidden="true" />
                Natural Language Request
              </label>
              <span className="text-xs text-muted-foreground">
                Workflow: <span className="font-medium text-foreground">{activeWf?.name}</span>
              </span>
            </div>

            <textarea
              id="nl-request-input"
              rows={4}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={
                activeWf?.example_prompts?.[0] ||
                "Describe your request including item, amount, vendor, urgency, department, requester, and justification..."
              }
              className="w-full rounded-xl border border-border bg-background px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground/70 focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30 resize-y"
            />

            {activeWf?.example_prompts && activeWf.example_prompts.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {activeWf.example_prompts.slice(0, 3).map((prompt, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => setText(prompt)}
                    className="rounded-lg border border-border bg-muted/50 px-2.5 py-1.5 text-left text-xs text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors cursor-pointer line-clamp-1 max-w-full"
                  >
                    {prompt.length > 54 ? `${prompt.slice(0, 54)}…` : prompt}
                  </button>
                ))}
              </div>
            )}

            {error && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-xl border border-status-delayed/30 bg-status-delayed-bg/70 px-3.5 py-2.5 text-xs text-status-delayed"
              >
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <p className="text-xs text-muted-foreground">
                Financial commitments always require human sign-off (<span className="font-mono">POL-006</span>).
              </p>
              <button
                type="submit"
                disabled={submitting || !text.trim()}
                className="inline-flex items-center gap-2 rounded-xl bg-foreground px-4 py-2.5 text-sm font-semibold text-background hover:opacity-90 active:scale-[0.98] transition-all disabled:opacity-50 cursor-pointer"
              >
                {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                <span>Analyze &amp; Route Request</span>
              </button>
            </div>
          </form>

          {/* Follow-Up Question Card */}
          {result && result.status === "needs_info" && (
            <form
              onSubmit={handleReply}
              className="rounded-2xl border border-status-waiting/40 bg-status-waiting-bg/50 p-5 space-y-3"
            >
              <div className="flex items-start gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-status-waiting text-primary-foreground">
                  <HelpCircle className="h-5 w-5" aria-hidden="true" />
                </div>
                <div className="space-y-1">
                  <h2 className="text-sm font-semibold text-foreground">Additional Details Needed</h2>
                  <p className="text-sm text-foreground/90">{result.follow_up_question}</p>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {result.missing_fields.map((f) => (
                      <span
                        key={f}
                        className="rounded-md bg-card border border-status-waiting/30 px-2 py-0.5 font-mono text-[11px] font-medium text-status-waiting"
                      >
                        missing: {f}
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex flex-col sm:flex-row gap-2 pt-1">
                <input
                  type="text"
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  aria-label="Answer follow-up question"
                  placeholder="e.g., MacBook Air 15-inch M3 for $1,499, medium urgency. Requester: Sam Lee. Campaign work."
                  className="flex-1 rounded-xl border border-border bg-card px-3.5 py-2.5 text-sm text-foreground focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/30"
                />
                <button
                  type="submit"
                  disabled={submitting || !replyText.trim()}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-status-waiting px-4 py-2.5 text-sm font-semibold text-primary-foreground hover:opacity-95 disabled:opacity-50 cursor-pointer"
                >
                  {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowRight className="h-4 w-4" />}
                  <span>Reply &amp; Continue</span>
                </button>
              </div>
            </form>
          )}

          {/* Routed Result Summary */}
          {result && result.status !== "needs_info" && (
            <div className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-primary">{result.id}</span>
                    <StatusBadge status={result.status} />
                    {result.risk_score && (
                      <RiskBadge
                        level={result.risk_score.level}
                        score={result.risk_score.score}
                        fastTrack={result.risk_score.fast_track}
                      />
                    )}
                  </div>
                  <h2 className="mt-1.5 text-base font-semibold text-foreground">
                    {result.item || result.workflow_name}
                  </h2>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    {result.steps.length} workflow steps · {result.decisions.length} policy clauses enforced
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => navigate(`/requests/${result.id}`)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-primary px-3.5 py-2 text-xs font-semibold text-primary-foreground hover:opacity-95 cursor-pointer"
                >
                  <span>Open Live Timeline</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>

              {/* Risk Score Routing Note */}
              {result.risk_score && (
                <div className="rounded-xl border border-border bg-muted/40 p-3 text-xs space-y-1">
                  <p className="font-medium text-foreground">{result.risk_score.routing_note}</p>
                  <p className="text-muted-foreground">{result.risk_score.factors.join(" · ")}</p>
                </div>
              )}

              {/* Duplicate / Similar Request Detection */}
              {result.similar_requests && result.similar_requests.length > 0 && (
                <div className="rounded-xl border border-status-waiting/35 bg-status-waiting-bg/45 p-3.5 space-y-1.5">
                  <p className="text-xs font-semibold text-foreground flex items-center gap-1.5">
                    <CopyCheck className="h-4 w-4 text-status-waiting" />
                    Possible Duplicate / Similar Request Detected
                  </p>
                  {result.similar_requests.map((m) => (
                    <div key={m.request_id} className="flex items-center justify-between gap-2 text-xs">
                      <span className="text-foreground/90">{m.message}</span>
                      <button
                        type="button"
                        onClick={() => navigate(`/requests/${m.request_id}`)}
                        className="shrink-0 font-mono text-[11px] font-semibold text-primary hover:underline cursor-pointer"
                      >
                        View
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* Delay Prediction */}
              {result.delay_prediction && (
                <div
                  className={`rounded-xl border p-3.5 flex items-start gap-3 ${
                    result.delay_prediction.risk_level === "high"
                      ? "border-status-delayed/30 bg-status-delayed-bg/50"
                      : "border-status-waiting/30 bg-status-waiting-bg/40"
                  }`}
                >
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-status-delayed" />
                  <div className="text-xs space-y-0.5">
                    <p className="font-semibold text-foreground">
                      Predicted Stall Risk: <span className="uppercase">{result.delay_prediction.risk_level}</span> — Likely stall at{" "}
                      {result.delay_prediction.likely_stall_step_name} (
                      {Math.round(result.delay_prediction.breach_probability * 100)}% breach chance, est.{" "}
                      {result.delay_prediction.predicted_wait_hours}h)
                    </p>
                    <p className="text-muted-foreground">{result.delay_prediction.recommendation}</p>
                  </div>
                </div>
              )}

              {/* Policy Decisions */}
              <div className="divide-y divide-border rounded-xl border border-border overflow-hidden">
                {result.decisions.map((d) => (
                  <div key={d.decision_id} className="flex items-center justify-between gap-3 bg-background px-3.5 py-2.5">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[11px] font-semibold text-primary">{d.policy_id}</span>
                        <span className="text-xs font-medium text-foreground truncate">{d.resulting_action}</span>
                      </div>
                      <p className="text-[11px] text-muted-foreground truncate">{d.matched_reason}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        setWhyOpen({
                          open: true,
                          title: `Why ${d.policy_id} triggered`,
                          subtitle: `${result.id} · ${d.clause_id}`,
                          decisions: [d],
                        })
                      }
                      className="shrink-0 rounded-lg border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground hover:bg-accent cursor-pointer"
                    >
                      Why?
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Side: Live Extracted JSON Preview */}
        <div className="lg:col-span-2 space-y-4">
          <div className="rounded-2xl border border-border bg-card p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-foreground">Extracted Request Data</h2>
              {result && (
                <span className="font-mono text-[10px] rounded bg-accent border border-primary/20 px-2 py-0.5 text-primary">
                  {result.extraction_mode.startsWith("groq")
                    ? `Groq LLM · ${result.extraction_mode.replace("groq:", "")}`
                    : result.extraction_mode.startsWith("gemini")
                    ? `Gemini LLM · ${result.extraction_mode.replace("gemini:", "")}`
                    : "Local Rule-Based NLP"}
                </span>
              )}
            </div>

            {!result ? (
              <div className="space-y-3">
                <p className="text-xs text-muted-foreground leading-relaxed">
                  Click one of the sample cards above or type a plain-English request to inspect extracted JSON, risk score, duplicates, and delay prediction.
                </p>
                <div className="rounded-xl bg-muted/60 border border-border p-3.5 space-y-2">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Required Fields ({activeWf?.name})
                  </p>
                  <ul className="space-y-1.5">
                    {activeWf?.required_fields.map((f) => (
                      <li key={f.name} className="flex items-center justify-between text-xs">
                        <span className="font-medium text-foreground">{f.label}</span>
                        <span className="font-mono text-[11px] text-muted-foreground">{f.type}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                <dl className="divide-y divide-border rounded-xl border border-border bg-background overflow-hidden text-xs">
                  <div className="flex justify-between px-3 py-2 gap-2">
                    <dt className="text-muted-foreground">Employee</dt>
                    <dd className="font-medium text-foreground text-right">
                      {result.requester || "—"}
                      {Boolean(result.extracted?.employee_id) && (
                        <span className="ml-1.5 font-mono text-[10px] text-primary bg-accent px-1.5 py-0.5 rounded">
                          {String(result.extracted.employee_id)}
                        </span>
                      )}
                    </dd>
                  </div>
                  <div className="flex justify-between px-3 py-2 gap-2">
                    <dt className="text-muted-foreground">Category</dt>
                    <dd className="font-medium text-foreground text-right">
                      {String(result.extracted?.request_category || result.workflow_name)}
                    </dd>
                  </div>
                  <div className="flex justify-between px-3 py-2 gap-2">
                    <dt className="text-muted-foreground">Item</dt>
                    <dd className="font-medium text-foreground text-right">{result.item || "—"}</dd>
                  </div>
                  <div className="flex justify-between px-3 py-2 gap-2">
                    <dt className="text-muted-foreground">Vendor</dt>
                    <dd className="font-medium text-foreground text-right">{result.vendor || "—"}</dd>
                  </div>
                  <div className="flex justify-between px-3 py-2 gap-2">
                    <dt className="text-muted-foreground">Amount</dt>
                    <dd className="font-semibold text-foreground tabular-nums">
                      {formatCurrency(result.amount, String(result.extracted?.currency || "USD"))}
                    </dd>
                  </div>
                  <div className="flex justify-between items-center px-3 py-2 gap-2">
                    <dt className="text-muted-foreground">Priority</dt>
                    <dd>{result.urgency ? <UrgencyBadge urgency={result.urgency} /> : "—"}</dd>
                  </div>
                  <div className="flex justify-between px-3 py-2 gap-2">
                    <dt className="text-muted-foreground">Department</dt>
                    <dd className="font-medium text-foreground text-right">{result.department || "—"}</dd>
                  </div>
                  <div className="flex justify-between px-3 py-2 gap-2">
                    <dt className="text-muted-foreground">Approval Level</dt>
                    <dd className="font-medium text-primary text-right">
                      {String(result.extracted?.required_approval_level || "Manager")}
                    </dd>
                  </div>
                </dl>
                <details className="rounded-xl border border-border bg-muted/40">
                  <summary className="cursor-pointer px-3 py-2 text-xs font-medium text-muted-foreground hover:text-foreground">
                    View raw JSON
                  </summary>
                  <pre className="overflow-x-auto px-3 pb-3 text-[11px] font-mono text-foreground leading-relaxed">
                    {JSON.stringify({ ...result.extracted, missing_fields: result.missing_fields }, null, 2)}
                  </pre>
                </details>
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-border bg-card p-5 space-y-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
              <ShieldCheck className="h-4 w-4 text-status-done" aria-hidden="true" />
              <span>Config-Driven Extensibility</span>
            </div>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Adding <span className="font-medium text-foreground">Vendor Onboarding</span> required zero code changes — just{" "}
              <span className="font-mono text-[11px] bg-muted px-1 py-0.5 rounded">workflows/vendor_onboarding.yaml</span> and{" "}
              <span className="font-mono text-[11px] bg-muted px-1 py-0.5 rounded">POL-007</span>.
            </p>
            <div className="flex items-center gap-1.5 text-xs text-status-done font-medium">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Both workflows live and queryable</span>
            </div>
          </div>
        </div>
      </div>

      <WhyModal
        open={whyOpen.open}
        title={whyOpen.title}
        subtitle={whyOpen.subtitle}
        decisions={whyOpen.decisions}
        onClose={() => setWhyOpen((prev) => ({ ...prev, open: false }))}
      />
    </div>
  );
}
