"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  Check,
  Clock,
  Copy,
  FileJson,
  RefreshCw,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { AGENTS } from "@/lib/dojo-constants";
import type { MessageSender, TraceDetail, TraceStats, TraceSummary } from "@/lib/types";

interface TraceDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  traces: TraceSummary[];
  traceStats: TraceStats | null;
  selectedTraceId: string | null;
  selectedTraceDetail: TraceDetail | null;
  isLoadingDetail: boolean;
  onSelectTrace: (traceId: string) => void;
  onRefresh: () => void;
  onClearAll: () => void;
}

type TraceFilterTab = "all" | "live" | "slow";

function formatDuration(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return "0ms";
  if (ms >= 1000) return `${(ms / 1000).toFixed(ms >= 10000 ? 1 : 2)}s`;
  return `${Math.round(ms * 10) / 10}ms`;
}

function formatCompactTokens(n: number): string {
  if (!Number.isFinite(n) || n <= 0) return "0";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 10_000) return `${(n / 1000).toFixed(1)}k`;
  return n.toLocaleString();
}

function isLiveTrace(t: TraceSummary): boolean {
  if (t.total_tokens > 0 || t.duration_ms >= 50) return true;
  const prov = (t.provider || "").toLowerCase();
  return prov !== "" && prov !== "rule" && prov !== "mock";
}

function asRecord(val: unknown): Record<string, unknown> {
  return val && typeof val === "object" && !Array.isArray(val)
    ? (val as Record<string, unknown>)
    : {};
}

function asStringList(val: unknown): string[] {
  if (!Array.isArray(val)) return [];
  return val.map((item) => String(item || "").trim()).filter(Boolean);
}

const SPAN_LABELS: Record<string, string> = {
  turn: "Turn (total)",
  turn_analyzer: "Turn Analyzer",
  "openjev.decide": "OpenJev Verify",
  "moderator.route": "Moderator Routing",
  "turn.overhead": "Checkpoint & Overhead",
};

export function TraceDrawer({
  isOpen,
  onClose,
  traces,
  traceStats,
  selectedTraceId,
  selectedTraceDetail,
  isLoadingDetail,
  onSelectTrace,
  onRefresh,
  onClearAll,
}: TraceDrawerProps) {
  const [search, setSearch] = useState("");
  const [filterTab, setFilterTab] = useState<TraceFilterTab>("all");
  const [showJson, setShowJson] = useState(false);
  const [copied, setCopied] = useState(false);

  // Keep the drawer mounted through the exit transition, then unmount it.
  const [drawerMounted, setDrawerMounted] = useState(isOpen);
  const [drawerVisible, setDrawerVisible] = useState(isOpen);
  useEffect(() => {
    if (isOpen) {
      setDrawerMounted(true);
      const frame = window.requestAnimationFrame(() => setDrawerVisible(true));
      return () => window.cancelAnimationFrame(frame);
    }
    setDrawerVisible(false);
    const timer = window.setTimeout(() => setDrawerMounted(false), 300);
    return () => window.clearTimeout(timer);
  }, [isOpen]);

  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCloseRef.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return traces.filter((t) => {
      if (filterTab === "live" && !isLiveTrace(t)) return false;
      if (filterTab === "slow" && t.duration_ms < 2000) return false;
      if (!q) return true;
      return (
        t.active_speaker.toLowerCase().includes(q) ||
        t.stage.toLowerCase().includes(q) ||
        t.user_message.toLowerCase().includes(q) ||
        t.model.toLowerCase().includes(q) ||
        t.problem_id.toLowerCase().includes(q)
      );
    });
  }, [traces, search, filterTab]);

  if (!drawerMounted) return null;

  const handleCopy = () => {
    if (!selectedTraceDetail) return;
    navigator.clipboard.writeText(JSON.stringify(selectedTraceDetail, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  // Merge non-guard attributes across spans cleanly for structured rendering
  const mergedAttrs: Record<string, unknown> = {};
  if (selectedTraceDetail) {
    for (const sp of selectedTraceDetail.spans || []) {
      for (const [k, v] of Object.entries(sp.attributes || {})) {
        if (!k.startsWith("output_guard_")) {
          mergedAttrs[k] = v;
        }
      }
    }
  }

  const timingsMs = asRecord(mergedAttrs.timings_ms);
  const hasGranularTimings =
    typeof timingsMs.turn_analyzer_ms === "number" ||
    typeof timingsMs.speaker_ms === "number" ||
    typeof timingsMs.moderator_ms === "number";

  const analyzerModel = String(mergedAttrs.analyzer_model || "").trim();
  const analysisUsage = asRecord(mergedAttrs.turn_analysis_usage);
  const analysisTok = Number(analysisUsage.total_tokens || 0);
  const turnIntent = String(mergedAttrs.turn_analysis_intent || "").trim();
  const skillArb = asRecord(mergedAttrs.skill_arbitration);
  const skillSelected = typeof skillArb.selected === "string" ? skillArb.selected : "";
  const skillTriggered = asStringList(skillArb.triggered);
  const toolsUsed = asStringList(mergedAttrs.tools_used);

  const jevMode = String(mergedAttrs.jev_mode || "off");
  const jevInvoked = Boolean(mergedAttrs.jev_invoked);
  const jevLatencyMs = Number(mergedAttrs.jev_latency_ms || 0);
  const jevApplied = asStringList(mergedAttrs.jev_applied);

  const activeFlags: string[] = [];
  if (mergedAttrs.budget_degraded) activeFlags.push("Budget Degraded");
  if (mergedAttrs.non_english_detected) activeFlags.push("Non-English Input");
  if (mergedAttrs.input_translated) activeFlags.push("Translated");
  if (mergedAttrs.input_truncated) activeFlags.push("Input Truncated");

  const selectedAgent = selectedTraceDetail
    ? AGENTS[selectedTraceDetail.active_speaker as MessageSender] || AGENTS.analyst
    : AGENTS.analyst;

  const breakdownSteps: Array<{
    key: string;
    label: string;
    detail: string;
    ms: number;
    accentClass: string;
  }> = [];

  if (selectedTraceDetail && hasGranularTimings) {
    const anaMs = Number(timingsMs.turn_analyzer_ms || 0);
    const jevStepMs = Number(timingsMs.openjev_ms || 0);
    const modMs = Number(timingsMs.moderator_ms || 0);
    const spMs = Number(timingsMs.speaker_ms || 0);

    breakdownSteps.push({
      key: "analyzer",
      label: "Turn Analyzer",
      detail: analyzerModel
        ? `${analyzerModel}${analysisTok > 0 ? ` · ${analysisTok.toLocaleString()} tok` : ""}`
        : "offline / rule",
      ms: anaMs,
      accentClass: "bg-katana",
    });

    if (jevMode !== "off" || jevInvoked || jevStepMs >= 1) {
      breakdownSteps.push({
        key: "openjev",
        label: "OpenJev Gatekeeper",
        detail: jevInvoked ? `${jevMode} · invoked` : `${jevMode} · skipped`,
        ms: jevStepMs,
        accentClass: "bg-bamboo",
      });
    }

    breakdownSteps.push({
      key: "moderator",
      label: "Moderator & Stage Gates",
      detail: "C6 / panel balance routing",
      ms: modMs,
      accentClass: "bg-slate-400",
    });

    breakdownSteps.push({
      key: "speaker",
      label: `${selectedAgent.shortName} Reply`,
      detail: `${selectedTraceDetail.provider}/${selectedTraceDetail.model}`,
      ms: spMs,
      accentClass: "bg-torii",
    });
  }

  return (
    <div
      className={`fixed inset-0 z-50 flex justify-end bg-black/75 transition-opacity duration-300 ease-dojo ${
        drawerVisible ? "opacity-100" : "pointer-events-none opacity-0"
      }`}
      onClick={onClose}
    >
      <div
        className={`w-full max-w-4xl h-full bg-[#0b0f18] border-l border-white/[0.08] shadow-2xl flex flex-col transform-gpu transition-transform duration-300 ease-dojo ${
          drawerVisible ? "translate-x-0" : "translate-x-full"
        }`}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="h-14 px-5 border-b border-white/[0.07] flex items-center justify-between gap-4 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <Activity className="w-4 h-4 text-katana shrink-0" />
            <h3 className="text-sm font-semibold text-slate-100 shrink-0">Execution Traces</h3>
            {traceStats && (
              <div className="hidden sm:flex items-center gap-2.5 ml-2 text-[11px] font-mono text-slate-400 truncate">
                <span className="px-2 py-0.5 rounded-md bg-white/[0.04] border border-white/[0.07]">
                  {traceStats.total_traces} runs
                </span>
                <span title={`Average latency: ${traceStats.avg_duration_ms}ms`}>
                  avg {formatDuration(traceStats.avg_duration_ms)}
                </span>
                <span>·</span>
                <span title={`${traceStats.total_tokens.toLocaleString()} total tokens`}>
                  {formatCompactTokens(traceStats.total_tokens)} tok
                </span>
                {traceStats.error_count > 0 && (
                  <>
                    <span>·</span>
                    <span className="text-rose-300">{traceStats.error_count} errors</span>
                  </>
                )}
              </div>
            )}
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={onRefresh}
              className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-200 flex items-center justify-center transition-colors"
              title="Refresh"
            >
              <RefreshCw className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={onClearAll}
              className="w-8 h-8 rounded-lg hover:bg-kumite/15 text-slate-400 hover:text-rose-300 flex items-center justify-center transition-colors"
              title="Clear all traces"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-200 flex items-center justify-center transition-colors"
              title="Close"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 flex overflow-hidden">
          {/* Trace List */}
          <div className="w-72 border-r border-white/[0.07] flex flex-col shrink-0 bg-obsidian/50">
            <div className="p-3 border-b border-white/[0.06] space-y-2">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Filter traces..."
                  className="w-full bg-tatami border border-white/[0.07] rounded-lg pl-8 pr-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-katana/50"
                />
              </div>
              <div className="grid grid-cols-3 gap-1 p-0.5 rounded-lg bg-tatami/80 border border-white/[0.06] text-[10px] font-mono">
                {(
                  [
                    ["all", "All"],
                    ["live", "Live"],
                    ["slow", "Slow ≥2s"],
                  ] as const
                ).map(([tab, label]) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => setFilterTab(tab)}
                    className={`py-1 rounded-md transition-colors ${
                      filterTab === tab
                        ? "bg-white/10 text-white font-medium"
                        : "text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-2 space-y-1">
              {filtered.length === 0 ? (
                <p className="text-xs text-slate-500 text-center py-10 px-4">
                  No matching traces.
                </p>
              ) : (
                filtered.map((t) => {
                  const selected = t.trace_id === selectedTraceId;
                  const agent =
                    AGENTS[t.active_speaker as MessageSender] || AGENTS.analyst;
                  const isSlow = t.duration_ms >= 2000;
                  return (
                    <button
                      key={t.trace_id}
                      type="button"
                      onClick={() => onSelectTrace(t.trace_id)}
                      className={`w-full text-left p-2.5 rounded-xl border text-xs transition-colors ${
                        selected
                          ? "bg-elevated border-katana/40"
                          : "bg-transparent border-transparent hover:bg-white/[0.03] hover:border-white/[0.06]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-200 flex items-center gap-1.5">
                          <span
                            className={`w-1.5 h-1.5 rounded-full ${
                              t.status === "OK" ? "bg-bamboo" : "bg-kumite"
                            }`}
                          />
                          Turn {t.turn_number}
                        </span>
                        <span
                          className={`font-mono text-[11px] ${
                            isSlow ? "text-amber-400 font-medium" : "text-slate-400"
                          }`}
                        >
                          {formatDuration(t.duration_ms)}
                        </span>
                      </div>
                      <div className="flex items-center justify-between mt-1 text-[11px] text-slate-400">
                        <span>{agent.shortName}</span>
                        <span className="font-mono text-[10px] text-slate-500">
                          {t.stage}
                          {t.total_tokens > 0 ? ` · ${formatCompactTokens(t.total_tokens)} tok` : ""}
                        </span>
                      </div>
                      {t.user_message && (
                        <p className="text-[11px] text-slate-500 truncate mt-1">
                          {t.user_message}
                        </p>
                      )}
                    </button>
                  );
                })
              )}
            </div>
          </div>

          {/* Detail Waterfall */}
          <div className="flex-1 overflow-y-auto p-5">
            {isLoadingDetail ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-500">
                Loading trace...
              </div>
            ) : !selectedTraceDetail ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-500">
                Select a trace to inspect execution details.
              </div>
            ) : (
              <div className="space-y-4 animate-dojo-fade-in">
                {/* Summary Bar */}
                <div className="flex items-start justify-between gap-3 pb-4 border-b border-white/[0.07]">
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="font-semibold text-white">
                        {selectedTraceDetail.problem_id}
                      </span>
                      <span className="px-2 py-0.5 rounded-md bg-white/[0.05] border border-white/[0.08] font-mono text-[10px] text-slate-300">
                        {selectedTraceDetail.stage}
                      </span>
                      <span className="px-2 py-0.5 rounded-md bg-katana/10 border border-katana/25 text-[10px] text-katana font-medium">
                        {selectedAgent.name}
                      </span>
                      <span
                        className={`font-mono font-medium ${
                          selectedTraceDetail.duration_ms >= 2000
                            ? "text-amber-400"
                            : "text-bamboo"
                        }`}
                      >
                        {formatDuration(selectedTraceDetail.duration_ms)}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] font-mono text-slate-400">
                      <span>
                        Reply:{" "}
                        <span className="text-slate-200">
                          {selectedTraceDetail.provider}/{selectedTraceDetail.model}
                        </span>
                      </span>
                      {analyzerModel && (
                        <span>
                          Analyzer: <span className="text-slate-200">{analyzerModel}</span>
                        </span>
                      )}
                      <span>
                        {selectedTraceDetail.prompt_tokens.toLocaleString()} in +{" "}
                        {selectedTraceDetail.completion_tokens.toLocaleString()} out ={" "}
                        <span className="text-slate-200">
                          {selectedTraceDetail.total_tokens.toLocaleString()} tok
                        </span>
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => setShowJson((prev) => !prev)}
                      className="h-8 px-2.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-[11px] font-mono text-slate-300 flex items-center gap-1.5 transition-colors"
                    >
                      <FileJson className="w-3.5 h-3.5 text-katana" />
                      <span>{showJson ? "Summary" : "Raw JSON"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleCopy}
                      className="h-8 px-2.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-[11px] text-slate-300 flex items-center gap-1.5 transition-colors"
                    >
                      {copied ? (
                        <Check className="w-3.5 h-3.5 text-bamboo" />
                      ) : (
                        <Copy className="w-3.5 h-3.5" />
                      )}
                      <span>{copied ? "Copied" : "Copy"}</span>
                    </button>
                  </div>
                </div>

                {showJson ? (
                  <pre className="p-4 rounded-xl bg-obsidian border border-white/[0.07] overflow-x-auto font-mono text-[11px] text-slate-300 leading-relaxed">
                    {JSON.stringify(selectedTraceDetail, null, 2)}
                  </pre>
                ) : (
                  <div className="space-y-4">
                    {/* Turn Exchange Card */}
                    {(selectedTraceDetail.user_message || selectedTraceDetail.response_preview) && (
                      <div className="p-3.5 rounded-xl bg-obsidian/70 border border-white/[0.07] space-y-2.5 text-xs">
                        {selectedTraceDetail.user_message && (
                          <div>
                            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 block mb-0.5">
                              Candidate Input
                            </span>
                            <p className="text-slate-200 leading-relaxed break-words">
                              {selectedTraceDetail.user_message}
                            </p>
                          </div>
                        )}
                        {selectedTraceDetail.response_preview && (
                          <div className="pt-2 border-t border-white/[0.06]">
                            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 block mb-0.5">
                              {selectedAgent.shortName} Output Preview
                            </span>
                            <p className="text-slate-300 leading-relaxed break-words">
                              {selectedTraceDetail.response_preview}
                            </p>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Timing Breakdown */}
                    <div className="space-y-2">
                      <div className="flex items-center justify-between text-[11px] font-mono uppercase tracking-wider text-slate-500">
                        <span className="flex items-center gap-1.5">
                          <Clock className="w-3.5 h-3.5" />
                          <span>Execution Breakdown</span>
                        </span>
                        <span>{formatDuration(selectedTraceDetail.duration_ms)} total</span>
                      </div>

                      {hasGranularTimings ? (
                        <div className="p-3.5 rounded-xl bg-tatami/70 border border-white/[0.07] space-y-3">
                          {breakdownSteps.map((step) => {
                            const total = Math.max(selectedTraceDetail.duration_ms, 0.1);
                            const pct =
                              step.ms > 0 ? Math.max(2, Math.min(100, (step.ms / total) * 100)) : 0;
                            return (
                              <div key={step.key} className="space-y-1">
                                <div className="flex items-center justify-between gap-2 text-xs">
                                  <div className="min-w-0 truncate">
                                    <span className="font-medium text-slate-200">{step.label}</span>
                                    <span className="text-[11px] font-mono text-slate-400 ml-2">
                                      {step.detail}
                                    </span>
                                  </div>
                                  <span className="font-mono text-[11px] text-slate-300 shrink-0">
                                    {formatDuration(step.ms)}
                                  </span>
                                </div>
                                <div className="w-full h-1.5 rounded-full bg-obsidian overflow-hidden">
                                  <div
                                    className={`h-full rounded-full ${step.accentClass}`}
                                    style={{ width: `${pct}%` }}
                                  />
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      ) : (
                        <div className="p-3.5 rounded-xl bg-tatami/70 border border-white/[0.07] space-y-3">
                          {selectedTraceDetail.spans.map((span, idx) => {
                            const total = Math.max(selectedTraceDetail.duration_ms, 0.1);
                            const pct = Math.max(
                              2,
                              Math.min(100, (span.duration_ms / total) * 100)
                            );
                            const label =
                              SPAN_LABELS[span.name] ??
                              (span.name.endsWith(".render")
                                ? `${selectedAgent.shortName} Render`
                                : span.name.endsWith(".process")
                                  ? `${selectedAgent.shortName} Post-Processing`
                                  : span.name);
                            return (
                              <div
                                  key={span.span_id || idx}
                                  className={`space-y-1 ${
                                    span.parent_span_id
                                      ? "ml-4 border-l border-white/[0.08] pl-3"
                                      : ""
                                  }`}
                                >
                                <div className="flex items-center justify-between text-xs font-mono">
                                  <span className="text-slate-200">{label}</span>
                                  <span className="text-slate-400">
                                    {formatDuration(span.duration_ms)}
                                  </span>
                                </div>
                                <div className="w-full h-1.5 rounded-full bg-obsidian overflow-hidden">
                                  <div
                                    className="h-full rounded-full bg-katana/80"
                                    style={{ width: `${pct}%` }}
                                  />
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>

                    {/* Clean Key Signals (replaces verbose raw JSON attribute cards) */}
                    <div className="p-3.5 rounded-xl bg-obsidian/70 border border-white/[0.07] space-y-2.5 text-xs">
                      <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 block">
                        Routing &amp; Signals
                      </span>

                      <div className="flex flex-wrap gap-1.5 font-mono text-[11px]">
                        {turnIntent && (
                          <span className="px-2 py-1 rounded-lg bg-tatami border border-white/[0.08] text-slate-300">
                            intent: <span className="text-white">{turnIntent}</span>
                          </span>
                        )}

                        <span
                          className={`px-2 py-1 rounded-lg border ${
                            jevInvoked
                              ? "bg-bamboo/10 border-bamboo/30 text-bamboo"
                              : "bg-tatami border-white/[0.08] text-slate-400"
                          }`}
                        >
                          OpenJev: {jevMode}
                          {jevInvoked ? ` (${formatDuration(jevLatencyMs)})` : ""}
                          {jevApplied.length > 0 ? ` · ${jevApplied.join(", ")}` : ""}
                        </span>

                        {skillSelected && (
                          <span className="px-2 py-1 rounded-lg bg-katana/10 border border-katana/25 text-katana">
                            skill: {skillSelected}
                          </span>
                        )}

                        {activeFlags.map((flag) => (
                          <span
                            key={flag}
                            className="px-2 py-1 rounded-lg bg-amber-500/10 border border-amber-500/25 text-amber-200"
                          >
                            {flag}
                          </span>
                        ))}
                      </div>

                      {skillTriggered.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono">
                          <span className="text-slate-500">Detected skills:</span>
                          {skillTriggered.map((sk) => (
                            <span
                              key={sk}
                              className={`px-2 py-0.5 rounded border ${
                                sk === skillSelected
                                  ? "bg-katana/15 border-katana/35 text-katana"
                                  : "bg-tatami border-white/[0.07] text-slate-400"
                              }`}
                            >
                              {sk}
                            </span>
                          ))}
                        </div>
                      )}

                      {toolsUsed.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono">
                          <span className="text-slate-500">Tools run:</span>
                          {toolsUsed.map((tool) => (
                            <span
                              key={tool}
                              className="px-2 py-0.5 rounded bg-tatami border border-white/[0.07] text-slate-300"
                            >
                              {tool}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    {selectedTraceDetail.error_message && (
                      <div className="p-3 rounded-xl bg-kumite/10 border border-kumite/30 text-xs font-mono text-rose-200">
                        {selectedTraceDetail.error_message}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
