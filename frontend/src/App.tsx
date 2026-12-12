import React, { useCallback, useEffect, useState } from "react";
import { api } from "./services/api";
import type { AgentState, DatasetStatusResponse } from "./types/api";
import { Layout, type PageKey } from "./components/Layout";
import { LandingPage } from "./pages/LandingPage";
import { DashboardPage } from "./dashboard/DashboardPage";
import { EmployeeFormPage } from "./pages/EmployeeFormPage";
import { SkillGapPage } from "./pages/SkillGapPage";
import { CourseCatalogPage } from "./pages/CourseCatalogPage";
import { PrerequisitesPage } from "./pages/PrerequisitesPage";
import { ConstraintsPage } from "./pages/ConstraintsPage";
import { RoadmapPage } from "./pages/RoadmapPage";
import { HelpPage } from "./pages/HelpPage";
import { ChatbotWidget } from "./chatbot/ChatbotWidget";

const SESSION_STORAGE_KEY = "elpa_session_id";

export type SessionStatus = "Initializing" | "Ready" | "Processing" | "Completed" | "Failed";

export interface ToastMessage {
  type: "success" | "error";
  message: string;
}

export function App() {
  const [activePage, setActivePage] = useState<PageKey>("home");
  const [datasetStatus, setDatasetStatus] = useState<DatasetStatusResponse | null>(null);
  const [agentState, setAgentState] = useState<AgentState | null>(null);
  const [sessionStatus, setSessionStatus] = useState<SessionStatus>("Initializing");
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const [chatOpen, setChatOpen] = useState(false);

  const showToast = useCallback((type: "success" | "error", message: string) => {
    setToast({ type, message });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 5000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const initializeApp = useCallback(async () => {
    setSessionStatus("Initializing");
    setConnectionError(null);
    try {
      const ds = await api.getDatasetStatus();
      setDatasetStatus(ds);

      const existingSid = localStorage.getItem(SESSION_STORAGE_KEY);
      let session: AgentState;
      if (existingSid) {
        try {
          session = await api.getSession(existingSid);
        } catch {
          session = await api.createNewSession();
        }
      } else {
        session = await api.createNewSession();
      }
      localStorage.setItem(SESSION_STORAGE_KEY, session.session_id);
      setAgentState(session);
      setSessionStatus(
        session.current_workflow_stage === "completed"
          ? "Completed"
          : session.session_status || "Ready"
      );
    } catch (err: unknown) {
      const msg =
        err instanceof Error
          ? err.message
          : "Unable to initialize advisory session with backend.";
      setConnectionError(msg);
      setSessionStatus("Failed");
    }
  }, []);

  useEffect(() => {
    initializeApp();
  }, [initializeApp]);

  const handleStateUpdated = (next: AgentState) => {
    localStorage.setItem(SESSION_STORAGE_KEY, next.session_id);
    setAgentState(next);
    setConnectionError(null);
    if (next.current_workflow_stage === "completed") {
      setSessionStatus("Completed");
    } else if (next.current_workflow_stage === "error") {
      setSessionStatus("Failed");
    } else {
      setSessionStatus(next.session_status || "Ready");
    }
  };

  const handleNewSession = async () => {
    setSessionStatus("Processing");
    setConnectionError(null);
    try {
      const fresh = agentState?.session_id
        ? await api.resetSession(agentState.session_id)
        : await api.createNewSession();
      localStorage.setItem(SESSION_STORAGE_KEY, fresh.session_id);
      setAgentState(fresh);
      setSessionStatus("Ready");
      showToast("success", `Started new advisory session (${fresh.session_id}).`);
      setActivePage("profile");
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to start new session.";
      setConnectionError(msg);
      setSessionStatus("Failed");
    }
  };

  const renderPage = () => {
    switch (activePage) {
      case "home":
        return <LandingPage datasetStatus={datasetStatus} onNavigate={setActivePage} />;
      case "dashboard":
        return (
          <DashboardPage
            agentState={agentState}
            onStateUpdated={handleStateUpdated}
            onNavigate={setActivePage}
            onToast={showToast}
          />
        );
      case "profile":
        return (
          <EmployeeFormPage
            datasetStatus={datasetStatus}
            agentState={agentState}
            onStateUpdated={handleStateUpdated}
            onProcessingChange={(busy) => {
              if (busy) {
                setSessionStatus("Processing");
              } else {
                setSessionStatus((prev) => (prev === "Processing" ? "Ready" : prev));
              }
            }}
            onNavigate={setActivePage}
          />
        );
      case "skill-gap":
        return <SkillGapPage agentState={agentState} onNavigate={setActivePage} />;
      case "courses":
        return (
          <CourseCatalogPage
            agentState={agentState}
            onStateUpdated={handleStateUpdated}
            onNavigate={setActivePage}
            onToast={showToast}
          />
        );
      case "prerequisites":
        return <PrerequisitesPage agentState={agentState} onNavigate={setActivePage} />;
      case "constraints":
        return <ConstraintsPage agentState={agentState} onNavigate={setActivePage} />;
      case "roadmap":
        return (
          <RoadmapPage
            agentState={agentState}
            onStateUpdated={handleStateUpdated}
            onNavigate={setActivePage}
            onToast={showToast}
          />
        );
      case "help":
        return <HelpPage datasetStatus={datasetStatus} />;
    }
  };

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      agentState={agentState}
      sessionStatus={sessionStatus}
      connectionError={connectionError}
      toast={toast}
      onDismissToast={() => setToast(null)}
      onRetryConnection={initializeApp}
      onNewSession={handleNewSession}
      onOpenChat={() => setChatOpen(true)}
    >
      {renderPage()}
      <ChatbotWidget
        isOpen={chatOpen}
        onToggle={setChatOpen}
        agentState={agentState}
        onStateUpdated={handleStateUpdated}
        onNewSession={handleNewSession}
        onNavigate={setActivePage}
      />
    </Layout>
  );
}

export default App;
