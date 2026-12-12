import React, { useState } from "react";
import {
  Award,
  BarChart3,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  Clock,
  Compass,
  HelpCircle,
  Home,
  LayoutDashboard,
  Menu,
  RefreshCw,
  ShieldCheck,
  UserCheck,
  X,
} from "lucide-react";
import type { AgentState } from "../types/api";
import type { SessionStatus, ToastMessage } from "../App";
import { StatusBadge } from "./StatusBadge";

export type PageKey =
  | "home"
  | "dashboard"
  | "profile"
  | "skill-gap"
  | "courses"
  | "prerequisites"
  | "constraints"
  | "roadmap"
  | "help";

interface LayoutProps {
  activePage: PageKey;
  onNavigate: (page: PageKey) => void;
  agentState: AgentState | null;
  sessionStatus: SessionStatus;
  connectionError: string | null;
  toast: ToastMessage | null;
  onDismissToast: () => void;
  onRetryConnection: () => void;
  onNewSession: () => void;
  onOpenChat: () => void;
  children: React.ReactNode;
}

const NAV_ITEMS: Array<{ key: PageKey; label: string; icon: React.FC<{ className?: string }> }> = [
  { key: "home", label: "Home", icon: Home },
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { key: "profile", label: "Employee Profile", icon: UserCheck },
  { key: "skill-gap", label: "Skill Gap Analysis", icon: BarChart3 },
  { key: "courses", label: "Course Catalog", icon: BookOpen },
  { key: "prerequisites", label: "Prerequisites", icon: ShieldCheck },
  { key: "constraints", label: "Time & Budget", icon: Clock },
  { key: "roadmap", label: "Learning Roadmap", icon: Compass },
  { key: "help", label: "Help & How It Works", icon: HelpCircle },
];

export const Layout: React.FC<LayoutProps> = ({
  activePage,
  onNavigate,
  agentState,
  sessionStatus,
  connectionError,
  toast,
  onDismissToast,
  onRetryConnection,
  onNewSession,
  onOpenChat,
  children,
}) => {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [confirmNewSessionOpen, setConfirmNewSessionOpen] = useState(false);

  const activeNavLabel = NAV_ITEMS.find((n) => n.key === activePage)?.label || "Home";

  const handleRequestNewSession = () => {
    if (agentState?.employee_id || (agentState?.messages?.length ?? 0) > 0) {
      setConfirmNewSessionOpen(true);
    } else {
      onNewSession();
    }
  };

  const handleNav = (key: PageKey) => {
    onNavigate(key);
    setMobileOpen(false);
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-navy-950 text-slate-100">
      <div className="flex items-center gap-3 border-b border-navy-800 px-5 py-4">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-500 text-white shadow-sm">
          <Award className="h-5 w-5" />
        </div>
        <div>
          <p className="text-sm font-semibold leading-tight text-white">Learning Path</p>
          <p className="text-[11px] text-blue-300">Corporate L&D Advisory</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map(({ key, label, icon: Icon }) => {
          const active = activePage === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => handleNav(key)}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-medium transition ${
                active
                  ? "bg-navy-800 text-white shadow-sm ring-1 ring-blue-400/30"
                  : "text-slate-300 hover:bg-navy-900 hover:text-white"
              }`}
            >
              <Icon className={`h-4 w-4 shrink-0 ${active ? "text-blue-400" : "text-slate-400"}`} />
              <span>{label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-navy-800 p-4">
        <div className="rounded-lg bg-navy-900/80 p-3 text-xs text-slate-300">
          <div className="flex items-center justify-between gap-2">
            <p className="font-semibold text-white">Active Advisory Session</p>
            <StatusBadge
              variant={
                sessionStatus === "Completed"
                  ? "emerald"
                  : sessionStatus === "Ready"
                  ? "blue"
                  : sessionStatus === "Failed"
                  ? "rose"
                  : "amber"
              }
            >
              {sessionStatus}
            </StatusBadge>
          </div>
          <p className="mt-1 truncate text-blue-300">
            {agentState?.session_id || (sessionStatus === "Failed" ? "Session unavailable" : "Connecting...")}
          </p>
          {agentState?.employee_id && (
            <p className="mt-1 flex items-center gap-1 text-emerald-300">
              <CheckCircle2 className="h-3.5 w-3.5" />
              {agentState.employee_id} · {agentState.target_role || "Role pending"}
            </p>
          )}
          <button
            type="button"
            onClick={handleRequestNewSession}
            title="Reset advisory context and start a fresh session"
            className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-md border border-navy-700 bg-navy-800 px-2.5 py-1.5 text-xs font-medium text-white transition hover:bg-navy-700"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Start New Session
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/60" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 w-64 max-w-full">{sidebarContent}</div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(!mobileOpen)}
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label="Toggle navigation"
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <div>
              <div className="flex items-center gap-1.5 text-xs text-slate-500">
                <button
                  type="button"
                  onClick={() => onNavigate("home")}
                  className="hover:text-navy-800 hover:underline"
                >
                  Home
                </button>
                {activePage !== "home" && (
                  <>
                    <ChevronRight className="h-3 w-3 text-slate-400" />
                    <span className="font-medium text-navy-800">{activeNavLabel}</span>
                  </>
                )}
              </div>
              <h1 className="text-base font-semibold text-navy-900 sm:text-lg">
                Employee Learning Path Advisory Agent
              </h1>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            {agentState?.employee_id ? (
              <StatusBadge variant="blue">
                {agentState.employee_id}
                {agentState.target_role ? ` → ${agentState.target_role}` : ""}
              </StatusBadge>
            ) : (
              <StatusBadge variant="slate">No employee selected</StatusBadge>
            )}
            {agentState?.route_taken && agentState.route_taken !== "pending" && (
              <span className="hidden sm:inline-flex">
                <StatusBadge
                  variant={
                    agentState.route_taken === "full_roadmap"
                      ? "emerald"
                      : agentState.route_taken === "reduced_roadmap"
                      ? "amber"
                      : "blue"
                  }
                >
                  {agentState.route_taken.replace(/_/g, " ")}
                </StatusBadge>
              </span>
            )}
            <button
              type="button"
              onClick={onOpenChat}
              className="rounded-lg bg-navy-800 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-navy-700"
            >
              Ask Assistant
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          {toast && (
            <div
              className={`mb-4 flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-xs font-medium shadow-sm ${
                toast.type === "error"
                  ? "border-rose-200 bg-rose-50 text-rose-800"
                  : "border-emerald-200 bg-emerald-50 text-emerald-800"
              }`}
            >
              <span>{toast.message}</span>
              <button type="button" onClick={onDismissToast} className="rounded p-0.5 hover:bg-black/5">
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
          {connectionError && (
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
              <div>
                <p className="font-semibold">Backend Connection Error ({sessionStatus})</p>
                <p className="text-xs text-rose-700">{connectionError}</p>
              </div>
              <button
                type="button"
                onClick={onRetryConnection}
                className="rounded-lg bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-600"
              >
                Retry Connection
              </button>
            </div>
          )}
          {children}
        </main>

        <footer className="border-t border-slate-200 bg-white px-6 py-4 text-xs text-slate-500">
          <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-2 sm:flex-row sm:items-center">
            <p>Employee Learning Path Advisory Agent · Corporate Learning &amp; Development Platform</p>
            <p>Advisory only · Decisions &amp; enrolments require employee and manager confirmation</p>
          </div>
        </footer>
      </div>

      {/* Confirmation Dialog for Starting a New Session */}
      {confirmNewSessionOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-xl">
            <h3 className="text-base font-bold text-navy-900">Start a New Advisory Session?</h3>
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              This will clear the current employee selection, custom added courses, and chat history in your active
              session ({agentState?.session_id}). Saved plans remain in the audit log.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmNewSessionOpen(false)}
                className="rounded-lg border border-slate-300 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  setConfirmNewSessionOpen(false);
                  onNewSession();
                }}
                className="rounded-lg bg-navy-800 px-3.5 py-2 text-xs font-semibold text-white hover:bg-navy-700"
              >
                Confirm New Session
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
