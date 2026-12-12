import React, { useEffect, useRef, useState } from "react";
import { ArrowRight, Bot, Loader2, MessageSquare, RefreshCw, Send, Sparkles, Trash2, User, X } from "lucide-react";
import { api } from "../services/api";
import type { AgentState } from "../types/api";
import type { PageKey } from "../components/Layout";

interface ChatbotWidgetProps {
  isOpen: boolean;
  onToggle: (open: boolean) => void;
  agentState: AgentState | null;
  onStateUpdated: (state: AgentState) => void;
  onNewSession?: () => void;
  onNavigate?: (page: PageKey) => void;
}

interface ChatItem {
  role: "user" | "assistant";
  content: string;
  sources?: string[];
  modeLabel?: string;
  configNotice?: string | null;
  links?: Array<{ label: string; page: string }>;
}

function renderFormattedText(text: string): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={idx} className="font-semibold">
        {part.slice(2, -2)}
      </strong>
    ) : (
      <React.Fragment key={idx}>{part}</React.Fragment>
    )
  );
}

const WELCOME_MSG: ChatItem = {
  role: "assistant",
  content:
    "Hello! I am the Employee Learning Assistant. Ask me naturally about your skills, skill gaps, course catalog (including React, Docker, ML, Cybersecurity, Leadership), prerequisites, budget, or learning progress.",
  modeLabel: "Dataset & Policy Grounded Advisory Assistant",
};

const DEFAULT_SUGGESTIONS = [
  "Why do I have these skill gaps?",
  "Which courses teach Machine Learning?",
  "What are the prerequisites for my courses?",
  "What is my learning progress?",
  "Explain my learning roadmap step by step",
];

export const ChatbotWidget: React.FC<ChatbotWidgetProps> = ({
  isOpen,
  onToggle,
  agentState,
  onStateUpdated,
  onNewSession,
  onNavigate,
}) => {
  const [messages, setMessages] = useState<ChatItem[]>([WELCOME_MSG]);
  const [suggestions, setSuggestions] = useState<string[]>(DEFAULT_SUGGESTIONS);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (agentState?.messages && agentState.messages.length > 0) {
      const restored: ChatItem[] = [
        WELCOME_MSG,
        ...agentState.messages.map((m) => ({
          role: m.role,
          content: m.content,
          sources: (m.metadata?.sources as string[]) || undefined,
        })),
      ];
      setMessages(restored);
    } else if (agentState && agentState.messages.length === 0) {
      setMessages([WELCOME_MSG]);
      setSuggestions(DEFAULT_SUGGESTIONS);
    }
  }, [agentState?.session_id]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isOpen]);

  const handleClearChat = async () => {
    setError(null);
    if (agentState?.session_id) {
      try {
        const res = await api.clearChat(agentState.session_id);
        onStateUpdated(res.state);
      } catch {
        // fallback to local clear if session not yet persisted
      }
    }
    setMessages([WELCOME_MSG]);
  };

  const sendMessage = async (textToSend?: string) => {
    const text = (textToSend ?? input).trim();
    if (!text || loading) return;

    setError(null);
    if (!textToSend) setInput("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setLoading(true);

    try {
      const res = await api.sendChat(agentState?.session_id ?? null, text);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.reply,
          sources: res.sources,
          modeLabel: res.mode_label,
          configNotice: res.config_notice,
          links: res.suggested_links,
        },
      ]);
      if (res.suggested_questions?.length) {
        setSuggestions(res.suggested_questions);
      }
      onStateUpdated(res.state);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Unable to reach advisory assistant.";
      setError(msg);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Error: ${msg}` },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      {!isOpen && (
        <button
          type="button"
          onClick={() => onToggle(true)}
          aria-label="Open Employee Learning Assistant"
          className="fixed bottom-5 right-5 z-40 flex items-center gap-2 rounded-full bg-navy-900 px-4 py-3 text-sm font-semibold text-white shadow-lg ring-2 ring-blue-400/40 transition hover:bg-navy-800"
        >
          <MessageSquare className="h-5 w-5 text-blue-300" />
          <span className="hidden sm:inline">Employee Learning Assistant</span>
        </button>
      )}

      {isOpen && (
        <div className="fixed bottom-4 right-4 z-50 flex h-[560px] w-[calc(100vw-2rem)] max-w-md flex-col overflow-hidden rounded-2xl border border-slate-300 bg-white shadow-2xl">
          {/* Header */}
          <div className="flex items-center justify-between bg-navy-900 px-4 py-3 text-white">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-500">
                <Bot className="h-4 w-4 text-white" />
              </div>
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold leading-tight">Employee Learning Assistant</p>
                <p className="truncate text-[11px] text-blue-200">
                  {agentState?.employee_id
                    ? `${agentState.employee_id} · ${agentState.target_role || "Role pending"}`
                    : "Dataset & Policy Grounded"}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={handleClearChat}
                title="Clear conversation"
                aria-label="Clear conversation"
                className="rounded-lg p-1.5 text-slate-300 hover:bg-navy-800 hover:text-white"
              >
                <Trash2 className="h-4 w-4" />
              </button>
              {onNewSession && (
                <button
                  type="button"
                  onClick={onNewSession}
                  title="New advisory session"
                  aria-label="New advisory session"
                  className="rounded-lg p-1.5 text-slate-300 hover:bg-navy-800 hover:text-white"
                >
                  <RefreshCw className="h-4 w-4" />
                </button>
              )}
              <button
                type="button"
                onClick={() => onToggle(false)}
                className="rounded-lg p-1 text-slate-300 hover:bg-navy-800 hover:text-white"
                aria-label="Close chat"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
          </div>

          {/* Messages */}
          <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50 p-4">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex gap-2 ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                {m.role === "assistant" && (
                  <div className="mt-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-navy-800 text-white">
                    <Sparkles className="h-3.5 w-3.5" />
                  </div>
                )}
                <div
                  className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed shadow-sm ${
                    m.role === "user"
                      ? "bg-navy-800 text-white"
                      : "border border-slate-200 bg-white text-slate-800"
                  }`}
                >
                  <p className="whitespace-pre-line">{renderFormattedText(m.content)}</p>

                  {m.links && m.links.length > 0 && onNavigate && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {m.links.map((lk) => (
                        <button
                          key={lk.page}
                          type="button"
                          onClick={() => onNavigate(lk.page as PageKey)}
                          className="inline-flex items-center gap-1 rounded-md border border-navy-200 bg-navy-50 px-2 py-0.5 text-[11px] font-semibold text-navy-800 hover:bg-navy-100"
                        >
                          {lk.label}
                          <ArrowRight className="h-3 w-3" />
                        </button>
                      ))}
                    </div>
                  )}

                  {m.sources && m.sources.length > 0 && (
                    <p className="mt-1.5 border-t border-slate-100 pt-1 text-[10px] text-slate-500">
                      Sources: {m.sources.join(", ")}
                    </p>
                  )}
                  {m.modeLabel && (
                    <p className="mt-0.5 text-[10px] text-blue-600">{m.modeLabel}</p>
                  )}
                  {m.configNotice && (
                    <p className="mt-0.5 text-[10px] text-slate-400">{m.configNotice}</p>
                  )}
                </div>
                {m.role === "user" && (
                  <div className="mt-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-blue-600 text-white">
                    <User className="h-3.5 w-3.5" />
                  </div>
                )}
              </div>
            ))}

            {loading && (
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Loader2 className="h-4 w-4 animate-spin text-navy-700" />
                <span>Consulting datasets and policy...</span>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Suggested Questions */}
          <div className="border-t border-slate-200 bg-white px-3 py-2">
            <div className="flex gap-1.5 overflow-x-auto pb-1">
              {suggestions.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => sendMessage(s)}
                  className="shrink-0 rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-[11px] font-medium text-navy-800 transition hover:bg-blue-100"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          {error && (
            <div className="bg-rose-50 px-3 py-1 text-[11px] text-rose-700">{error}</div>
          )}

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex items-center gap-2 border-t border-slate-200 bg-white p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask naturally about skills, courses, budget..."
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-navy-600 focus:outline-none"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="flex h-8 w-8 items-center justify-center rounded-lg bg-navy-800 text-white transition hover:bg-navy-700 disabled:opacity-50"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      )}
    </>
  );
};
