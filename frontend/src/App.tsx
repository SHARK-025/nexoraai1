import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { api } from "./api";
import type { HealthInfo, WorkflowDefinition } from "./types";
import { Layout } from "./components/Layout";
import { SubmitRequestPage } from "./pages/SubmitRequestPage";
import { WorkflowTimelinePage } from "./pages/WorkflowTimelinePage";
import { ApproverInboxPage } from "./pages/ApproverInboxPage";
import { ExecutionHistoryPage } from "./pages/ExecutionHistoryPage";
import { InsightsPage } from "./pages/InsightsPage";
import { PolicyExplorerPage } from "./pages/PolicyExplorerPage";
import { AuditLogPage } from "./pages/AuditLogPage";
import { CommandCenterPage } from "./pages/CommandCenterPage";
import { WorkflowVisualizerPage } from "./pages/WorkflowVisualizerPage";
import { EscalationCenterPage } from "./pages/EscalationCenterPage";
import { WhatIfSimulatorPage } from "./pages/WhatIfSimulatorPage";
import { HackathonInboxPage } from "./pages/HackathonInboxPage";
import { DatabaseExplorerPage } from "./pages/DatabaseExplorerPage";
import { AppProvider, useAppContext } from "./contexts/AppContext";

function AppShell() {
  const navigate = useNavigate();
  const { role, toast } = useAppContext();
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [workflows, setWorkflows] = useState<WorkflowDefinition[]>([]);
  const [inboxCount, setInboxCount] = useState(0);
  const [bootError, setBootError] = useState<string | null>(null);
  const [demoLoading, setDemoLoading] = useState(false);

  const refreshCounts = useCallback(async () => {
    try {
      const inbox = await api.getInbox(role);
      setInboxCount(inbox.count);
    } catch {
      // ignore transient polling errors
    }
  }, [role]);

  const bootstrap = useCallback(async () => {
    setBootError(null);
    try {
      const [h, w, inbox] = await Promise.all([api.health(), api.listWorkflows(), api.getInbox(role)]);
      setHealth(h);
      setWorkflows(w.workflows);
      setInboxCount(inbox.count);
    } catch (err) {
      const msg =
        err instanceof Error
          ? `${err.message}. Make sure the FastAPI backend is running on http://localhost:8000.`
          : "Cannot reach FlowSense backend.";
      setBootError(msg);
      toast(msg, "error");
    }
  }, [role, toast]);

  useEffect(() => {
    bootstrap();
  }, [bootstrap]);

  const handleRunDemo = async () => {
    setDemoLoading(true);
    try {
      const demoReq = await api.runDemo();
      await refreshCounts();
      toast(`Demo launched: ${demoReq.id} (delayed at Finance Controller Approval)`, "info");
      navigate(`/requests/${demoReq.id}`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to run demo";
      setBootError(msg);
      toast(msg, "error");
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <Layout
      inboxCount={inboxCount}
      health={health}
      demoLoading={demoLoading}
      onRunDemo={handleRunDemo}
    >
      {bootError && (
        <div
          role="alert"
          className="mb-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl border border-status-delayed/30 bg-status-delayed-bg px-4 py-3 text-xs text-status-delayed"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{bootError}</span>
          </div>
          <button
            type="button"
            onClick={bootstrap}
            className="inline-flex w-fit items-center gap-1.5 rounded-lg bg-card border border-status-delayed/30 px-3 py-1.5 font-semibold text-foreground hover:bg-muted cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      )}

      <Routes>
        <Route path="/hackathon-inbox" element={<HackathonInboxPage />} />
        <Route path="/database" element={<DatabaseExplorerPage />} />
        <Route path="/command-center" element={<CommandCenterPage />} />
        <Route
          path="/"
          element={<SubmitRequestPage workflows={workflows} onDataChanged={refreshCounts} />}
        />
        <Route path="/visualizer" element={<WorkflowVisualizerPage />} />
        <Route path="/escalations" element={<EscalationCenterPage />} />
        <Route path="/simulator" element={<WhatIfSimulatorPage />} />
        <Route
          path="/requests/:id"
          element={<WorkflowTimelinePage onDataChanged={refreshCounts} />}
        />
        <Route
          path="/inbox"
          element={<ApproverInboxPage onDataChanged={refreshCounts} />}
        />
        <Route
          path="/history"
          element={<ExecutionHistoryPage workflows={workflows} />}
        />
        <Route path="/audit" element={<AuditLogPage />} />
        <Route
          path="/insights"
          element={<InsightsPage workflows={workflows} />}
        />
        <Route
          path="/policies"
          element={<PolicyExplorerPage workflows={workflows} />}
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppProvider>
        <AppShell />
      </AppProvider>
    </BrowserRouter>
  );
}
