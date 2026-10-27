"use client";

import React, { useState, useEffect, useRef } from "react";
import {
  ShieldAlert,
  Cpu,
  Database,
  Flame,
  Award,
  Send,
  RefreshCw,
  Settings,
  Key,
  Check,
  ChevronDown,
  Sparkles,
  Layers,
  FileCode,
  Activity,
  CheckCircle2,
} from "lucide-react";

interface ProblemMeta {
  id: string;
  title: string;
  belt: string;
  difficulty: string;
  prompt: string;
}

interface Message {
  id: string;
  sender: "candidate" | "moderator" | "analyst" | "architect" | "skeptic" | "hiring_manager" | "system";
  text: string;
  timestamp: string;
}

interface RequirementsState {
  dau?: string;
  write_qps?: string;
  read_qps?: string;
  latency_sla?: string;
  storage_5yr?: string;
  functional?: string[];
}

const AGENTS = {
  analyst: {
    name: "Requirements Analyst",
    role: "Clarifying & Socratic Inquisitor",
    icon: Cpu,
    border: "border-sky-500/50",
    badge: "text-sky-400 bg-sky-950/70 border-sky-500/40",
    bubble: "bg-slate-900/90 border-sky-500/30 text-slate-100",
  },
  moderator: {
    name: "Moderator",
    role: "Gatekeeper & Stage Supervisor",
    icon: ShieldAlert,
    border: "border-amber-500/50",
    badge: "text-amber-400 bg-amber-950/70 border-amber-500/40",
    bubble: "bg-slate-900/90 border-amber-500/30 text-slate-100",
  },
  architect: {
    name: "Data Architect",
    role: "Storage, Sharding & CAP",
    icon: Database,
    border: "border-indigo-500/50",
    badge: "text-indigo-400 bg-indigo-950/70 border-indigo-500/40",
    bubble: "bg-slate-900/90 border-indigo-500/30 text-slate-100",
  },
  skeptic: {
    name: "Scalability Skeptic",
    role: "Chaos & Failure Modes",
    icon: Flame,
    border: "border-rose-500/50",
    badge: "text-rose-400 bg-rose-950/70 border-rose-500/40",
    bubble: "bg-slate-900/90 border-rose-500/30 text-slate-100",
  },
  hiring_manager: {
    name: "Hiring Manager",
    role: "Rubric & Scorecard",
    icon: Award,
    border: "border-emerald-500/50",
    badge: "text-emerald-400 bg-emerald-950/70 border-emerald-500/40",
    bubble: "bg-slate-900/90 border-emerald-500/30 text-slate-100",
  },
  candidate: {
    name: "Candidate (You)",
    role: "Software Architect",
    icon: Activity,
    border: "border-slate-700",
    badge: "text-cyan-400 bg-cyan-950/60 border-cyan-500/40",
    bubble: "bg-slate-800/90 border-slate-700 text-slate-100",
  },
  system: {
    name: "Dojo Announcer",
    role: "Session Event",
    icon: Sparkles,
    border: "border-slate-800",
    badge: "text-amber-300 bg-amber-950/40 border-amber-800/50",
    bubble: "bg-slate-900/60 border-slate-800 text-slate-300 text-xs",
  },
};

const STAGES = [
  { key: "CLARIFYING", label: "1. Clarifying", kanji: "始め", desc: "Scope, scale & functional specs" },
  { key: "HIGH_LEVEL", label: "2. High-Level", kanji: "構想", desc: "Core APIs, services & data flow" },
  { key: "DEEP_DIVE", label: "3. Deep Dive", kanji: "鍛錬", desc: "Partitioning, caches & bottlenecks" },
  { key: "WRAP_UP", label: "4. Wrap-Up", kanji: "結び", desc: "Failure modes & hiring decision" },
];

const BELT_COLORS: Record<string, string> = {
  white: "bg-slate-200 text-slate-900 border-slate-300",
  yellow: "bg-yellow-400 text-yellow-950 border-yellow-500",
  green: "bg-emerald-500 text-emerald-950 border-emerald-600",
  blue: "bg-sky-500 text-sky-950 border-sky-600",
  black: "bg-slate-900 text-white border-slate-700 shadow-sm shadow-slate-500/20",
};

const DEFAULT_WHITEBOARD_TEMPLATE = `+-------------------------------------------------------------+
|               CANDIDATE ARCHITECTURE WHITEBOARD             |
+-------------------------------------------------------------+
Client ---> [ DNS / Cloudflare CDN ]
                 |
                 v
         [ Load Balancer (HAProxy / ALB) ]
                 |
                 v
         [ API Gateway / Reverse Proxy ]
                 |
         +-------+-------+
         |               |
         v               v
  [ Service Node 1 ]   [ Service Node 2 ]
         |               |
         +-------+-------+
                 |
        +--------+--------+
        |                 |
        v                 v
[ Redis Cache ]     [ Sharded DB (PostgreSQL / DynamoDB) ]
`;

export default function DojoInterviewPage() {
  const [problems, setProblems] = useState<ProblemMeta[]>([
    {
      id: "url-shortener",
      title: "URL Shortener (TinyURL / Bitly)",
      belt: "yellow",
      difficulty: "beginner",
      prompt: "Design a URL shortener service like TinyURL or Bitly. Users submit a long URL and receive a short code; visiting redirects to destination.",
    },
    {
      id: "notification-service",
      title: "Notification Service (SMS/Email/Push)",
      belt: "green",
      difficulty: "medium",
      prompt: "Design a high-throughput notification delivery platform supporting SMS, Email, and Push with priority queues and rate limiting.",
    },
    {
      id: "news-feed",
      title: "Twitter-Scale News Feed",
      belt: "blue",
      difficulty: "hard",
      prompt: "Design a scalable social media feed service (Twitter/Facebook) with fanout-on-write/read and hybrid celebrity ranking.",
    },
  ]);

  const [selectedProblem, setSelectedProblem] = useState<string>("url-shortener");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [stage, setStage] = useState<string>("CLARIFYING");
  const [turnCount, setTurnCount] = useState<number>(0);
  const [activeSpeaker, setActiveSpeaker] = useState<string>("analyst");
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputMessage, setInputMessage] = useState<string>("");
  const [whiteboard, setWhiteboard] = useState<string>(DEFAULT_WHITEBOARD_TEMPLATE);
  const [requirements, setRequirements] = useState<RequirementsState>({
    dau: "100M+ DAU",
    write_qps: "~100 writes/sec (peak 300)",
    read_qps: "~1,000 redirects/sec (peak 3K)",
    latency_sla: "< 100ms p99",
    storage_5yr: "~3 TB total",
    functional: ["Shorten long URL to 7-char code", "Redirect with 301/302", "High availability (99.99%)"],
  });

  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [isConfigOpen, setIsConfigOpen] = useState<boolean>(false);
  const [activeTab, setActiveTab] = useState<"arena" | "whiteboard">("arena");

  // Config state
  const [configData, setConfigData] = useState({
    provider: "openrouter",
    model: "openai/gpt-4o-mini",
    baseUrl: "https://openrouter.ai/api/v1",
    apiKey: "",
    hasKey: true,
    maskedKey: "",
  });
  const [configSaved, setConfigSaved] = useState<boolean>(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto-scroll messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  // Load problems and config on mount
  useEffect(() => {
    fetchProblems();
    fetchConfig();
  }, []);

  const fetchProblems = async () => {
    try {
      const res = await fetch("/interview/problems");
      if (res.ok) {
        const data = await res.json();
        if (data.details && data.details.length > 0) {
          setProblems(data.details);
        }
      }
    } catch {
      // Keep defaults
    }
  };

  const fetchConfig = async () => {
    try {
      const res = await fetch("/api/config");
      if (res.ok) {
        const data = await res.json();
        setConfigData((prev) => ({
          ...prev,
          provider: data.provider || prev.provider,
          model: data.model || prev.model,
          baseUrl: data.base_url || prev.baseUrl,
          hasKey: !!data.has_key,
          maskedKey: data.masked_key || "",
        }));
      }
    } catch {
      // Keep defaults
    }
  };

  const saveConfig = async () => {
    try {
      const res = await fetch("/api/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          provider: configData.provider,
          api_key: configData.apiKey || undefined,
          model: configData.model,
          base_url: configData.baseUrl,
        }),
      });
      if (res.ok) {
        setConfigSaved(true);
        setTimeout(() => setConfigSaved(false), 2500);
        fetchConfig();
      }
    } catch (e) {
      console.error("Config save error:", e);
    }
  };

  const startInterview = async (probId: string = selectedProblem) => {
    setIsLoading(true);
    try {
      const res = await fetch("/interview/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ problem: probId }),
      });
      if (!res.ok) throw new Error("Failed to start session");
      const data = await res.json();

      setSessionId(data.session_id);
      setStage(data.state?.stage || "CLARIFYING");
      setTurnCount(data.state?.turnCount || 1);
      setActiveSpeaker(data.state?.lastSpeaker || "analyst");

      const openingMsg: Message = {
        id: "msg-0",
        sender: (data.state?.lastSpeaker as keyof typeof AGENTS) || "analyst",
        text: data.message,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };

      setMessages([openingMsg]);
    } catch (err) {
      console.error(err);
      const fallbackMsg: Message = {
        id: "msg-err",
        sender: "analyst",
        text: "🥋 Welcome to DesignDojo! Requirements Analyst here: Before we sketch any diagram, what are the core functional requirements and traffic estimates (DAU, write/read QPS) you anticipate?",
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };
      setMessages([fallbackMsg]);
    } finally {
      setIsLoading(false);
    }
  };

  // Auto start on first load if no session
  useEffect(() => {
    if (!sessionId && messages.length === 0) {
      startInterview("url-shortener");
    }
  }, []);

  const sendTurn = async (customMessage?: string) => {
    const textToSend = (customMessage ?? inputMessage).trim();
    if (!textToSend || isLoading) return;

    const userMsgId = `user-${Date.now()}`;
    const userMsg: Message = {
      id: userMsgId,
      sender: "candidate",
      text: textToSend,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };

    setMessages((prev) => [...prev, userMsg]);
    if (!customMessage) setInputMessage("");
    setIsLoading(true);

    try {
      const activeSession = sessionId || "demo-session";
      const res = await fetch("/interview/turn", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: activeSession,
          user_message: textToSend,
          whiteboard: whiteboard,
        }),
      });

      if (!res.ok) {
        throw new Error(`Turn failed with code ${res.status}`);
      }

      const data = await res.json();
      const speakerKey = (data.speaker as keyof typeof AGENTS) || "analyst";
      setActiveSpeaker(speakerKey);

      if (data.state) {
        setStage(data.state.stage);
        setTurnCount(data.state.turnCount);
        if (data.state.requirements) {
          setRequirements((prev) => ({
            ...prev,
            dau: data.state.requirements.scale_dau || prev.dau,
            write_qps: data.state.requirements.write_qps || prev.write_qps,
            read_qps: data.state.requirements.read_qps || prev.read_qps,
            latency_sla: data.state.requirements.latency_sla || prev.latency_sla,
            storage_5yr: data.state.requirements.storage_capacity || prev.storage_5yr,
          }));
        }
      }

      const agentMsg: Message = {
        id: `agent-${Date.now()}`,
        sender: speakerKey,
        text: data.response,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };

      setMessages((prev) => [...prev, agentMsg]);
    } catch (err) {
      console.error(err);
      const fallbackMsg: Message = {
        id: `err-${Date.now()}`,
        sender: "analyst",
        text: "⚡ [Analyst]: Let's lock down those numbers. What is your estimated read-to-write ratio (e.g. 10:1 or 100:1)? And what HTTP redirect code (301 vs 302) will you choose?",
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };
      setMessages((prev) => [...prev, fallbackMsg]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendTurn();
    }
  };

  const activeProblemObj = problems.find((p) => p.id === selectedProblem) || problems[0];
  const beltClass = BELT_COLORS[activeProblemObj?.belt || "yellow"] || BELT_COLORS.yellow;
  const ActiveAgent = AGENTS[activeSpeaker as keyof typeof AGENTS] || AGENTS.analyst;
  const ActiveAgentIcon = ActiveAgent.icon;

  return (
    <div className="flex flex-col h-screen max-h-screen bg-[#090d16] text-slate-100 font-sans selection:bg-sky-500/30 selection:text-white">
      {/* 1. TOP MONITOR BAR (The Dojo Kamidana) */}
      <header className="h-16 shrink-0 border-b border-slate-800/80 bg-slate-950/80 backdrop-blur px-4 sm:px-6 flex items-center justify-between gap-4 z-20">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <span className="text-xl">🥋</span>
            <div className="hidden sm:block">
              <span className="font-extrabold tracking-tight text-white text-lg">
                Design<span className="text-sky-400">Dojo</span>
              </span>
              <span className="text-[10px] text-slate-400 block -mt-1 font-mono uppercase tracking-wider">
                Arena
              </span>
            </div>
          </div>

          <div className="h-5 w-px bg-slate-800 mx-1 hidden sm:block" />

          {/* Problem Selector Dropdown */}
          <div className="relative inline-block">
            <select
              value={selectedProblem}
              onChange={(e) => {
                const nextProb = e.target.value;
                setSelectedProblem(nextProb);
                startInterview(nextProb);
              }}
              className="appearance-none bg-slate-900 border border-slate-700/80 text-xs text-slate-200 py-1.5 pl-3 pr-8 rounded-lg focus:outline-none focus:border-sky-500 cursor-pointer font-medium"
            >
              {problems.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>

          {/* Belt Tag */}
          <div
            className={`hidden md:inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-bold border uppercase tracking-wider ${beltClass}`}
          >
            {activeProblemObj?.belt} Belt
          </div>
        </div>

        {/* Stage Progression Pipeline */}
        <div className="hidden lg:flex items-center gap-2">
          {STAGES.map((s, idx) => {
            const isActive = stage === s.key;
            return (
              <React.Fragment key={s.key}>
                <div
                  className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-xs transition-all ${
                    isActive
                      ? "bg-sky-500/20 text-sky-300 border border-sky-400/50 shadow-sm shadow-sky-500/20 font-semibold"
                      : "text-slate-500 border border-transparent"
                  }`}
                >
                  <span className="text-[10px] opacity-75 font-mono">{s.kanji}</span>
                  <span>{s.label}</span>
                  {isActive && <span className="w-1.5 h-1.5 rounded-full bg-sky-400 animate-ping" />}
                </div>
                {idx < STAGES.length - 1 && <span className="text-slate-700 text-xs">➔</span>}
              </React.Fragment>
            );
          })}
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-2.5">
          <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-400 font-mono">
            <span>Turn:</span>
            <span className="font-bold text-sky-400">{turnCount}</span>
            <span className="text-slate-600">/20</span>
          </div>

          {/* Active Provider Pill */}
          <button
            onClick={() => setIsConfigOpen(true)}
            title="Configure AI Provider & API Key"
            className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700/80 text-xs text-slate-300 transition"
          >
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            <span className="font-mono capitalize text-[11px] hidden sm:inline">
              {configData.provider}
            </span>
            <Settings className="w-3.5 h-3.5 text-slate-400" />
          </button>

          {/* Restart Button */}
          <button
            onClick={() => startInterview()}
            title="Restart Interview"
            className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-400 hover:text-slate-200 transition"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* MOBILE TAB SWITCHER (< 1024px) */}
      <div className="lg:hidden flex border-b border-slate-800 bg-slate-950 px-4 py-2 gap-2 shrink-0">
        <button
          onClick={() => setActiveTab("arena")}
          className={`flex-1 py-1.5 text-xs font-semibold rounded-lg flex items-center justify-center gap-2 transition ${
            activeTab === "arena"
              ? "bg-sky-500/20 text-sky-300 border border-sky-500/40"
              : "text-slate-400 bg-slate-900/50"
          }`}
        >
          <Cpu className="w-3.5 h-3.5" /> 🥋 Sparring Arena
        </button>
        <button
          onClick={() => setActiveTab("whiteboard")}
          className={`flex-1 py-1.5 text-xs font-semibold rounded-lg flex items-center justify-center gap-2 transition ${
            activeTab === "whiteboard"
              ? "bg-sky-500/20 text-sky-300 border border-sky-500/40"
              : "text-slate-400 bg-slate-900/50"
          }`}
        >
          <FileCode className="w-3.5 h-3.5" /> 🗺️ Whiteboard & Specs
        </button>
      </div>

      {/* 2. THE TATAMI SPLIT MAIN BODY */}
      <div className="flex-1 flex overflow-hidden">
        {/* LEFT ARENA: The Panel Chat Stream (50% on desktop) */}
        <section
          className={`flex-1 flex flex-col h-full border-r border-slate-800/80 bg-gradient-to-b from-slate-950 via-[#0a0f1d] to-[#090d16] overflow-hidden ${
            activeTab === "whiteboard" ? "hidden lg:flex" : "flex"
          }`}
        >
          {/* Active Speaking Panel Avatar Row */}
          <div className="px-5 py-3 border-b border-slate-800/60 bg-slate-950/40 flex items-center justify-between shrink-0">
            <div className="flex items-center gap-2 overflow-x-auto py-1">
              {Object.entries(AGENTS)
                .filter(([k]) => k !== "candidate" && k !== "system")
                .map(([key, agent]) => {
                  const Icon = agent.icon;
                  const isCurrent = activeSpeaker === key;
                  return (
                    <div
                      key={key}
                      className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border transition-all ${
                        isCurrent
                          ? `${agent.badge} ring-1 ring-offset-1 ring-offset-slate-950 ring-sky-400 scale-105`
                          : "opacity-40 border-slate-800 text-slate-400 hover:opacity-75"
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      <span className="hidden sm:inline">{agent.name.split(" ")[0]}</span>
                    </div>
                  );
                })}
            </div>

            <div className="text-[11px] text-slate-500 font-mono hidden md:block">
              Stage: <span className="text-sky-400 font-bold">{stage}</span>
            </div>
          </div>

          {/* Conversation Messages Stream */}
          <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-6 space-y-5">
            {messages.map((m) => {
              const isCandidate = m.sender === "candidate";
              const isSystem = m.sender === "system";
              const agent = AGENTS[m.sender] || AGENTS.analyst;
              const Icon = agent.icon;

              if (isSystem) {
                return (
                  <div key={m.id} className="flex justify-center my-3">
                    <div className="px-4 py-1.5 rounded-full bg-slate-900 border border-slate-800 text-slate-400 text-xs flex items-center gap-2">
                      <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                      <span>{m.text}</span>
                    </div>
                  </div>
                );
              }

              return (
                <div
                  key={m.id}
                  className={`flex gap-3 max-w-3xl ${isCandidate ? "ml-auto flex-row-reverse" : "mr-auto"}`}
                >
                  {/* Persona Avatar */}
                  <div
                    className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 border mt-0.5 ${agent.badge}`}
                  >
                    <Icon className="w-4 h-4" />
                  </div>

                  {/* Message Bubble Card */}
                  <div className="flex flex-col gap-1 max-w-[85%] sm:max-w-xl">
                    <div
                      className={`flex items-center gap-2 text-[11px] ${
                        isCandidate ? "flex-row-reverse" : ""
                      }`}
                    >
                      <span className="font-semibold text-slate-300">{agent.name}</span>
                      <span className="text-[10px] text-slate-500 font-mono">{m.timestamp}</span>
                    </div>

                    <div
                      className={`p-4 rounded-2xl border text-sm leading-relaxed shadow-sm whitespace-pre-wrap ${agent.bubble}`}
                    >
                      {m.text}
                    </div>
                  </div>
                </div>
              );
            })}

            {/* Deliberating / Thinking State */}
            {isLoading && (
              <div className="flex items-center gap-3 mr-auto">
                <div
                  className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 border animate-pulse ${ActiveAgent.badge}`}
                >
                  <ActiveAgentIcon className="w-4 h-4" />
                </div>
                <div className="px-4 py-2.5 rounded-2xl bg-slate-900/90 border border-slate-800 text-xs text-slate-300 flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-sky-400 animate-ping" />
                  <span>
                    <strong className="text-sky-400">{ActiveAgent.name}</strong> is evaluating your
                    system design...
                  </span>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Quick Prompt Shortcuts Bar */}
          <div className="px-4 py-2 bg-slate-950/80 border-t border-slate-900 flex gap-2 overflow-x-auto shrink-0 scrollbar-none">
            {[
              "Clarify DAU and read/write ratio",
              "Estimate storage capacity for 5 years",
              "Propose Redis caching layer & sharding key",
              "Address single point of failure (HA failover)",
            ].map((shortcut) => (
              <button
                key={shortcut}
                onClick={() => sendTurn(shortcut)}
                disabled={isLoading}
                className="whitespace-nowrap px-3 py-1 rounded-full text-xs bg-slate-900 hover:bg-slate-800 text-slate-400 hover:text-sky-300 border border-slate-800 hover:border-sky-500/40 transition shrink-0 disabled:opacity-50"
              >
                + {shortcut}
              </button>
            ))}
          </div>

          {/* Sticky Bottom Input Bar */}
          <div className="p-4 bg-slate-950 border-t border-slate-800/80 shrink-0">
            <div className="relative flex items-end gap-2 bg-slate-900/90 border border-slate-700/80 rounded-2xl p-2.5 focus-within:border-sky-500 focus-within:ring-1 focus-within:ring-sky-500/30 transition shadow-lg">
              <textarea
                value={inputMessage}
                onChange={(e) => setInputMessage(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Defend your architecture, specify numbers, or answer the panel... (Enter to send)"
                rows={2}
                disabled={isLoading}
                className="w-full bg-transparent text-sm text-slate-100 placeholder-slate-500 focus:outline-none resize-none px-2 max-h-32"
              />

              <button
                onClick={() => sendTurn()}
                disabled={isLoading || !inputMessage.trim()}
                className="p-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 disabled:bg-slate-800 text-white disabled:text-slate-600 transition shrink-0 self-end"
                title="Send turn"
              >
                <Send className="w-4 h-4" />
              </button>
            </div>
            <div className="flex items-center justify-between text-[11px] text-slate-500 mt-2 px-1">
              <span>Shift+Enter for new line</span>
              <span className="font-mono">Interview Kata: {activeProblemObj?.title}</span>
            </div>
          </div>
        </section>

        {/* RIGHT ARENA: Architecture Whiteboard & Extracted Specs (50% on desktop) */}
        <section
          className={`flex-1 flex flex-col h-full bg-[#080c14] overflow-hidden ${
            activeTab === "arena" ? "hidden lg:flex" : "flex"
          }`}
        >
          {/* Requirements & Target Metrics Extraction Cards */}
          <div className="p-4 border-b border-slate-800/80 bg-slate-950/60 shrink-0">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Layers className="w-4 h-4 text-sky-400" />
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                  Panel System Requirements
                </h3>
              </div>
              <span className="text-[11px] font-mono text-emerald-400 bg-emerald-950/40 border border-emerald-800/50 px-2 py-0.5 rounded">
                Verified Extraction
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              <div className="p-2.5 rounded-xl bg-slate-900/60 border border-slate-800/80">
                <span className="text-[10px] text-slate-400 block font-mono">Scale / DAU</span>
                <span className="text-xs font-bold text-sky-400 font-mono mt-0.5 block">
                  {requirements.dau || "Pending"}
                </span>
              </div>
              <div className="p-2.5 rounded-xl bg-slate-900/60 border border-slate-800/80">
                <span className="text-[10px] text-slate-400 block font-mono">Write / Read QPS</span>
                <span className="text-xs font-bold text-amber-400 font-mono mt-0.5 block">
                  {requirements.write_qps || "Pending"}
                </span>
              </div>
              <div className="p-2.5 rounded-xl bg-slate-900/60 border border-slate-800/80">
                <span className="text-[10px] text-slate-400 block font-mono">Latency Target</span>
                <span className="text-xs font-bold text-emerald-400 font-mono mt-0.5 block">
                  {requirements.latency_sla || "Pending"}
                </span>
              </div>
              <div className="p-2.5 rounded-xl bg-slate-900/60 border border-slate-800/80">
                <span className="text-[10px] text-slate-400 block font-mono">5-Yr Storage</span>
                <span className="text-xs font-bold text-indigo-400 font-mono mt-0.5 block">
                  {requirements.storage_5yr || "Pending"}
                </span>
              </div>
            </div>

            {/* Core Functional List */}
            {requirements.functional && (
              <div className="mt-3 pt-3 border-t border-slate-800/60 flex flex-wrap gap-2">
                {requirements.functional.map((fn, idx) => (
                  <div
                    key={idx}
                    className="flex items-center gap-1.5 text-[11px] text-slate-300 bg-slate-900/80 border border-slate-800 px-2.5 py-1 rounded-md"
                  >
                    <CheckCircle2 className="w-3 h-3 text-sky-400 shrink-0" />
                    <span>{fn}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Candidate Whiteboard / Schema Scratchpad */}
          <div className="flex-1 flex flex-col p-4 overflow-hidden">
            <div className="flex items-center justify-between mb-2 shrink-0">
              <div className="flex items-center gap-2">
                <FileCode className="w-4 h-4 text-amber-400" />
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                  Candidate Whiteboard / Schema Scratchpad
                </h4>
              </div>
              <span className="text-[10px] text-slate-500 font-mono">
                Auto-synced with turn submissions
              </span>
            </div>

            <p className="text-xs text-slate-400 mb-2">
              Sketch your ASCII topology, API specs, database schemas, or sharding keys below. The
              panel inspects this whiteboard during your answers.
            </p>

            <textarea
              value={whiteboard}
              onChange={(e) => setWhiteboard(e.target.value)}
              className="flex-1 w-full bg-slate-950 border border-slate-800/80 rounded-xl p-3 font-mono text-xs text-sky-300/90 leading-relaxed focus:outline-none focus:border-sky-500/60 resize-none selection:bg-sky-500/40"
              spellCheck={false}
            />
          </div>
        </section>
      </div>

      {/* 3. SETTINGS & PROVIDER MODAL (BYOK) */}
      {isConfigOpen && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl flex flex-col gap-4 animate-in fade-in zoom-in-95 duration-150">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Settings className="w-5 h-5 text-sky-400" />
                <h3 className="font-bold text-base text-slate-100">LLM Provider & BYOK Setup</h3>
              </div>
              <button
                onClick={() => setIsConfigOpen(false)}
                className="text-slate-400 hover:text-white text-lg font-bold"
              >
                ✕
              </button>
            </div>

            <div className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block text-slate-300 font-semibold mb-1">AI Provider</label>
                <select
                  value={configData.provider}
                  onChange={(e) => {
                    const prov = e.target.value;
                    let defUrl = configData.baseUrl;
                    let defModel = configData.model;
                    if (prov === "openrouter") {
                      defUrl = "https://openrouter.ai/api/v1";
                      defModel = "openai/gpt-4o-mini";
                    } else if (prov === "openai") {
                      defUrl = "https://api.openai.com/v1";
                      defModel = "gpt-4o-mini";
                    } else if (prov === "anthropic") {
                      defModel = "claude-3-5-sonnet-20241022";
                    } else if (prov === "gemini") {
                      defModel = "gemini-1.5-flash";
                    } else if (prov === "groq") {
                      defUrl = "https://api.groq.com/openai/v1";
                      defModel = "llama-3.3-70b-versatile";
                    } else if (prov === "ollama") {
                      defUrl = "http://localhost:11434";
                      defModel = "qwen2.5-coder:7b";
                    }
                    setConfigData({
                      ...configData,
                      provider: prov,
                      baseUrl: defUrl,
                      model: defModel,
                    });
                  }}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2.5 text-slate-100 focus:outline-none focus:border-sky-500"
                >
                  <option value="openrouter">OpenRouter (Unified Multi-Model Wallet)</option>
                  <option value="openai">OpenAI (GPT-4o, GPT-4o-mini)</option>
                  <option value="anthropic">Anthropic (Claude 3.5 Sonnet / Haiku)</option>
                  <option value="gemini">Google Gemini (1.5 Flash / Pro)</option>
                  <option value="groq">Groq (Llama 3.3 70B High-Speed)</option>
                  <option value="ollama">Ollama (100% Free & Local Machine)</option>
                </select>
              </div>

              <div>
                <label className="block text-slate-300 font-semibold mb-1">
                  API Key {configData.provider === "ollama" && "(Optional for Ollama)"}
                </label>
                <div className="relative">
                  <input
                    type="password"
                    value={configData.apiKey}
                    onChange={(e) => setConfigData({ ...configData, apiKey: e.target.value })}
                    placeholder={
                      configData.maskedKey
                        ? `Current: ${configData.maskedKey}`
                        : "Enter API key (sk-...)"
                    }
                    className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2.5 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-sky-500 font-mono"
                  />
                  <Key className="w-4 h-4 text-slate-500 absolute right-3 top-1/2 -translate-y-1/2" />
                </div>
              </div>

              <div>
                <label className="block text-slate-300 font-semibold mb-1">Model Name</label>
                <input
                  type="text"
                  value={configData.model}
                  onChange={(e) => setConfigData({ ...configData, model: e.target.value })}
                  placeholder="e.g. openai/gpt-4o-mini or qwen2.5-coder:7b"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2.5 text-slate-100 focus:outline-none focus:border-sky-500 font-mono"
                />
              </div>

              <div>
                <label className="block text-slate-300 font-semibold mb-1">
                  Base URL / Endpoint
                </label>
                <input
                  type="text"
                  value={configData.baseUrl}
                  onChange={(e) => setConfigData({ ...configData, baseUrl: e.target.value })}
                  placeholder="https://openrouter.ai/api/v1"
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg p-2.5 text-slate-100 focus:outline-none focus:border-sky-500 font-mono"
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-2">
              <span className="text-[11px] text-slate-500">
                Saves to <code className="text-sky-400">~/.designdojo/config.json</code>
              </span>
              <button
                onClick={saveConfig}
                className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-white font-semibold text-xs transition"
              >
                {configSaved ? <Check className="w-4 h-4" /> : null}
                <span>{configSaved ? "Saved!" : "Save & Apply"}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
