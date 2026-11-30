"use client";

import React, { useEffect, useState } from "react";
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
  const [showJson, setShowJson] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const filtered = traces.filter((t) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      t.active_speaker.toLowerCase().includes(q) ||
      t.stage.toLowerCase().includes(q) ||
      t.user_message.toLowerCase().includes(q) ||
      t.model.toLowerCase().includes(q)
    );
  });

  const handleCopy = () => {
    if (!selectedTraceDetail) return;
    navigator.clipboard.writeText(JSON.stringify(selectedTraceDetail, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex justify-end animate-dojo-fade-in"
      onClick={onClose}
    >
      <div
        className="w-full max-w-4xl h-full bg-[#0b0f18] border-l border-white/[0.08] shadow-2xl flex flex-col animate-dojo-slide-right"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="h-14 px-5 border-b border-white/[0.07] flex items-center justify-between gap-4 shrink-0">
          <div className="flex items-center gap-2.5">
            <Activity className="w-4 h-4 text-katana" />
            <h3 className="text-sm font-semibold text-slate-100">Execution Traces</h3>
            {traceStats && (
              <div className="hidden sm:flex items-center gap-3 ml-3 text-[11px] font-mono text-slate-500">
                <span>avg {traceStats.avg_duration_ms}ms</span>
                <span>·</span>
                <span>{traceStats.total_tokens.toLocaleString()} tok</span>
                {(traceStats.guard_turns ?? 0) > 0 && (
                  <>
                    <span>·</span>
                    <span
                      className={`px-1.5 py-0.5 rounded border text-[10px] ${
                        (traceStats.guard_rescue_rate ?? 0) > 0
                          ? "bg-torii/15 text-torii border-torii/30"
                          : "bg-bamboo/10 text-bamboo border-bamboo/25"
                      }`}
                      title={`${traceStats.guard_rescued_turns}/${traceStats.guard_turns} guarded turns rescued`}
                    >
                      Guard Rescue {(traceStats.guard_rescue_rate ?? 0).toFixed(1)}%
                    </span>
                  </>
                )}
              </div>
            )}
          </div>

          <div className="flex items-center gap-1.5">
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
            <div className="p-3 border-b border-white/[0.06]">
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
            </div>

            <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
              {filtered.length === 0 ? (
                <p className="text-xs text-slate-500 text-center py-10 px-4">
                  No traces recorded yet.
                </p>
              ) : (
                filtered.map((t) => {
                  const selected = t.trace_id === selectedTraceId;
                  const agent =
                    AGENTS[t.active_speaker as MessageSender] || AGENTS.analyst;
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
                        <span className="font-mono text-[11px] text-slate-400">
                          {t.duration_ms}ms
                        </span>
                      </div>
                      <div className="flex items-center justify-between mt-1 text-[11px] text-slate-500">
                        <span>{agent.shortName}</span>
                        <span className="font-mono text-[10px]">{t.stage}</span>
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
                Select a trace to inspect execution spans.
              </div>
            ) : (
              <div className="space-y-5 animate-dojo-fade-in">
                <div className="flex items-center justify-between gap-3 pb-4 border-b border-white/[0.07]">
                  <div>
                    <div className="flex items-center gap-2 text-xs text-slate-300">
                      <span className="font-semibold text-white">
                        {selectedTraceDetail.problem_id}
                      </span>
                      <span className="text-slate-600">·</span>
                      <span className="font-mono text-slate-400">
                        {selectedTraceDetail.stage}
                      </span>
                      <span className="text-slate-600">·</span>
                      <span className="font-mono text-amber-400">
                        {selectedTraceDetail.duration_ms}ms
                      </span>
                    </div>
                    <p className="text-[11px] font-mono text-slate-500 mt-1">
                      {selectedTraceDetail.provider}/{selectedTraceDetail.model}
                    </p>
                  </div>

                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => setShowJson((prev) => !prev)}
                      className="h-8 px-2.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-[11px] font-mono text-slate-300 flex items-center gap-1.5 transition-colors"
                    >
                      <FileJson className="w-3.5 h-3.5 text-katana" />
                      <span>{showJson ? "Waterfall" : "JSON"}</span>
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
                  <div className="space-y-2.5">
                    {traceStats &&
                      traceStats.guard_violations &&
                      Object.keys(traceStats.guard_violations).length > 0 && (
                        <div className="p-3 rounded-xl bg-torii/[0.06] border border-torii/25 space-y-1.5">
                          <span className="text-[10px] font-mono uppercase tracking-wider text-torii block">
                            Session OutputGuard Violations Caught
                          </span>
                          <div className="flex flex-wrap gap-1.5 font-mono text-[10px]">
                            {Object.entries(traceStats.guard_violations).map(([name, count]) => (
                              <span
                                key={name}
                                className="px-2 py-0.5 rounded bg-obsidian/80 border border-white/[0.08] text-slate-200"
                              >
                                {name} ×{count}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}

                    <div className="flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-wider text-slate-500">
                      <Clock className="w-3.5 h-3.5" />
                      <span>Spans</span>
                    </div>

                    {selectedTraceDetail.spans.map((span, idx) => {
                      const total = selectedTraceDetail.duration_ms || 1;
                      const pct = Math.max(3, Math.min(100, (span.duration_ms / total) * 100));
                      const attrs = Object.entries(span.attributes || {});
                      return (
                        <div
                          key={span.span_id || idx}
                          className="p-3.5 rounded-xl bg-tatami/70 border border-white/[0.07] space-y-2"
                        >
                          <div className="flex items-center justify-between text-xs font-mono">
                            <span className="text-slate-200">{span.name}</span>
                            <span className="text-slate-400">{span.duration_ms}ms</span>
                          </div>
                          <div className="w-full h-1.5 rounded-full bg-obsidian overflow-hidden">
                            <div
                              className="h-full rounded-full bg-katana/80"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          {attrs.length > 0 && (
                            <div className="pt-2 border-t border-white/[0.05] grid grid-cols-1 sm:grid-cols-2 gap-1.5 font-mono text-[11px]">
                              {attrs.map(([k, v]) => {
                                const val = typeof v === "object" ? JSON.stringify(v) : String(v);
                                const isJev = k.startsWith("jev.");
                                const isGuard = k.startsWith("output_guard_");
                                return (
                                  <div
                                    key={k}
                                    className={`px-2.5 py-1.5 rounded-lg border ${
                                      isJev
                                        ? "bg-bamboo/[0.06] border-bamboo/25"
                                        : isGuard
                                          ? "bg-torii/[0.06] border-torii/25"
                                          : "bg-obsidian/70 border-white/[0.05]"
                                    }`}
                                  >
                                    <span className="text-[10px] text-slate-500 block">{k}</span>
                                    <span
                                      className={`block truncate ${
                                        isJev
                                          ? "text-bamboo"
                                          : isGuard
                                            ? "text-amber-200"
                                            : "text-slate-300"
                                      }`}
                                      title={val}
                                    >
                                      {val}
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
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
