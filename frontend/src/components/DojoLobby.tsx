"use client";

import React, { useState } from "react";
import {
  Activity,
  ArrowRight,
  BarChart3,
  ChevronRight,
  Settings,
  SlidersHorizontal,
} from "lucide-react";
import { AGENTS, BELTS, formatProviderName, PANEL_AGENT_IDS } from "@/lib/dojo-constants";
import type { AgentId, ProblemMeta } from "@/lib/types";

interface DojoLobbyProps {
  problems: ProblemMeta[];
  selectedProblem: string;
  selectedBelt: string;
  onSelectProblem: (problemId: string) => void;
  onSelectBelt: (belt: string) => void;
  onEnterDojo: (problemId: string, belt: string) => void;
  isStarting: boolean;
  providerLabel: string;
  jevEnabled: boolean;
  traceCount: number;
  onOpenBenchmarks: () => void;
  onOpenConfig: () => void;
  onOpenTraces: () => void;
}

const BELT_OPTIONS = ["", "white", "yellow", "green", "blue", "black"];

export function DojoLobby({
  problems,
  selectedProblem,
  selectedBelt,
  onSelectProblem,
  onSelectBelt,
  onEnterDojo,
  isStarting,
  providerLabel,
  jevEnabled,
  traceCount,
  onOpenBenchmarks,
  onOpenConfig,
  onOpenTraces,
}: DojoLobbyProps) {
  const [inspectedAgent, setInspectedAgent] = useState<AgentId | null>(null);
  const [showBeltPicker, setShowBeltPicker] = useState<boolean>(false);

  const activeProblem = problems.find((p) => p.id === selectedProblem) || problems[0];

  return (
    <div className="min-h-screen bg-sumi-vignette bg-tatami-grid flex flex-col">
      {/* Minimalist Header */}
      <header className="h-16 px-6 sm:px-10 flex items-center justify-between max-w-5xl w-full mx-auto">
        <div className="flex items-center gap-2.5 select-none">
          <div className="w-7 h-7 rounded-lg bg-torii/15 border border-torii/40 flex items-center justify-center">
            <span className="font-kanji text-xs font-bold text-torii">道</span>
          </div>
          <span className="font-bold tracking-tight text-slate-100 text-[15px]">
            Design<span className="text-slate-400 font-medium">Dojo</span>
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenBenchmarks}
            className="h-9 px-3 rounded-lg bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.07] text-xs text-slate-300 hover:text-white flex items-center gap-1.5 transition-colors duration-150"
            title="Inspect 9-model benchmark & Guard Rescue proof"
          >
            <BarChart3 className="w-3.5 h-3.5 text-torii" />
            <span className="hidden sm:inline">Benchmarks</span>
            <span className="font-mono text-[10px] text-torii/90 hidden md:inline">9M</span>
          </button>

          <button
            type="button"
            onClick={onOpenTraces}
            className="h-9 px-3 rounded-lg bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.07] text-xs text-slate-400 hover:text-slate-200 flex items-center gap-1.5 transition-colors duration-150"
            title="Inspect execution traces"
          >
            <Activity className="w-3.5 h-3.5 text-katana" />
            <span className="hidden sm:inline">Traces</span>
            {traceCount > 0 && (
              <span className="font-mono text-[10px] text-slate-500">{traceCount}</span>
            )}
          </button>

          <button
            type="button"
            onClick={onOpenConfig}
            className="h-9 px-3 rounded-lg bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.07] text-xs text-slate-400 hover:text-slate-200 flex items-center gap-2 transition-colors duration-150"
            title="Configure LLM provider & OpenJev verifier"
          >
            <span className="w-1.5 h-1.5 rounded-full bg-bamboo" />
            <span className="font-mono text-[11px] hidden sm:inline">
              {formatProviderName(providerLabel)}
            </span>
            {jevEnabled && (
              <span className="hidden sm:inline px-1.5 py-0.5 rounded bg-bamboo/15 text-bamboo font-mono text-[10px]">
                +Jev
              </span>
            )}
            <Settings className="w-3.5 h-3.5" />
          </button>
        </div>
      </header>

      {/* Main Centered Content */}
      <main className="flex-1 flex flex-col justify-center px-6 sm:px-10 py-10 max-w-4xl w-full mx-auto">
        {/* Restrained Hero */}
        <div className="mb-10 animate-dojo-fade-up">
          <p className="text-[11px] font-mono tracking-[0.18em] text-slate-500 uppercase mb-3">
            System Design Arena
          </p>
          <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-slate-50 leading-tight">
            Choose a challenge to begin.
          </h1>
          <p className="text-sm text-slate-400 mt-2.5 max-w-lg leading-relaxed">
            Clarify requirements before sketching. Defend every trade-off under pressure.
          </p>
        </div>

        {/* 2x2 Explorable Kata Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          {problems.map((problem, idx) => {
            const isSelected = problem.id === selectedProblem;
            const belt = BELTS[problem.belt] || BELTS.white;

            return (
              <button
                key={problem.id}
                type="button"
                onClick={() => onSelectProblem(problem.id)}
                style={{ animationDelay: `${idx * 55}ms` }}
                className={`group text-left p-5 rounded-2xl border transition-all duration-200 ease-dojo animate-dojo-fade-up focus:outline-none focus-visible:ring-2 focus-visible:ring-torii/60 ${
                  isSelected
                    ? "bg-elevated/90 border-torii/50 shadow-[0_0_32px_rgba(234,88,12,0.08)] -translate-y-0.5"
                    : "bg-tatami/70 border-white/[0.07] hover:border-white/[0.16] hover:bg-tatami hover:-translate-y-0.5"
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
                    <span>{belt.label}</span>
                  </span>
                </div>

                <p className="text-xs text-slate-400 mt-2.5 line-clamp-2 leading-relaxed">
                  {problem.prompt}
                </p>
              </button>
            );
          })}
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

        {/* Quiet Optional Panel Explorer (Collapsed until user clicks) */}
        <div
          className="mt-12 pt-6 border-t border-white/[0.05] animate-dojo-fade-up"
          style={{ animationDelay: "300ms" }}
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] text-slate-500 mr-1">Panel</span>
            {PANEL_AGENT_IDS.map((id) => {
              const agent = AGENTS[id];
              const Icon = agent.icon;
              const isOpen = inspectedAgent === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => setInspectedAgent(isOpen ? null : id)}
                  className={`h-8 px-2.5 rounded-full text-[11px] border flex items-center gap-1.5 transition-all duration-150 ${
                    isOpen
                      ? `${agent.activePillClass}`
                      : "bg-transparent border-white/[0.07] text-slate-400 hover:text-slate-200 hover:border-white/[0.15]"
                  }`}
                >
                  <Icon className="w-3 h-3" />
                  <span>{agent.shortName}</span>
                </button>
              );
            })}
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
