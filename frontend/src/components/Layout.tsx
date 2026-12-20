import { useState, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertOctagon,
  BarChart3,
  BookOpen,
  Cpu,
  Database,
  FileSearch,
  FlaskConical,
  GitBranch,
  History,
  Inbox,
  Loader2,
  Menu,
  Play,
  PlusCircle,
  SlidersHorizontal,
  Sparkles,
  UserCog,
  X,
} from "lucide-react";
import type { HealthInfo } from "../types";
import { useAppContext, type UserRole } from "../contexts/AppContext";
import { NexoraLogo } from "./NexoraLogo";

interface LayoutProps {
  children: ReactNode;
  inboxCount: number;
  health: HealthInfo | null;
  demoLoading: boolean;
  onRunDemo: () => void;
}

const CORE_NAV = [
  { to: "/hackathon-inbox", label: "Hackathon Inbox (31)", Icon: Inbox },
  { to: "/command-center", label: "AI Command Center", Icon: Cpu },
  { to: "/", label: "Submit Request", Icon: PlusCircle, end: true },
  { to: "/inbox", label: "Approver Inbox", Icon: Inbox, badge: true },
  { to: "/visualizer", label: "Workflow Visualizer", Icon: GitBranch },
  { to: "/escalations", label: "Escalation Center", Icon: AlertOctagon },
  { to: "/simulator", label: "What-if Simulator", Icon: SlidersHorizontal },
];

const OPS_NAV = [
  { to: "/history", label: "Execution History", Icon: History },
  { to: "/audit", label: "Audit Log", Icon: FileSearch },
  { to: "/insights", label: "Insights", Icon: BarChart3 },
  { to: "/policies", label: "Policy Explorer", Icon: BookOpen },
  { to: "/database", label: "Live Database", Icon: Database },
];

const ROLES: UserRole[] = ["Employee", "Manager", "Finance", "Procurement", "Admin"];

export function Layout({ children, inboxCount, health, demoLoading, onRunDemo }: LayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();
  const { role, setRole, toast } = useAppContext();

  const handleRoleChange = (next: UserRole) => {
    setRole(next);
    toast(`Switched role to ${next}. Permissions & Inbox updated.`, "info");
  };

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center justify-between rounded-xl px-3 py-2 text-[13px] font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
      isActive
        ? "bg-primary text-primary-foreground shadow-[0_4px_14px_rgba(99,91,255,0.35)]"
        : "text-sidebar-muted hover:bg-sidebar-border hover:text-sidebar-foreground"
    }`;

  const sidebarContent = (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      {/* Brand Identity */}
      <div className="flex items-center justify-between px-4 py-4 border-b border-sidebar-border">
        <button
          type="button"
          onClick={() => {
            navigate("/");
            setMobileOpen(false);
          }}
          className="text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-lg cursor-pointer"
          aria-label="Go to NEXORA AI home"
        >
          <NexoraLogo />
        </button>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation menu"
          className="lg:hidden rounded-lg p-1.5 text-sidebar-muted hover:text-sidebar-foreground hover:bg-sidebar-border"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Company Workspace Pill */}
      <div className="px-3 pt-3 pb-1">
        <div className="rounded-lg bg-sidebar-border/60 border border-sidebar-border px-3 py-2 flex items-center justify-between">
          <div>
            <p className="text-[11px] font-semibold text-sidebar-foreground leading-none">Meridian Components</p>
            <p className="text-[10px] text-sidebar-muted mt-0.5">CodeBharat PS2 · Mock Kit</p>
          </div>
          <span className="h-2 w-2 rounded-full bg-cyan" title="Workspace Online" />
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-2 space-y-4" aria-label="Primary navigation">
        <div className="space-y-1">
          <p className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-sidebar-muted/70">
            Orchestration
          </p>
          {CORE_NAV.map(({ to, label, Icon, end, badge }) => (
            <NavLink key={to} to={to} end={end} onClick={() => setMobileOpen(false)} className={navLinkClass}>
              <span className="flex items-center gap-2.5 truncate">
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span className="truncate">{label}</span>
              </span>
              {badge && inboxCount > 0 && (
                <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-status-delayed text-primary-foreground px-1.5 py-0.5 text-[10px] font-semibold tabular-nums">
                  {inboxCount}
                </span>
              )}
            </NavLink>
          ))}
        </div>

        <div className="space-y-1">
          <p className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-sidebar-muted/70">
            Governance &amp; Intelligence
          </p>
          {OPS_NAV.map(({ to, label, Icon }) => (
            <NavLink key={to} to={to} onClick={() => setMobileOpen(false)} className={navLinkClass}>
              <span className="flex items-center gap-2.5 truncate">
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span className="truncate">{label}</span>
              </span>
            </NavLink>
          ))}
        </div>
      </nav>

      {/* AI Operations Status */}
      <div className="border-t border-sidebar-border p-3.5 space-y-2">
        <div className="rounded-xl border border-sidebar-border bg-sidebar-border/50 p-3">
          <div className="flex items-center gap-2 text-[11px] font-semibold text-sidebar-foreground">
            <Sparkles className="h-3.5 w-3.5 text-cyan shrink-0" aria-hidden="true" />
            <span className="truncate">
              {health?.groq_configured
                ? `Groq Live (${health.groq_model})`
                : health?.gemini_configured
                ? `Gemini (${health.gemini_model})`
                : "Local NLP Fallback"}
            </span>
          </div>
          <p className="mt-1 text-[10px] text-sidebar-muted leading-snug">
            {health
              ? `${health.workflows_loaded.length} YAML workflows · ${health.policies_loaded} policies active`
              : "Connecting to backend…"}
          </p>
        </div>
        <div className="flex items-center gap-2 px-1 text-[10px] text-sidebar-muted">
          <Activity className="h-3 w-3 text-cyan" aria-hidden="true" />
          <span>Human-in-the-Loop Governance (POL-006)</span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-background text-foreground flex">
      <aside className="hidden lg:block lg:w-64 lg:shrink-0 lg:sticky lg:top-0 lg:h-screen border-r border-sidebar-border print:hidden">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex print:hidden">
          <div className="fixed inset-0 bg-sidebar/60 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
          <aside className="relative w-72 max-w-[85vw] h-full shadow-2xl">{sidebarContent}</aside>
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 flex min-h-16 items-center justify-between gap-2 sm:gap-3 border-b border-border bg-card/90 backdrop-blur-md px-3 sm:px-6 lg:px-8 py-2 print:hidden">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 min-w-0">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-status-waiting/35 bg-status-waiting-bg px-2.5 py-1 text-[11px] font-semibold text-status-waiting whitespace-nowrap">
                <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Mock Environment</span>
              </span>
              <span className="hidden xl:inline-flex items-center gap-1.5 rounded-full border border-cyan/30 bg-cyan/10 px-2.5 py-1 text-[11px] font-semibold text-foreground whitespace-nowrap">
                <Sparkles className="h-3 w-3 text-cyan" />
                {health?.groq_configured ? "AI Ops: Groq Ready" : "AI Ops: Local NLP"}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <label className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-background px-2 sm:px-2.5 py-1.5 text-xs">
              <UserCog className="h-3.5 w-3.5 text-primary shrink-0" aria-hidden="true" />
              <span className="hidden sm:inline text-muted-foreground">Role:</span>
              <select
                value={role}
                onChange={(e) => handleRoleChange(e.target.value as UserRole)}
                aria-label="Switch active demo role"
                className="bg-transparent font-semibold text-foreground focus:outline-none cursor-pointer pr-1"
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </label>

            <button
              type="button"
              onClick={onRunDemo}
              disabled={demoLoading}
              aria-label="Run live demo scenario with delayed Finance approval"
              className="inline-flex items-center gap-1.5 sm:gap-2 rounded-xl bg-primary px-3 sm:px-4 py-2 text-xs sm:text-sm font-semibold text-primary-foreground shadow-sm hover:opacity-95 active:scale-[0.98] transition-all cursor-pointer whitespace-nowrap disabled:opacity-60"
            >
              {demoLoading ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Play className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
              )}
              <span className="hidden sm:inline">{demoLoading ? "Running Demo…" : "Run Demo"}</span>
              <span className="sm:hidden">{demoLoading ? "…" : "Demo"}</span>
            </button>
          </div>
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
