"use client";

import React, { useMemo, useState } from "react";
import {
  Activity,
  ArrowRight,
  ChevronRight,
  MessageSquare,
  Search,
  Settings,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { DesignDojoLogo } from "@/components/DesignDojoLogo";
import { AGENTS, BELTS, PANEL_AGENT_IDS } from "@/lib/dojo-constants";
import type { AgentId, ProblemMeta } from "@/lib/types";

interface DojoLobbyProps {
  problems: ProblemMeta[];
  selectedProblem: string;
  selectedBelt: string;
  onSelectProblem: (problemId: string) => void;
  onSelectBelt: (belt: string) => void;
  onEnterDojo: (problemId: string, belt: string) => void;
  onStartDemo: (stage: string) => void;
  isStarting: boolean;
  isConversationsOpen?: boolean;
  conversationCount: number;
  traceCount: number;
  onOpenConversations: () => void;
  onOpenConfig: () => void;
  onOpenTraces: () => void;
  /** Account / sign-in control rendered in the header when auth is enabled. */
  accountMenu?: React.ReactNode;
}

const BELT_OPTIONS = ["", "white", "yellow", "green", "blue", "black"];

const AGENT_DOT_COLORS: Record<AgentId, string> = {
  moderator: "bg-amber-400",
  analyst: "bg-sky-400",
  architect: "bg-indigo-400",
  skeptic: "bg-rose-400",
  hiring_manager: "bg-emerald-400",
};

const RANK_BELT_KEYS: Array<"white" | "yellow" | "green" | "blue" | "black"> = [
  "white",
  "yellow",
  "green",
  "blue",
  "black",
];

function beltRank(belt?: string): number {
  const idx = RANK_BELT_KEYS.indexOf(
    (belt || "white").toLowerCase() as (typeof RANK_BELT_KEYS)[number]
  );
  return idx < 0 ? 0 : idx;
}

function problemFloor(problem: ProblemMeta): string {
  return problem.floor_belt || problem.belt_range?.floor || problem.belt;
}

function problemCeiling(problem: ProblemMeta): string {
  return problem.ceiling_belt || problem.belt_range?.ceiling || problem.belt;
}

export function DojoLobby({
  problems,
  selectedProblem,
  selectedBelt,
  onSelectProblem,
  onSelectBelt,
  onEnterDojo,
  onStartDemo,
  isStarting,
  isConversationsOpen = false,
  conversationCount,
  traceCount,
  onOpenConversations,
  onOpenConfig,
  onOpenTraces,
  accountMenu,
}: DojoLobbyProps) {
  const [inspectedAgent, setInspectedAgent] = useState<AgentId | null>(null);
  const [showBeltPicker, setShowBeltPicker] = useState<boolean>(false);
  const [query, setQuery] = useState<string>("");
  const [beltFilter, setBeltFilter] = useState<string>("");

  const activeProblem = problems.find((p) => p.id === selectedProblem) || problems[0];

  const visibleProblems = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return problems
      .filter((problem) => {
        if (needle) {
          const haystack = `${problem.title} ${problem.prompt} ${problem.id}`.toLowerCase();
          if (!haystack.includes(needle)) return false;
        }
        if (beltFilter) {
          const target = beltRank(beltFilter);
          if (beltRank(problemFloor(problem)) > target) return false;
          if (beltRank(problemCeiling(problem)) < target) return false;
        }
        return true;
      })
      .sort((a, b) => {
        const byFloor = beltRank(problemFloor(a)) - beltRank(problemFloor(b));
        return byFloor !== 0 ? byFloor : a.title.localeCompare(b.title);
      });
  }, [problems, query, beltFilter]);

  return (
    <div className="min-h-screen bg-sumi-vignette bg-tatami-grid flex flex-col">
      {/* Minimalist Header */}
      <header className="h-16 sm:h-20 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-3 max-w-6xl 2xl:max-w-7xl w-full mx-auto">
        <DesignDojoLogo />

        <div className="flex items-center gap-1.5 sm:gap-2">
          <button
            type="button"
            onClick={onOpenConversations}
            className={`h-9 px-2.5 sm:px-3 rounded-lg border text-xs flex items-center gap-1.5 transition-colors duration-150 ${
              isConversationsOpen
                ? "bg-white/[0.08] border-white/[0.16] text-white"
                : "bg-white/[0.03] hover:bg-white/[0.07] border-white/[0.07] text-slate-400 hover:text-slate-200"
            }`}
            title="Toggle conversations sidebar"
          >
            <MessageSquare className="w-3.5 h-3.5 text-torii" />
            <span className="hidden sm:inline">Conversations</span>
            {conversationCount > 0 && (
              <span className="hidden sm:inline font-mono text-[10px] text-slate-500">{conversationCount}</span>
            )}
          </button>

          <button
            type="button"
            onClick={onOpenTraces}
            className="h-9 px-2.5 sm:px-3 rounded-lg bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.07] text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1.5 transition-colors duration-150"
            title="Inspect execution traces"
          >
            <Activity className="w-3.5 h-3.5 text-katana" />
            <span className="hidden sm:inline">Traces</span>
            {traceCount > 0 && (
              <span className="hidden sm:inline font-mono text-[10px] text-slate-500">{traceCount}</span>
            )}
          </button>

          <button
            type="button"
            onClick={onOpenConfig}
            aria-label="Settings"
            className="h-9 px-2.5 sm:px-3 rounded-lg bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.07] text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1.5 transition-colors duration-150"
            title="Settings"
          >
            <Settings className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Settings</span>
          </button>

          {accountMenu}
        </div>
      </header>

      {/* Main Centered Content */}
      <main className="flex-1 flex flex-col justify-center px-4 sm:px-6 lg:px-8 py-8 sm:py-10 max-w-6xl 2xl:max-w-7xl w-full mx-auto">
        {/* Editorial Hero (Matches OG Card Visual Language) */}
        <div className="mb-9 animate-dojo-fade-up">
          <h1 className="text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-white leading-[1.08]">
            The AI System Design Panel
            <br />
            that <span className="text-orange-400">Fights Back</span>.
          </h1>
          <p className="text-sm sm:text-base text-slate-400 mt-4 max-w-3xl leading-relaxed">
            Practice system design against 5 opinionated specialists with stage-gated rigor, live
            interactive whiteboards, and evidence-backed belt rankings.
          </p>
        </div>

        {/* Kata Catalogue: search, belt filter, compact scrollable grid */}
        <div className="animate-dojo-fade-up">
          <div className="flex flex-col sm:flex-row sm:items-center gap-3 mb-3">
            <div className="relative flex-1 min-w-0">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500" />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search katas by title, prompt or id"
                aria-label="Search katas"
                className="w-full h-9 pl-9 pr-8 rounded-lg bg-white/[0.03] border border-white/[0.08] text-xs text-slate-200 placeholder:text-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-torii/50"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery("")}
                  aria-label="Clear search"
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-1 rounded text-slate-500 hover:text-slate-200"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>

            <div className="flex items-center gap-1 overflow-x-auto">
              {["", ...RANK_BELT_KEYS].map((belt) => {
                const active = beltFilter === belt;
                const meta = belt ? BELTS[belt] : null;
                return (
                  <button
                    key={belt || "all"}
                    type="button"
                    onClick={() => setBeltFilter(belt)}
                    aria-pressed={active}
                    className={`shrink-0 h-8 px-2.5 rounded-lg text-[11px] font-medium border transition-colors flex items-center gap-1.5 ${
                      active
                        ? "bg-white/[0.10] border-white/[0.18] text-white"
                        : "bg-white/[0.02] border-white/[0.06] text-slate-400 hover:text-slate-200 hover:bg-white/[0.05]"
                    }`}
                  >
                    {meta && <span className={`w-1.5 h-1.5 rounded-full ${meta.dot}`} />}
                    <span>{meta ? meta.label : "All"}</span>
                  </button>
                );
              })}
            </div>

            <span className="shrink-0 text-[11px] font-mono text-slate-500">
              {`${visibleProblems.length}/${problems.length} katas`}
            </span>
          </div>

          {visibleProblems.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-white/[0.10] bg-[#0d111a]/50 p-8 text-center">
              <p className="text-sm text-slate-300">No kata matches that search.</p>
              <p className="text-xs text-slate-500 mt-1">
                Clear the search or the belt filter to see the whole catalogue.
              </p>
            </div>
          ) : (
            <div className="max-h-[46vh] overflow-y-auto pr-1 -mr-1">
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
                {visibleProblems.map((problem, idx) => {
                  const isSelected = problem.id === selectedProblem;
                  const belt = BELTS[problem.belt] || BELTS.white;
                  const floor = BELTS[problemFloor(problem)] || belt;
                  const ceiling = BELTS[problemCeiling(problem)] || belt;
                  const span = floor.label === ceiling.label
                    ? floor.label
                    : `${floor.label} → ${ceiling.label}`;

                  return (
                    <button
                      key={problem.id}
                      type="button"
                      onClick={() => onSelectProblem(problem.id)}
                      style={{ animationDelay: `${Math.min(idx, 11) * 45}ms` }}
                      className={`group text-left p-4 rounded-2xl border backdrop-blur-sm transition-all duration-200 ease-dojo animate-dojo-fade-up focus:outline-none focus-visible:ring-2 focus-visible:ring-torii/60 ${
                        isSelected
                          ? "bg-elevated/85 border-torii/50 shadow-[0_0_32px_rgba(234,88,12,0.12)] -translate-y-0.5"
                          : "bg-[#0d111a]/75 border-white/[0.08] hover:border-white/[0.18] hover:bg-tatami/85 hover:-translate-y-0.5"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <h2
                          className={`text-[15px] font-semibold tracking-tight transition-colors ${
                            isSelected ? "text-white" : "text-slate-200 group-hover:text-white"
                          }`}
                        >
                          {problem.title}
                        </h2>
                        <span
                          className={`shrink-0 inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${belt.pill}`}
                        >
                          <span className={`w-1.5 h-1.5 rounded-full ${belt.dot}`} />
                          <span>{span}</span>
                        </span>
                      </div>

                      <p className="text-xs text-slate-400 mt-2.5 line-clamp-2 leading-relaxed">
                        {problem.prompt}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Clean Action Bar + Optional Belt Explorer */}
        <div
          className="mt-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-5 border-t border-white/[0.06] animate-dojo-fade-up"
          style={{ animationDelay: "220ms" }}
        >
          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={() => setShowBeltPicker((prev) => !prev)}
              className="h-9 px-3 rounded-lg bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.08] text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1.5 transition-colors"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span>
                Target:{" "}
                <strong className="text-slate-200 font-medium capitalize">
                  {selectedBelt || "Auto"}
                </strong>
              </span>
            </button>

            {showBeltPicker && (
              <div className="flex items-center gap-1 p-1 rounded-xl bg-tatami border border-white/[0.08] animate-dojo-scale-in">
                {BELT_OPTIONS.map((b) => {
                  const active = selectedBelt === b;
                  const meta = b ? BELTS[b] : null;
                  return (
                    <button
                      key={b || "auto"}
                      type="button"
                      onClick={() => {
                        onSelectBelt(b);
                        setShowBeltPicker(false);
                      }}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-colors flex items-center gap-1.5 ${
                        active
                          ? "bg-white/10 text-white"
                          : "text-slate-400 hover:text-slate-200 hover:bg-white/[0.04]"
                      }`}
                    >
                      {meta && <span className={`w-1.5 h-1.5 rounded-full ${meta.dot}`} />}
                      <span>{meta ? meta.label : "Auto"}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <button
            type="button"
            disabled={isStarting || !activeProblem}
            onClick={() => activeProblem && onEnterDojo(activeProblem.id, selectedBelt)}
            className="group h-11 px-6 rounded-xl bg-torii hover:bg-orange-500 disabled:opacity-50 text-white text-sm font-semibold flex items-center justify-center gap-2 transition-all duration-200 ease-dojo shadow-[0_8px_24px_rgba(234,88,12,0.22)] hover:shadow-[0_10px_28px_rgba(234,88,12,0.34)] active:scale-[0.98]"
          >
            <span>{isStarting ? "Starting Session..." : "Enter Dojo"}</span>
            <ArrowRight className="w-4 h-4 transition-transform duration-200 group-hover:translate-x-0.5" />
          </button>
        </div>

        {/* Demo-Only Seeded Sessions (clearly not a real candidate run) */}
        <div
          className="mt-8 p-4 rounded-2xl border border-dashed border-amber-500/30 bg-amber-500/[0.04] animate-dojo-fade-up"
          style={{ animationDelay: "260ms" }}
        >
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1 mb-3">
            <span className="text-[10px] font-mono tracking-[0.16em] uppercase text-amber-400/90">
              Demo
            </span>
            <span className="text-xs text-slate-400">
              Seeded sessions, not a real candidate run.
            </span>
          </div>
          <p className="text-[11px] text-slate-500 mb-3 leading-relaxed">
            Jump straight to a stage to show the panel or the scorecard. These sessions are
            excluded from quota and statistics.
          </p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {[
              { stage: "mid_clarifying", label: "Mid-clarification" },
              { stage: "requirements_complete", label: "Requirements complete" },
              { stage: "deep_dive", label: "Deep dive" },
              { stage: "wrap_ready", label: "Wrap-ready" },
            ].map((demo) => (
              <button
                key={demo.stage}
                type="button"
                disabled={isStarting || !activeProblem}
                onClick={() => activeProblem && onStartDemo(demo.stage)}
                className="h-9 px-2.5 rounded-lg border border-amber-500/25 bg-amber-500/[0.06] hover:bg-amber-500/[0.12] disabled:opacity-50 text-[11px] font-medium text-amber-200/90 transition-colors"
                title={`Start a seeded demo at the ${demo.stage} fixture`}
              >
                {demo.label}
              </button>
            ))}
          </div>
        </div>

        {/* Panel Specialists & Belt Ranks Strip (Matches OG Card Bottom Bar) */}
        <div
          className="mt-10 pt-6 border-t border-white/[0.08] animate-dojo-fade-up"
          style={{ animationDelay: "300ms" }}
        >
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-2">
              {PANEL_AGENT_IDS.map((id) => {
                const agent = AGENTS[id];
                const isOpen = inspectedAgent === id;
                const dotColor = AGENT_DOT_COLORS[id];
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setInspectedAgent(isOpen ? null : id)}
                    className={`h-8 px-3 rounded-full text-xs font-medium border flex items-center gap-2 transition-all duration-150 ${
                      isOpen
                        ? `${agent.activePillClass}`
                        : "bg-[#111622]/85 border-white/[0.08] text-slate-300 hover:text-white hover:border-white/[0.18]"
                    }`}
                  >
                    <span className={`w-2 h-2 rounded-full shrink-0 ${dotColor}`} />
                    <span>{agent.shortName}</span>
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2.5">
              <span className="text-[11px] font-mono tracking-[0.14em] text-slate-500 uppercase">
                Belt Ranks
              </span>
              <div className="flex items-center gap-1.5">
                {RANK_BELT_KEYS.map((b) => {
                  const meta = BELTS[b];
                  const isActive = selectedBelt === b;
                  return (
                    <button
                      key={b}
                      type="button"
                      onClick={() => onSelectBelt(isActive ? "" : b)}
                      title={`${meta.label} — click to ${isActive ? "reset to Auto" : "set target belt"}`}
                      aria-label={`Set target belt to ${meta.label}`}
                      className={`w-3 h-3 rounded-full transition-transform duration-150 ${meta.dot} ${
                        isActive
                          ? "scale-125 ring-2 ring-white/80 ring-offset-2 ring-offset-obsidian"
                          : "opacity-85 hover:opacity-100 hover:scale-110"
                      }`}
                    />
                  );
                })}
              </div>
            </div>
          </div>

          {inspectedAgent && (
            <div className="mt-3 p-3.5 rounded-xl bg-tatami/80 border border-white/[0.08] flex items-center justify-between gap-4 animate-dojo-scale-in">
              <div className="flex items-center gap-3 min-w-0">
                {(() => {
                  const a = AGENTS[inspectedAgent];
                  const Icon = a.icon;
                  return (
                    <>
                      <div
                        className={`w-8 h-8 rounded-lg border flex items-center justify-center shrink-0 ${a.crestClass}`}
                      >
                        <Icon className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-semibold text-slate-100">{a.name}</span>
                        </div>
                        <p className="text-xs text-slate-400 mt-0.5">{a.focus}</p>
                      </div>
                    </>
                  );
                })()}
              </div>
              <ChevronRight className="w-3.5 h-3.5 text-slate-600 shrink-0" />
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
