import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

export type UserRole = "Employee" | "Manager" | "Finance" | "Procurement" | "Admin";

interface ToastItem {
  id: number;
  message: string;
  type: "success" | "error" | "info";
}

interface AppContextValue {
  role: UserRole;
  setRole: (role: UserRole) => void;
  roleActorName: string;
  toast: (message: string, type?: ToastItem["type"]) => void;
}

const ROLE_ACTORS: Record<UserRole, string> = {
  Employee: "Rahul Sharma (Employee)",
  Manager: "Rachel Meyer (Dept Manager)",
  Finance: "David Morales (Finance Controller)",
  Procurement: "Vikram Rao (Procurement Lead)",
  Admin: "Elena Vance (Administrator)",
};

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [role, setRoleState] = useState<UserRole>(() => {
    const saved = localStorage.getItem("flowsense_role") as UserRole | null;
    return saved && ["Employee", "Manager", "Finance", "Procurement", "Admin"].includes(saved) ? saved : "Admin";
  });
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const setRole = useCallback((next: UserRole) => {
    setRoleState(next);
    localStorage.setItem("flowsense_role", next);
  }, []);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback(
    (message: string, type: ToastItem["type"] = "info") => {
      const id = Date.now() + Math.floor(Math.random() * 1000);
      setToasts((prev) => [...prev.slice(-3), { id, message, type }]);
      setTimeout(() => dismiss(id), 4200);
    },
    [dismiss]
  );

  return (
    <AppContext.Provider value={{ role, setRole, roleActorName: ROLE_ACTORS[role], toast }}>
      {children}

      {/* Global Toast Container */}
      <div
        className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 max-w-sm w-[calc(100vw-2rem)] pointer-events-none print:hidden"
        aria-live="polite"
      >
        {toasts.map((t) => {
          const styles =
            t.type === "error"
              ? "border-status-delayed/40 bg-card text-status-delayed"
              : t.type === "success"
              ? "border-status-done/40 bg-card text-status-done"
              : "border-primary/30 bg-card text-foreground";
          const Icon =
            t.type === "error" ? AlertTriangle : t.type === "success" ? CheckCircle2 : Info;
          return (
            <div
              key={t.id}
              role={t.type === "error" ? "alert" : "status"}
              className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border px-3.5 py-3 shadow-lg text-xs font-medium ${styles}`}
            >
              <Icon className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
              <span className="flex-1 text-foreground leading-snug">{t.message}</span>
              <button
                type="button"
                onClick={() => dismiss(t.id)}
                aria-label="Dismiss notification"
                className="text-muted-foreground hover:text-foreground cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useAppContext must be used inside AppProvider");
  return ctx;
}
