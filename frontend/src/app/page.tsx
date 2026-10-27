import React from "react";
import { ShieldAlert, Cpu, Database, Flame, Award, ArrowRight } from "lucide-react";

const agents = [
  {
    name: "Moderator",
    role: "Gatekeeper & Supervisor",
    icon: ShieldAlert,
    color: "border-amber-500/40 text-amber-400 bg-amber-500/10",
    desc: "Enforces stage exits (CLARIFYING → HIGH_LEVEL → DEEP_DIVE → WRAP_UP) and handles routing.",
  },
  {
    name: "Requirements Analyst",
    role: "Clarifying Specialist",
    icon: Cpu,
    color: "border-sky-500/40 text-sky-400 bg-sky-500/10",
    desc: "Socratic and stubborn. Blocks hand-wavy claims and demands QPS, storage, and latency metrics.",
  },
  {
    name: "Data Architect",
    role: "Storage & Consistency",
    icon: Database,
    color: "border-indigo-500/40 text-indigo-400 bg-indigo-500/10",
    desc: "Interrogates partition keys, hot partitions, SQL vs NoSQL, and CAP theorem trade-offs.",
  },
  {
    name: "Scalability Skeptic",
    role: "Chaos & Stress-Tester",
    icon: Flame,
    color: "border-rose-500/40 text-rose-400 bg-rose-500/10",
    desc: "Kills US-East, injects 100x traffic spikes, tests failover, and attacks single points of failure.",
  },
  {
    name: "Hiring Manager",
    role: "Rubric & Scorecard",
    icon: Award,
    color: "border-emerald-500/40 text-emerald-400 bg-emerald-500/10",
    desc: "Gathers verbatim quotes across the interview and awards evidence-backed belt rankings.",
  },
];

const belts = [
  { belt: "White Belt ⚪ (白帯)", score: "< 60%", level: "Intern / Foundation", problem: "Diagnostic Baseline" },
  { belt: "Yellow Belt 🟡 (黄帯)", score: "≥ 60%", level: "Junior Engineer (L3)", problem: "URL Shortener Kata" },
  { belt: "Green Belt 🟢 (緑帯)", score: "≥ 75%", level: "Mid-Level Engineer (L4)", problem: "Notification Service Kata" },
  { belt: "Blue Belt 🔵 (青帯)", score: "≥ 85%", level: "Senior / Staff (L5)", problem: "Twitter-Scale News Feed Kata" },
  { belt: "Black Belt ⚫ (黒帯)", score: "≥ 95%", level: "Principal / Master (L6+)", problem: "Full Chaos Sparring Run" },
];

export default function Home() {
  return (
    <main className="max-w-6xl mx-auto px-6 py-12 flex flex-col gap-12">
      {/* Header */}
      <header className="flex flex-col gap-4 text-center items-center">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-semibold bg-sky-950/80 text-sky-300 border border-sky-800/60">
          🥋 Day 1 Walking Skeleton — Monorepo Ready
        </div>
        <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-white">
          Design<span className="text-sky-400">Dojo</span>
        </h1>
        <p className="text-lg text-slate-400 max-w-2xl">
          The AI System Design Interview Panel that Fights Back. A 5-agent panel simulating a rigorous FAANG-style interview with opinionated specialists.
        </p>
      </header>

      {/* Panel Grid */}
      <section className="flex flex-col gap-4">
        <h2 className="text-xl font-bold text-slate-200">The 5-Agent Panel</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {agents.map((agent) => {
            const Icon = agent.icon;
            return (
              <div
                key={agent.name}
                className="p-5 rounded-xl bg-slate-900/60 border border-slate-800 hover:border-slate-700 transition flex flex-col gap-3"
              >
                <div className="flex items-center gap-3">
                  <div className={`p-2.5 rounded-lg border ${agent.color}`}>
                    <Icon className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="font-semibold text-slate-100">{agent.name}</h3>
                    <p className="text-xs text-slate-400">{agent.role}</p>
                  </div>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed">{agent.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Belt Ranks */}
      <section className="flex flex-col gap-4">
        <h2 className="text-xl font-bold text-slate-200">5-Tier Belt Progression System</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {belts.map((b) => (
            <div
              key={b.belt}
              className="p-5 rounded-xl bg-slate-900/40 border border-slate-800 flex flex-col justify-between"
            >
              <div>
                <span className="text-sm font-bold text-slate-200">{b.belt}</span>
                <p className="text-xs text-sky-400 font-mono mt-1">{b.score} Benchmark</p>
                <p className="text-sm text-slate-300 font-medium mt-3">{b.problem}</p>
                <p className="text-xs text-slate-400">{b.level}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Backend Status Callout */}
      <footer className="mt-8 p-6 rounded-2xl bg-slate-900/80 border border-slate-800/80 flex flex-col sm:flex-row items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-200">FastAPI Backend Status</h3>
          <p className="text-xs text-slate-400">Endpoint: <code className="text-sky-400">POST /interview/start</code> & <code className="text-sky-400">POST /interview/turn</code></p>
        </div>
        <div className="flex items-center gap-2 text-xs font-mono text-emerald-400 bg-emerald-950/40 border border-emerald-800/50 px-3 py-1.5 rounded-lg">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
          Day 1 Skeleton Verified
        </div>
      </footer>
    </main>
  );
}
