import {
  Award,
  Compass,
  Flame,
  Layers,
  Sparkles,
  Target,
  User,
  type LucideIcon,
} from "lucide-react";
import type { AgentId, MessageSender, ProblemMeta, StageKey } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "";

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export interface AgentMeta {
  id: MessageSender;
  name: string;
  shortName: string;
  kanji: string;
  archetype: string;
  mention: string;
  focus: string;
  icon: LucideIcon;
  accentText: string;
  crestClass: string;
  activePillClass: string;
  ringColor: string;
  messageBorder: string;
}

export const AGENTS: Record<MessageSender, AgentMeta> = {
  moderator: {
    id: "moderator",
    name: "Moderator",
    shortName: "Moderator",
    kanji: "道場主",
    archetype: "Sensei",
    mention: "@moderator",
    focus: "Guards stage exit criteria, pacing, and panel balance.",
    icon: Compass,
    accentText: "text-amber-400",
    crestClass: "text-amber-400 bg-amber-500/10 border-amber-500/30",
    activePillClass: "text-amber-300 bg-amber-500/12 border-amber-500/40 shadow-amber-500/10",
    ringColor: "ring-amber-400/50",
    messageBorder: "border-l-amber-500/60",
  },
  analyst: {
    id: "analyst",
    name: "Requirements Analyst",
    shortName: "Analyst",
    kanji: "剣士",
    archetype: "Product Owner",
    mention: "@analyst",
    focus: "Answers scale, traffic, latency, and scope questions you ask.",
    icon: Target,
    accentText: "text-sky-400",
    crestClass: "text-sky-400 bg-sky-500/10 border-sky-500/30",
    activePillClass: "text-sky-300 bg-sky-500/12 border-sky-500/40 shadow-sky-500/10",
    ringColor: "ring-sky-400/50",
    messageBorder: "border-l-sky-500/60",
  },
  architect: {
    id: "architect",
    name: "Data Architect",
    shortName: "Architect",
    kanji: "鍛冶師",
    archetype: "Armorer",
    mention: "@architect",
    focus: "Probes data models, partition keys, consistency, and replication.",
    icon: Layers,
    accentText: "text-indigo-400",
    crestClass: "text-indigo-400 bg-indigo-500/10 border-indigo-500/30",
    activePillClass: "text-indigo-300 bg-indigo-500/12 border-indigo-500/40 shadow-indigo-500/10",
    ringColor: "ring-indigo-400/50",
    messageBorder: "border-l-indigo-500/60",
  },
  skeptic: {
    id: "skeptic",
    name: "Scalability Skeptic",
    shortName: "Skeptic",
    kanji: "組手",
    archetype: "Stress Tester",
    mention: "@skeptic",
    focus: "Attacks bottlenecks, cache stampedes, SPOFs, and 100x spikes.",
    icon: Flame,
    accentText: "text-rose-400",
    crestClass: "text-rose-400 bg-rose-500/10 border-rose-500/30",
    activePillClass: "text-rose-300 bg-rose-500/12 border-rose-500/40 shadow-rose-500/10",
    ringColor: "ring-rose-400/50",
    messageBorder: "border-l-rose-500/60",
  },
  hiring_manager: {
    id: "hiring_manager",
    name: "Hiring Manager",
    shortName: "Hiring",
    kanji: "師範",
    archetype: "Shihan",
    mention: "@hiring_manager",
    focus: "Weighs articulated trade-offs and issues your evidence-backed belt.",
    icon: Award,
    accentText: "text-emerald-400",
    crestClass: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30",
    activePillClass:
      "text-emerald-300 bg-emerald-500/12 border-emerald-500/40 shadow-emerald-500/10",
    ringColor: "ring-emerald-400/50",
    messageBorder: "border-l-emerald-500/60",
  },
  candidate: {
    id: "candidate",
    name: "You",
    shortName: "You",
    kanji: "挑戦者",
    archetype: "Candidate",
    mention: "",
    focus: "System design candidate.",
    icon: User,
    accentText: "text-slate-300",
    crestClass: "text-slate-300 bg-white/[0.06] border-white/10",
    activePillClass: "text-slate-200 bg-white/10 border-white/20",
    ringColor: "ring-slate-400/40",
    messageBorder: "border-l-slate-500/40",
  },
  system: {
    id: "system",
    name: "Dojo",
    shortName: "Dojo",
    kanji: "礼",
    archetype: "Stage Event",
    mention: "",
    focus: "Session transition signal.",
    icon: Sparkles,
    accentText: "text-amber-300",
    crestClass: "text-amber-300 bg-amber-500/10 border-amber-500/25",
    activePillClass: "text-amber-300 bg-amber-500/10 border-amber-500/30",
    ringColor: "ring-amber-400/40",
    messageBorder: "border-l-amber-500/40",
  },
};

export const PANEL_AGENT_IDS: AgentId[] = [
  "moderator",
  "analyst",
  "architect",
  "skeptic",
  "hiring_manager",
];

export const MENTIONABLE_AGENTS: AgentId[] = ["analyst", "architect", "skeptic", "hiring_manager"];

export const STAGES: { key: StageKey; label: string; kanji: string; hint: string }[] = [
  { key: "CLARIFYING", label: "Clarify", kanji: "始め", hint: "Uncover scope & scale" },
  { key: "HIGH_LEVEL", label: "High-Level", kanji: "構想", hint: "Core services & flow" },
  { key: "DEEP_DIVE", label: "Deep Dive", kanji: "鍛錬", hint: "Storage, scale & failures" },
  { key: "WRAP_UP", label: "Wrap-Up", kanji: "結び", hint: "Belt evaluation" },
];

export interface BeltMeta {
  key: string;
  label: string;
  kanji: string;
  dot: string;
  pill: string;
  bar: string;
}

export const BELTS: Record<string, BeltMeta> = {
  white: {
    key: "white",
    label: "White",
    kanji: "白帯",
    dot: "bg-white ring-1 ring-slate-400/40",
    pill: "text-slate-100 bg-slate-200/10 border-slate-200/25",
    bar: "from-slate-300 to-slate-100",
  },
  yellow: {
    key: "yellow",
    label: "Yellow",
    kanji: "黄帯",
    dot: "bg-amber-400",
    pill: "text-amber-300 bg-amber-400/10 border-amber-400/30",
    bar: "from-amber-500 to-yellow-300",
  },
  green: {
    key: "green",
    label: "Green",
    kanji: "緑帯",
    dot: "bg-emerald-400",
    pill: "text-emerald-300 bg-emerald-500/10 border-emerald-500/30",
    bar: "from-emerald-500 to-teal-300",
  },
  blue: {
    key: "blue",
    label: "Blue",
    kanji: "青帯",
    dot: "bg-sky-400",
    pill: "text-sky-300 bg-sky-500/10 border-sky-500/30",
    bar: "from-blue-500 to-sky-300",
  },
  black: {
    key: "black",
    label: "Black",
    kanji: "黒帯",
    dot: "bg-slate-950 ring-2 ring-slate-300/80",
    pill: "text-slate-100 bg-slate-950 border-slate-400/60",
    bar: "from-slate-950 via-slate-700 to-slate-300",
  },
};

export const FALLBACK_PROBLEMS: ProblemMeta[] = [
  {
    id: "url-shortener",
    title: "URL Shortener",
    belt: "white",
    floor_belt: "white",
    ceiling_belt: "green",
    difficulty: "beginner",
    prompt: "Shorten long URLs into compact links and redirect traffic reliably at scale.",
  },
  {
    id: "notification-service",
    title: "Notification Service",
    belt: "white",
    floor_belt: "white",
    ceiling_belt: "blue",
    difficulty: "intermediate",
    prompt: "Deliver SMS, email, and push notifications reliably across priority channels.",
  },
  {
    id: "news-feed",
    title: "Social News Feed",
    belt: "yellow",
    floor_belt: "yellow",
    ceiling_belt: "black",
    difficulty: "advanced",
    prompt: "Serve personalized timelines for millions of users including high-fanout creators.",
  },
  {
    id: "vietnam-toll-network",
    title: "National ETC Toll Network",
    belt: "yellow",
    floor_belt: "yellow",
    ceiling_belt: "black",
    difficulty: "advanced",
    prompt: "Process nationwide non-stop electronic highway tolling under strict gantry SLAs.",
  },
  {
    id: "rate-limiter",
    title: "Distributed Rate Limiter",
    belt: "white",
    floor_belt: "white",
    ceiling_belt: "blue",
    difficulty: "intermediate",
    prompt:
      "Enforce per-user, per-IP and per-route API limits across a fleet of gateway nodes.",
  },
  {
    id: "chat-messaging",
    title: "Chat Messaging System",
    belt: "yellow",
    floor_belt: "yellow",
    ceiling_belt: "black",
    difficulty: "advanced",
    prompt:
      "Real-time one-to-one and group chat with ordered history, receipts and reconnect replay.",
  },
  {
    id: "ride-hailing",
    title: "Ride-Hailing Platform",
    belt: "yellow",
    floor_belt: "yellow",
    ceiling_belt: "black",
    difficulty: "advanced",
    prompt:
      "Match riders to nearby drivers in real time while surfacing surge and tracking trips.",
  },
  {
    id: "video-streaming",
    title: "Video Streaming Platform",
    belt: "yellow",
    floor_belt: "yellow",
    ceiling_belt: "black",
    difficulty: "advanced",
    prompt:
      "Upload, transcode and stream adaptive video worldwide with resume and bounded storage.",
  },
  {
    id: "payment-ledger",
    title: "Payment Ledger",
    belt: "green",
    floor_belt: "green",
    ceiling_belt: "black",
    difficulty: "advanced",
    prompt:
      "Double-entry transfers with idempotency, holds and provider-timeout reconciliation.",
  },
  {
    id: "web-crawler",
    title: "Web Crawler",
    belt: "white",
    floor_belt: "white",
    ceiling_belt: "green",
    difficulty: "beginner",
    prompt:
      "Fetch pages at scale with URL dedup, per-host politeness and a crash-safe frontier.",
  },
];

export function formatTimeNow(): string {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

const PROVIDER_LABELS: Record<string, string> = {
  openai: "OpenAI",
  openrouter: "OpenRouter",
  anthropic: "Anthropic",
  gemini: "Gemini",
  groq: "Groq",
  ollama: "Ollama",
  mock: "Mock",
};

export function formatProviderName(provider: string): string {
  const key = (provider || "").toLowerCase();
  return PROVIDER_LABELS[key] || provider || "Provider";
}
