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
  FileJson,
  Trash2,
  Search,
  Zap,
  Clock,
  Sliders,
  Copy,
} from "lucide-react";

interface ProblemMeta {
  id: string;
  title: string;
  belt: string;
  floor_belt?: string;
  ceiling_belt?: string;
  belt_range?: { floor: string; ceiling: string };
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

interface TraceSummary {
  trace_id: string;
  session_id: string;
  turn_number: number;
  problem_id: string;
  stage: string;
  created_at: string;
  duration_ms: number;
  status: string;
  active_speaker: string;
  model: string;
  provider: string;
  total_tokens: number;
  prompt_tokens: number;
  completion_tokens: number;
  user_message: string;
  response_preview: string;
}

interface SpanEvent {
  timestamp: string;
  name: string;
  attributes: Record<string, any>;
}

interface SpanDetail {
  span_id: string;
  trace_id: string;
  parent_span_id?: string | null;
  name: string;
  start_time: string;
  end_time?: string;
  duration_ms: number;
  status: string;
  error_message?: string;
  attributes: Record<string, any>;
  events: SpanEvent[];
}

interface TraceDetail extends TraceSummary {
  spans: SpanDetail[];
  error_message?: string;
}

interface TraceStats {
  total_traces: number;
  error_count: number;
  success_rate: number;
  avg_duration_ms: number;
  total_tokens: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  speakers: Record<string, number>;
  providers: Record<string, number>;
  db_location: string;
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
      belt: "white",
      floor_belt: "white",
      ceiling_belt: "green",
      belt_range: { floor: "white", ceiling: "green" },
      difficulty: "beginner",
      prompt: "Design a URL shortener service like TinyURL or Bitly. Users submit a long URL and receive a short code; visiting redirects to destination.",
    },
    {
      id: "notification-service",
      title: "Notification Service (SMS/Email/Push)",
      belt: "green",
      floor_belt: "yellow",
      ceiling_belt: "blue",
      belt_range: { floor: "yellow", ceiling: "blue" },
      difficulty: "intermediate",
      prompt: "Design a high-throughput notification delivery platform supporting SMS, Email, and Push with priority queues and rate limiting.",
    },
    {
      id: "news-feed",
      title: "Twitter-Scale News Feed",
      belt: "blue",
      floor_belt: "yellow",
      ceiling_belt: "black",
      belt_range: { floor: "yellow", ceiling: "black" },
      difficulty: "advanced",
      prompt: "Design a scalable social media feed service (Twitter/Facebook) with fanout-on-write/read and hybrid celebrity ranking.",
    },
  ]);

  const [selectedProblem, setSelectedProblem] = useState<string>("url-shortener");
  const [selectedBelt, setSelectedBelt] = useState<string>("");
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

  // Observability & Tracing state
  const [isObservabilityOpen, setIsObservabilityOpen] = useState<boolean>(false);
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [traceStats, setTraceStats] = useState<TraceStats | null>(null);
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const [selectedTraceDetail, setSelectedTraceDetail] = useState<TraceDetail | null>(null);
  const [isTraceLoading, setIsTraceLoading] = useState<boolean>(false);
  const [traceSearchQuery, setTraceSearchQuery] = useState<string>("");
  const [showRawJson, setShowRawJson] = useState<boolean>(false);
  const [copiedTrace, setCopiedTrace] = useState<boolean>(false);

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

  // Load problems, config, and traces on mount
  useEffect(() => {
    fetchProblems();
    fetchConfig();
    fetchTraces();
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

  const fetchTraces = async () => {
    try {
      const res = await fetch("/api/traces?limit=30");
      if (res.ok) {
        const data = await res.json();
        setTraces(data.traces || []);
        if (data.traces && data.traces.length > 0 && !selectedTraceId) {
          fetchTraceDetail(data.traces[0].trace_id);
        }
      }
      const statsRes = await fetch("/api/traces/stats");
      if (statsRes.ok) {
        setTraceStats(await statsRes.json());
      }
    } catch (e) {
      console.error("Failed to fetch traces", e);
    }
  };

  const fetchTraceDetail = async (traceId: string) => {
    setSelectedTraceId(traceId);
    setIsTraceLoading(true);
    try {
      const res = await fetch(`/api/traces/${traceId}`);
      if (res.ok) {
        setSelectedTraceDetail(await res.json());
      }
    } catch (e) {
      console.error("Failed to fetch trace detail", e);
    } finally {
      setIsTraceLoading(false);
    }
  };

  const clearAllTraces = async () => {
    try {
      await fetch("/api/traces", { method: "DELETE" });
      setTraces([]);
      setSelectedTraceDetail(null);
      setSelectedTraceId(null);
      fetchTraces();
    } catch (e) {
      console.error(e);
    }
  };

  const copyTraceJson = () => {
    if (!selectedTraceDetail) return;
    navigator.clipboard.writeText(JSON.stringify(selectedTraceDetail, null, 2));
    setCopiedTrace(true);
    setTimeout(() => setCopiedTrace(false), 2000);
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

  const startInterview = async (
    probId: string = selectedProblem,
    targetBelt: string = selectedBelt
  ) => {
    setIsLoading(true);
    try {
      const res = await fetch("/interview/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          problem: probId,
          target_belt: targetBelt || undefined,
        }),
      });
      if (!res.ok) throw new Error("Failed to start session");
      const data = await res.json();

      setSessionId(data.session_id);
      if (data.state?.target_belt) {
        setSelectedBelt(data.state.target_belt);
      }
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
      fetchTraces();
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
      fetchTraces();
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
  const displayBelt = selectedBelt || activeProblemObj?.belt || "white";
  const beltClass = BELT_COLORS[displayBelt] || BELT_COLORS.white;
  const ActiveAgent = AGENTS[activeSpeaker as keyof typeof AGENTS] || AGENTS.analyst;
  const ActiveAgentIcon = ActiveAgent.icon;

  const filteredTraces = traces.filter((t) => {
    if (!traceSearchQuery) return true;
    const q = traceSearchQuery.toLowerCase();
    return (
      t.active_speaker.toLowerCase().includes(q) ||
      t.stage.toLowerCase().includes(q) ||
      t.user_message.toLowerCase().includes(q) ||
      t.model.toLowerCase().includes(q) ||
      t.trace_id.toLowerCase().includes(q)
    );
  });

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

          {/* Target Session Belt Selector & Range Badge */}
          <div className="relative hidden sm:inline-block">
            <select
              value={selectedBelt}
              onChange={(e) => {
                const nextBelt = e.target.value;
                setSelectedBelt(nextBelt);
                startInterview(selectedProblem, nextBelt);
              }}
              className="appearance-none bg-slate-900 border border-slate-700/80 text-[11px] text-slate-200 py-1.5 pl-2.5 pr-7 rounded-lg focus:outline-none focus:border-sky-500 cursor-pointer font-mono uppercase"
              title="Session Target Belt (sampled within brief floor..ceiling)"
            >
              <option value="">Auto Belt</option>
              <option value="white">White</option>
              <option value="yellow">Yellow</option>
              <option value="green">Green</option>
              <option value="blue">Blue</option>
              <option value="black">Black</option>
            </select>
            <ChevronDown className="w-3 h-3 text-slate-400 absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>

          <div
            className={`hidden md:inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-bold border uppercase tracking-wider ${beltClass}`}
            title="Session Belt & Brief Structural Floor..Ceiling Range"
          >
            {(selectedBelt || activeProblemObj?.belt) ?? "white"} ({activeProblemObj?.floor_belt || activeProblemObj?.belt}→{activeProblemObj?.ceiling_belt || "black"})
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

          {/* Local Observability & Tracing Drawer Button */}
          <button
            onClick={() => {
              setIsObservabilityOpen(true);
              fetchTraces();
            }}
            title="Local Observability & Tracing Inspector"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700/80 text-xs text-slate-300 transition"
          >
            <Activity className="w-3.5 h-3.5 text-sky-400" />
            <span className="hidden sm:inline font-mono">Trace</span>
            {traces.length > 0 && (
              <span className="px-1.5 py-0.2 rounded-full text-[10px] font-bold bg-sky-950 text-sky-400 border border-sky-800">
                {traces.length}
              </span>
            )}
          </button>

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

      {/* 4. PROFESSIONAL OBSERVABILITY & TRACE INSPECTOR DRAWER */}
      {isObservabilityOpen && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-md flex items-center justify-center p-3 sm:p-6 animate-in fade-in duration-150">
          <div className="w-full max-w-6xl h-[90vh] bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl flex flex-col overflow-hidden">
            {/* Header */}
            <div className="px-6 py-4 border-b border-slate-800 bg-slate-950/80 flex items-center justify-between gap-4 shrink-0">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-lg bg-sky-950/80 border border-sky-800/60 text-sky-400">
                  <Activity className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-bold text-base text-white flex items-center gap-2">
                    DesignDojo Local Observability & Tracing
                    <span className="text-[10px] font-mono font-normal px-2 py-0.5 rounded bg-emerald-950 text-emerald-400 border border-emerald-800">
                      Local SQLite
                    </span>
                  </h3>
                  <p className="text-xs text-slate-400">
                    Inspecting latency, hierarchical spans, prompts, and token consumption
                  </p>
                </div>
              </div>

              {/* Stats overview pills */}
              {traceStats && (
                <div className="hidden lg:flex items-center gap-3">
                  <div className="px-3 py-1 rounded-lg bg-slate-900 border border-slate-800 text-xs">
                    <span className="text-slate-500 mr-1.5">Avg Latency:</span>
                    <span className="font-mono font-bold text-amber-400">
                      {traceStats.avg_duration_ms} ms
                    </span>
                  </div>
                  <div className="px-3 py-1 rounded-lg bg-slate-900 border border-slate-800 text-xs">
                    <span className="text-slate-500 mr-1.5">Tokens:</span>
                    <span className="font-mono font-bold text-sky-400">
                      {traceStats.total_tokens.toLocaleString()}
                    </span>
                  </div>
                  <div className="px-3 py-1 rounded-lg bg-slate-900 border border-slate-800 text-xs">
                    <span className="text-slate-500 mr-1.5">Success:</span>
                    <span className="font-mono font-bold text-emerald-400">
                      {traceStats.success_rate}%
                    </span>
                  </div>
                </div>
              )}

              <div className="flex items-center gap-2">
                <button
                  onClick={fetchTraces}
                  title="Refresh Traces"
                  className="p-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-300 transition"
                >
                  <RefreshCw className="w-4 h-4" />
                </button>
                <button
                  onClick={clearAllTraces}
                  title="Clear Local Traces"
                  className="p-2 rounded-lg bg-slate-900 hover:bg-rose-950/60 border border-slate-700 hover:border-rose-700 text-slate-400 hover:text-rose-300 transition"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
                <button
                  onClick={() => setIsObservabilityOpen(false)}
                  className="p-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-400 hover:text-white transition"
                >
                  ✕
                </button>
              </div>
            </div>

            {/* Content: Master-Detail Split */}
            <div className="flex-1 flex overflow-hidden">
              {/* Left Column: Trace List (35%) */}
              <div className="w-full md:w-80 lg:w-96 border-r border-slate-800/80 bg-slate-950/50 flex flex-col shrink-0">
                {/* Search / Filter Bar */}
                <div className="p-3 border-b border-slate-800/80">
                  <div className="relative">
                    <input
                      type="text"
                      value={traceSearchQuery}
                      onChange={(e) => setTraceSearchQuery(e.target.value)}
                      placeholder="Filter by agent, stage, text..."
                      className="w-full bg-slate-900 border border-slate-800 rounded-lg pl-8 pr-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-sky-500"
                    />
                    <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                  </div>
                </div>

                {/* List of Traces */}
                <div className="flex-1 overflow-y-auto p-2 space-y-2">
                  {filteredTraces.length === 0 ? (
                    <div className="text-center py-12 px-4 text-xs text-slate-500">
                      No traces recorded yet. Send a turn in the arena to generate execution traces.
                    </div>
                  ) : (
                    filteredTraces.map((t) => {
                      const isSelected = selectedTraceId === t.trace_id;
                      const isOk = t.status === "OK";
                      const agent = AGENTS[t.active_speaker as keyof typeof AGENTS] || AGENTS.analyst;
                      const Icon = agent.icon;

                      return (
                        <div
                          key={t.trace_id}
                          onClick={() => fetchTraceDetail(t.trace_id)}
                          className={`p-3 rounded-xl border text-xs cursor-pointer transition flex flex-col gap-1.5 ${
                            isSelected
                              ? "bg-slate-800/90 border-sky-500/70 shadow-sm shadow-sky-500/10"
                              : "bg-slate-900/60 border-slate-800/80 hover:border-slate-700"
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`w-2 h-2 rounded-full ${
                                  isOk ? "bg-emerald-400" : "bg-rose-500"
                                }`}
                              />
                              <span className="font-bold text-slate-200">
                                Turn {t.turn_number}
                              </span>
                              <span className="text-[10px] text-slate-500 font-mono">
                                • {t.stage}
                              </span>
                            </div>
                            <span className="font-mono text-[11px] text-amber-400 font-semibold">
                              {t.duration_ms}ms
                            </span>
                          </div>

                          <div className="flex items-center gap-2">
                            <div className={`p-1 rounded border text-[10px] ${agent.badge}`}>
                              <Icon className="w-3 h-3" />
                            </div>
                            <span className="text-[11px] font-medium text-slate-300">
                              {agent.name}
                            </span>
                            {t.total_tokens > 0 && (
                              <span className="ml-auto text-[10px] font-mono text-slate-500">
                                {t.total_tokens} tok
                              </span>
                            )}
                          </div>

                          {t.user_message && (
                            <p className="text-[11px] text-slate-400 truncate">
                              "{t.user_message}"
                            </p>
                          )}
                        </div>
                      );
                    })
                  )}
                </div>
              </div>

              {/* Right Column: Trace Detail & Waterfall (65%) */}
              <div className="flex-1 flex flex-col bg-slate-950/80 overflow-y-auto p-4 sm:p-6">
                {!selectedTraceDetail ? (
                  <div className="flex-1 flex flex-col items-center justify-center text-slate-500 text-xs">
                    <Sliders className="w-8 h-8 mb-2 opacity-50" />
                    Select a trace from the left panel to inspect the waterfall
                  </div>
                ) : (
                  <div className="flex flex-col gap-6">
                    {/* Trace Metadata Bar */}
                    <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2 mb-1">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                              selectedTraceDetail.status === "OK"
                                ? "bg-emerald-950 text-emerald-400 border border-emerald-800"
                                : "bg-rose-950 text-rose-400 border border-rose-800"
                            }`}
                          >
                            {selectedTraceDetail.status}
                          </span>
                          <span className="text-xs font-mono text-slate-400">
                            ID: {selectedTraceDetail.trace_id}
                          </span>
                        </div>
                        <p className="text-xs text-slate-300 font-medium">
                          Problem: <strong className="text-sky-400">{selectedTraceDetail.problem_id}</strong> | Stage:{" "}
                          <strong>{selectedTraceDetail.stage}</strong> | Turn:{" "}
                          <strong>{selectedTraceDetail.turn_number}</strong>
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => setShowRawJson(!showRawJson)}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200 transition"
                        >
                          <FileJson className="w-3.5 h-3.5 text-sky-400" />
                          <span>{showRawJson ? "Waterfall" : "JSON"}</span>
                        </button>
                        <button
                          onClick={copyTraceJson}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 transition"
                        >
                          {copiedTrace ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                          <span>{copiedTrace ? "Copied" : "Copy"}</span>
                        </button>
                      </div>
                    </div>

                    {showRawJson ? (
                      /* Raw JSON Viewer */
                      <div className="p-4 rounded-xl bg-slate-900/90 border border-slate-800 overflow-x-auto font-mono text-xs text-sky-300/90 leading-relaxed max-h-[500px]">
                        <pre>{JSON.stringify(selectedTraceDetail, null, 2)}</pre>
                      </div>
                    ) : (
                      /* Hierarchical Waterfall Timeline */
                      <div className="flex flex-col gap-4">
                        <div className="flex items-center justify-between">
                          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                            <Clock className="w-3.5 h-3.5 text-amber-400" /> Execution Span Waterfall
                          </h4>
                          <span className="text-[11px] font-mono text-slate-400">
                            Total Duration: <strong className="text-amber-400">{selectedTraceDetail.duration_ms} ms</strong>
                          </span>
                        </div>

                        <div className="space-y-3">
                          {selectedTraceDetail.spans.map((span, idx) => {
                            const totalMs = selectedTraceDetail.duration_ms || 1;
                            const pct = Math.max(4, Math.min(100, (span.duration_ms / totalMs) * 100));

                            return (
                              <div
                                key={span.span_id || idx}
                                className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800/80 flex flex-col gap-2 hover:border-slate-700 transition"
                              >
                                <div className="flex items-center justify-between text-xs">
                                  <div className="flex items-center gap-2 font-mono font-bold text-slate-200">
                                    <span className="text-sky-400">#{idx + 1}</span>
                                    <span>{span.name}</span>
                                  </div>
                                  <span className="font-mono text-xs font-bold text-amber-400">
                                    {span.duration_ms} ms ({Math.round(pct)}%)
                                  </span>
                                </div>

                                {/* Visual Timeline Bar */}
                                <div className="w-full h-2 rounded-full bg-slate-950 overflow-hidden">
                                  <div
                                    className="h-full rounded-full bg-gradient-to-r from-sky-500 to-indigo-500"
                                    style={{ width: `${pct}%` }}
                                  />
                                </div>

                                {/* Span Attributes Breakdown */}
                                {span.attributes && Object.keys(span.attributes).length > 0 && (
                                  <div className="mt-2 pt-2 border-t border-slate-800/60 text-[11px] grid grid-cols-1 sm:grid-cols-2 gap-2 font-mono text-slate-400">
                                    {Object.entries(span.attributes).map(([k, v]) => {
                                      const displayVal = typeof v === "object" ? JSON.stringify(v) : String(v);
                                      return (
                                        <div key={k} className="bg-slate-950/60 p-2 rounded-lg border border-slate-900">
                                          <span className="text-slate-500 block text-[10px] uppercase font-semibold">{k}</span>
                                          <span className="text-slate-200 block truncate" title={displayVal}>
                                            {displayVal}
                                          </span>
                                        </div>
                                      );
                                    })}
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
