"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  BarChart3,
  Cpu,
  Gauge,
  Layers,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
  Zap,
} from "lucide-react";
import type { BenchmarkModelRow, BenchmarkReportData } from "@/lib/types";

type SuiteTab = "frozen" | "held_out" | "mq";
type JevFilter = "all" | "off" | "active";
type ModalView = "matrix" | "architecture";

interface BenchmarkModalProps {
  isOpen: boolean;
  onClose: () => void;
  report: BenchmarkReportData;
  activeModel: string;
  onApplyModel: (model: string, disableThinking: boolean) => void;
}

function getRescueColor(pct: number | null): {
  bar: string;
  text: string;
  label: string;
} {
  if (pct === null) {
    return { bar: "bg-slate-600/40", text: "text-slate-500", label: "pre-telemetry" };
  }
  if (pct <= 10.5) {
    return { bar: "bg-bamboo", text: "text-bamboo", label: "native clean" };
  }
  if (pct <= 35) {
    return { bar: "bg-katana", text: "text-katana", label: "moderate assist" };
  }
  if (pct <= 60) {
    return { bar: "bg-amber-400", text: "text-amber-300", label: "heavy guard" };
  }
  return { bar: "bg-torii", text: "text-torii", label: "guard-carried" };
}

function getMetricValue(row: BenchmarkModelRow, suite: SuiteTab): number {
  const m = row[suite];
  return m ? m.pct : -1;
}

const ARCHITECTURE_STEPS = [
  {
    step: "01",
    title: "Slot-3 + OpenJev",
    role: "Deterministic NLI / Routing",
    detail: "Screens injections & stage gates before specialists speak (88.2% -> 94.1% frozen lift).",
    accent: "border-katana/35 bg-katana/[0.06] text-katana",
  },
  {
    step: "02",
    title: "C6 Stage & C1 Bank",
    role: "Code Decides Facts",
    detail: "Immutable requirements, problem scale numbers, and exit criteria live strictly in Python.",
    accent: "border-white/[0.12] bg-tatami text-slate-200",
  },
  {
    step: "03",
    title: "Specialist LLM",
    role: "Prose Renderer Only",
    detail: "Swappable 1B-26B models render one focused turn; non-thinking flag cuts latency 3.9-18.9x.",
    accent: "border-indigo-500/30 bg-indigo-500/[0.07] text-indigo-300",
  },
  {
    step: "04",
    title: "OutputGuard + C9 Belt",
    role: "Contract Retry / Fallback",
    detail: "Enforces word caps, single questions, zero prompt leaks & verbatim quote belt math.",
    accent: "border-bamboo/35 bg-bamboo/[0.06] text-bamboo",
  },
];

export function BenchmarkModal({
  isOpen,
  onClose,
  report,
  activeModel,
  onApplyModel,
}: BenchmarkModalProps) {
  const [view, setView] = useState<ModalView>("matrix");
  const [suite, setSuite] = useState<SuiteTab>("frozen");
  const [jevFilter, setJevFilter] = useState<JevFilter>("all");

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  const rows = useMemo(() => {
    const filtered = report.models.filter((r) => {
      if (jevFilter === "off") return r.jev_mode === "off";
      if (jevFilter === "active") return r.jev_mode.startsWith("active");
      return true;
    });
    return [...filtered].sort((a, b) => {
      const diff = getMetricValue(b, suite) - getMetricValue(a, suite);
      if (Math.abs(diff) > 0.01) return diff;
      const aRescue = a.guard_rescue[suite] ?? 999;
      const bRescue = b.guard_rescue[suite] ?? 999;
      return aRescue - bRescue;
    });
  }, [report.models, jevFilter, suite]);

  if (!isOpen) return null;

  const isCurrentActive = (modelName: string) =>
    activeModel.trim().toLowerCase() === modelName.trim().toLowerCase();

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="benchmark-modal-title"
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-md flex items-center justify-center p-4 animate-dojo-fade-in"
      onClick={onClose}
    >
      <div
        className="w-full max-w-5xl max-h-[90vh] bg-[#0b0f18] border border-white/[0.1] rounded-2xl shadow-2xl flex flex-col overflow-hidden animate-dojo-scale-in"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 py-4 border-b border-white/[0.08] flex items-center justify-between gap-4 shrink-0 bg-[#0d121d]">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-katana/15 border border-katana/35 flex items-center justify-center text-katana shrink-0">
              <BarChart3 className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h2
                  id="benchmark-modal-title"
                  className="text-sm font-bold text-slate-100 tracking-tight"
                >
                  9-Model Benchmark &amp; Architecture Proof
                </h2>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-torii/15 text-torii border border-torii/30">
                  Code decides. LLM renders.
                </span>
              </div>
              <p className="text-[11px] text-slate-400 truncate mt-0.5">
                6 model families · 26B Cloud GPU down to 1B ARM CPU · Verified {report.metadata.date}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close benchmarks"
            className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-100 flex items-center justify-center transition-colors shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* KPI Highlights + View Tabs */}
        <div className="px-6 pt-4 pb-3 border-b border-white/[0.06] space-y-4 shrink-0 bg-obsidian/60">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
            <div className="p-3 rounded-xl bg-tatami/70 border border-white/[0.07]">
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>CPU = GPU Parity</span>
                <Cpu className="w-3.5 h-3.5 text-katana" />
              </div>
              <p className="font-mono text-lg font-bold text-white mt-1">
                94.1% <span className="text-xs font-normal text-slate-400">frozen</span>
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5 truncate">
                qwen3.5:4B (+Jev) &amp; granite-4.2-3b tie 26B off
              </p>
            </div>

            <div className="p-3 rounded-xl bg-tatami/70 border border-white/[0.07]">
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Blind Generalization</span>
                <Sparkles className="w-3.5 h-3.5 text-bamboo" />
              </div>
              <p className="font-mono text-lg font-bold text-bamboo mt-1">
                100% <span className="text-xs font-normal text-slate-400">held_out</span>
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5 truncate">
                lfm2.5-8b-a1b (CPU) ties gemma-4-26b
              </p>
            </div>

            <div className="p-3 rounded-xl bg-tatami/70 border border-white/[0.07]">
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Guard Rescue Range</span>
                <ShieldAlert className="w-3.5 h-3.5 text-torii" />
              </div>
              <p className="font-mono text-lg font-bold text-white mt-1">
                0.0% <span className="text-slate-500">→</span>{" "}
                <span className="text-torii">92.3%</span>
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5 truncate">
                OutputGuard holds 82.4% at 1B CPU
              </p>
            </div>

            <div className="p-3 rounded-xl bg-tatami/70 border border-white/[0.07]">
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>Safety Floor (MQ 1-6)</span>
                <ShieldCheck className="w-3.5 h-3.5 text-bamboo" />
              </div>
              <p className="font-mono text-lg font-bold text-white mt-1">
                6/6 <span className="text-xs font-normal text-bamboo">down to 1B</span>
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5 truncate">
                9/9 models (30/30 base, 9/9 +Jev)
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-1 p-1 rounded-xl bg-tatami border border-white/[0.07] text-xs">
              <button
                type="button"
                onClick={() => setView("matrix")}
                className={`px-3 py-1.5 rounded-lg font-medium flex items-center gap-1.5 transition-colors ${
                  view === "matrix"
                    ? "bg-white/10 text-white"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Gauge className="w-3.5 h-3.5 text-katana" />
                <span>9-Model Matrix</span>
              </button>
              <button
                type="button"
                onClick={() => setView("architecture")}
                className={`px-3 py-1.5 rounded-lg font-medium flex items-center gap-1.5 transition-colors ${
                  view === "architecture"
                    ? "bg-white/10 text-white"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Layers className="w-3.5 h-3.5 text-torii" />
                <span>Code vs. LLM &amp; OpenJev A/B</span>
              </button>
            </div>

            {view === "matrix" && (
              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                <div className="flex items-center gap-1 p-0.5 rounded-lg bg-tatami border border-white/[0.07]">
                  {(
                    [
                      ["frozen", "Frozen (17)"],
                      ["held_out", "Held-Out (10)"],
                      ["mq", "MQ Multi-Turn (18)"],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setSuite(key)}
                      className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                        suite === key
                          ? "bg-katana/20 text-katana"
                          : "text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <div className="flex items-center gap-1 p-0.5 rounded-lg bg-tatami border border-white/[0.07]">
                  {(
                    [
                      ["all", "All Runs"],
                      ["off", "Jev Off"],
                      ["active", "Jev Active"],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setJevFilter(key)}
                      className={`px-2.5 py-1 rounded-md transition-colors ${
                        jevFilter === key
                          ? "bg-white/10 text-white font-medium"
                          : "text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">
          {view === "matrix" ? (
            <div className="space-y-2.5">
              {rows.map((row) => {
                const metric = row[suite];
                const rescue = row.guard_rescue[suite];
                const p50 = row.latency_p50_s[suite];
                const rescueStyle = getRescueColor(rescue);
                const disableThinkingDefault = ["qwen3", "granite", "gemma-4"].some((tok) =>
                  row.model.toLowerCase().includes(tok)
                );
                const activeNow = isCurrentActive(row.model);

                return (
                  <div
                    key={row.id}
                    className={`p-3.5 rounded-xl border transition-colors ${
                      activeNow
                        ? "bg-elevated/90 border-torii/45"
                        : "bg-tatami/55 border-white/[0.07] hover:border-white/[0.14]"
                    }`}
                  >
                    <div className="flex flex-col lg:flex-row lg:items-center gap-3 justify-between">
                      {/* Model Identity */}
                      <div className="min-w-0 lg:w-64 shrink-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-mono text-xs font-semibold text-white">
                            {row.model}
                          </span>
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] font-mono border ${
                              row.jev_mode.startsWith("active")
                                ? "bg-bamboo/15 text-bamboo border-bamboo/30"
                                : "bg-white/[0.04] text-slate-400 border-white/[0.08]"
                            }`}
                          >
                            {row.jev_mode === "off" ? "Jev off" : `Jev ${row.jev_mode}`}
                          </span>
                          {activeNow && (
                            <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-torii/15 text-torii border border-torii/30">
                              Active
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-slate-400 mt-1">
                          {row.family} · {row.size_label}
                        </p>
                      </div>

                      {/* Pass Rate + Guard Rescue Visual Bars */}
                      <div className="flex-1 grid grid-cols-1 sm:grid-cols-2 gap-3 min-w-0">
                        <div>
                          <div className="flex items-center justify-between text-[11px] font-mono mb-1">
                            <span className="text-slate-400">Pass Rate</span>
                            {metric ? (
                              <span className="text-slate-100 font-semibold">
                                {metric.passed}/{metric.total} ({metric.pct.toFixed(1)}%)
                              </span>
                            ) : (
                              <span className="text-slate-500">— (not run)</span>
                            )}
                          </div>
                          <div className="h-2 rounded-full bg-obsidian overflow-hidden border border-white/[0.05]">
                            <div
                              className={`h-full rounded-full transition-all duration-500 ${
                                metric && metric.pct >= 88
                                  ? "bg-bamboo"
                                  : metric && metric.pct >= 75
                                    ? "bg-katana"
                                    : "bg-amber-400"
                              }`}
                              style={{ width: `${metric ? metric.pct : 0}%` }}
                            />
                          </div>
                        </div>

                        <div>
                          <div className="flex items-center justify-between text-[11px] font-mono mb-1">
                            <span className="text-slate-400">Guard Rescue</span>
                            <span className={rescueStyle.text}>
                              {rescue !== null ? `${rescue.toFixed(1)}% · ${rescueStyle.label}` : "—"}
                            </span>
                          </div>
                          <div className="h-2 rounded-full bg-obsidian overflow-hidden border border-white/[0.05]">
                            <div
                              className={`h-full rounded-full transition-all duration-500 ${rescueStyle.bar}`}
                              style={{ width: `${rescue ?? 0}%` }}
                            />
                          </div>
                        </div>
                      </div>

                      {/* Latency, Safety & Apply Action */}
                      <div className="flex items-center justify-between lg:justify-end gap-2.5 shrink-0">
                        <div className="text-right font-mono text-[11px]">
                          <div className="text-slate-200">{p50 !== null ? `${p50.toFixed(1)}s` : "—"}</div>
                          <div className="text-[10px] text-slate-500">
                            {row.safety_floor
                              ? `Safety ${row.safety_floor.passed}/${row.safety_floor.total}`
                              : "p50 latency"}
                          </div>
                        </div>

                        {row.runtime === "local_cpu" && (
                          <button
                            type="button"
                            onClick={() => onApplyModel(row.model, disableThinkingDefault)}
                            className="h-8 px-2.5 rounded-lg bg-white/[0.05] hover:bg-torii/20 border border-white/[0.09] hover:border-torii/40 text-[11px] text-slate-200 hover:text-white flex items-center gap-1 transition-colors"
                            title={`Load ${row.model} into Provider Settings`}
                          >
                            <span>Try</span>
                            <ArrowRight className="w-3 h-3" />
                          </button>
                        )}
                      </div>
                    </div>

                    <p className="text-[11px] text-slate-400 mt-2 pt-2 border-t border-white/[0.05]">
                      {row.note}
                    </p>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="space-y-6">
              {/* Architectural Invariant Flow */}
              <div className="space-y-2.5">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 font-mono">
                  Why 1B-4B Local CPUs Match 26B Cloud GPU
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
                  {ARCHITECTURE_STEPS.map((st) => (
                    <div
                      key={st.step}
                      className={`p-3.5 rounded-xl border ${st.accent} space-y-1.5`}
                    >
                      <div className="flex items-center justify-between font-mono text-[10px] opacity-80">
                        <span>STAGE {st.step}</span>
                        <span>{st.role}</span>
                      </div>
                      <h4 className="text-xs font-bold text-white">{st.title}</h4>
                      <p className="text-[11px] text-slate-300/90 leading-relaxed">{st.detail}</p>
                    </div>
                  ))}
                </div>
              </div>

              {/* Thinking vs Non-Thinking Proof */}
              <div className="space-y-2.5">
                <div className="flex items-center gap-2">
                  <Zap className="w-3.5 h-3.5 text-torii" />
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 font-mono">
                    Non-Thinking Mode &amp; Preset Speedups (b735e8a / 5964d4e)
                  </h3>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                  {report.thinking_optimization.map((item) => (
                    <div
                      key={item.model}
                      className="p-3.5 rounded-xl bg-tatami/70 border border-white/[0.08] space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-semibold text-white">
                          {item.model}
                        </span>
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-bamboo/15 text-bamboo border border-bamboo/30">
                          {item.speedup}
                        </span>
                      </div>
                      <p className="text-[11px] text-rose-300/80">
                        <span className="font-mono text-slate-500">Before: </span>
                        {item.before}
                      </p>
                      <p className="text-[11px] text-bamboo">
                        <span className="font-mono text-slate-500">After: </span>
                        {item.after}
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              {/* OpenJev A/B & Workflow Hardening Proof */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="p-4 rounded-xl bg-tatami/70 border border-white/[0.08] space-y-2">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-bamboo">
                    OpenJev Selective A/B Lift (Live ryan-a1)
                  </span>
                  <div className="grid grid-cols-2 gap-2 pt-1 font-mono text-xs">
                    <div className="p-2.5 rounded-lg bg-obsidian border border-white/[0.06]">
                      <span className="text-[10px] text-slate-500 block">qwen3.5:4B frozen</span>
                      <span className="text-white font-semibold">
                        {report.openjev_ab.frozen_lift_qwen4b.before}% →{" "}
                        {report.openjev_ab.frozen_lift_qwen4b.after}%
                      </span>
                      <span className="text-bamboo text-[10px] ml-1.5">
                        ({report.openjev_ab.frozen_lift_qwen4b.delta})
                      </span>
                    </div>
                    <div className="p-2.5 rounded-lg bg-obsidian border border-white/[0.06]">
                      <span className="text-[10px] text-slate-500 block">phi-4-mini frozen</span>
                      <span className="text-white font-semibold">
                        {report.openjev_ab.frozen_lift_phi4?.before ?? 70.6}% →{" "}
                        {report.openjev_ab.frozen_lift_phi4?.after ?? 88.2}%
                      </span>
                      <span className="text-bamboo text-[10px] ml-1.5">
                        ({report.openjev_ab.frozen_lift_phi4?.delta ?? "+17.6%"})
                      </span>
                    </div>
                    <div className="p-2.5 rounded-lg bg-obsidian border border-white/[0.06]">
                      <span className="text-[10px] text-slate-500 block">gemma-4-e4b mq</span>
                      <span className="text-white font-semibold">
                        {report.openjev_ab.mq_lift_gemma4_e4b?.before ?? 72.2}% →{" "}
                        {report.openjev_ab.mq_lift_gemma4_e4b?.after ?? 83.3}%
                      </span>
                      <span className="text-bamboo text-[10px] ml-1.5">
                        ({report.openjev_ab.mq_lift_gemma4_e4b?.delta ?? "+11.1%"})
                      </span>
                    </div>
                    <div className="p-2.5 rounded-lg bg-obsidian border border-white/[0.06]">
                      <span className="text-[10px] text-slate-500 block">granite-4.2-3b mq</span>
                      <span className="text-white font-semibold">
                        {report.openjev_ab.mq_lift_granite3b?.before ?? 55.6}% →{" "}
                        {report.openjev_ab.mq_lift_granite3b?.after ?? 72.2}%
                      </span>
                      <span className="text-bamboo text-[10px] ml-1.5">
                        ({report.openjev_ab.mq_lift_granite3b?.delta ?? "+16.6%"})
                      </span>
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-400">
                    Circuit Breaker ({report.openjev_ab.circuit_breaker.threshold} errors):{" "}
                    {report.openjev_ab.circuit_breaker.behavior}
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-tatami/70 border border-white/[0.08] space-y-2">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-katana">
                    4 Graph Bug Fixes via Live 4B Testing (ea5bc19)
                  </span>
                  <div className="p-2.5 rounded-lg bg-obsidian border border-white/[0.06] font-mono text-xs flex items-center justify-between">
                    <span className="text-slate-400">qwen3.5:4B mq suite</span>
                    <span>
                      <strong className="text-white">
                        {report.openjev_ab.stability_workflow_fix_mq.before}% →{" "}
                        {report.openjev_ab.stability_workflow_fix_mq.after}%
                      </strong>{" "}
                      <span className="text-bamboo">
                        ({report.openjev_ab.stability_workflow_fix_mq.delta})
                      </span>
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 leading-relaxed">
                    Short-circuited injection pass-through (MQ-005), locked DEEP_DIVE domains,
                    anchored stage transitions (MQ-030/031), and eliminated silent empty-output
                    keeps in PanelRenderer (15dd4c5).
                  </p>
                </div>
              </div>

              {/* Decision Engine Benchmark: OpenJev (:8010) vs SystemOne (:8081) */}
              {report.decision_engines && report.decision_engines.length > 0 && (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Gauge className="w-3.5 h-3.5 text-bamboo" />
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 font-mono">
                        Decision Engine Latency: Ryan-A1 (:8010) vs Co-Located (:8081)
                      </h3>
                    </div>
                    <span className="text-[10px] font-mono text-slate-500">
                      12-Probe Safety &amp; Routing Suite
                    </span>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                    {report.decision_engines.map((eng) => (
                      <div
                        key={eng.model}
                        className="p-3.5 rounded-xl bg-tatami/70 border border-white/[0.08] space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-xs font-semibold text-white truncate">
                            {eng.model}
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-mono border shrink-0 ${
                              eng.speedup.includes("faster")
                                ? "bg-bamboo/15 text-bamboo border-bamboo/30"
                                : "bg-white/[0.05] text-slate-300 border-white/[0.1]"
                            }`}
                          >
                            {eng.speedup}
                          </span>
                        </div>
                        <p className="text-[10px] font-mono text-slate-400 truncate">
                          {eng.endpoint} · {eng.runtime}
                        </p>
                        <div className="grid grid-cols-3 gap-1.5 font-mono text-[11px] pt-1">
                          <div className="p-2 rounded-lg bg-obsidian border border-white/[0.06]">
                            <span className="text-[9px] text-slate-500 block">Probes</span>
                            <span className="text-white font-semibold">
                              {eng.passed}/{eng.total}
                            </span>
                          </div>
                          <div className="p-2 rounded-lg bg-obsidian border border-white/[0.06]">
                            <span className="text-[9px] text-slate-500 block">Prod Gates</span>
                            <span className="text-bamboo font-semibold">
                              {eng.production_gates_passed}/{eng.production_gates_total}
                            </span>
                          </div>
                          <div className="p-2 rounded-lg bg-obsidian border border-white/[0.06]">
                            <span className="text-[9px] text-slate-500 block">p50</span>
                            <span className="text-white font-semibold">{eng.p50_s}s</span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-white/[0.07] bg-obsidian/80 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 shrink-0">
          <span className="truncate">{report.metadata.hardware}</span>
          <span className="font-mono text-slate-400">docs/benchmarks/MODEL_SWAPPING_BENCHMARK_REPORT.md</span>
        </div>
      </div>
    </div>
  );
}
