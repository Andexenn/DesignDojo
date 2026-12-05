"use client";

import React, { useEffect, useState } from "react";
import { Award, ChevronDown, Printer, Quote, RotateCcw, X } from "lucide-react";
import { BELTS } from "@/lib/dojo-constants";
import type { ScorecardResult } from "@/lib/types";
import { MessageText } from "./MessageText";

interface ScorecardModalProps {
  scorecard: ScorecardResult | null;
  problemTitle: string;
  isOpen: boolean;
  onClose: () => void;
  onReturnLobby: () => void;
}

function formatDimensionTitle(key: string): string {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function ScorecardModal({
  scorecard,
  problemTitle,
  isOpen,
  onClose,
  onReturnLobby,
}: ScorecardModalProps) {
  const [expandedDim, setExpandedDim] = useState<string | null>(null);
  const [showReceipts, setShowReceipts] = useState<boolean>(false);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  if (!isOpen || !scorecard) return null;

  const belt = BELTS[scorecard.belt?.toLowerCase()] || BELTS.white;
  const dimEntries = Object.entries(scorecard.dimensions || {});

  return (
    <div
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-md flex items-center justify-center p-4 animate-dojo-fade-in"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-[88vh] bg-[#0d121d] border border-white/[0.1] rounded-2xl shadow-2xl flex flex-col overflow-hidden animate-dojo-scale-in"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Bar */}
        <div className="px-6 py-4 border-b border-white/[0.07] flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2.5">
            <Award className="w-4 h-4 text-bamboo" />
            <span className="text-xs font-medium text-slate-300">{problemTitle}</span>
            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded-full bg-white/[0.05] text-slate-400">
              {scorecard.status === "provisional" ? "Provisional" : "Validated"}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-100 flex items-center justify-center transition-colors"
            title="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto px-6 py-6 space-y-6">
          {/* Belt Hero */}
          <div className="p-5 rounded-2xl bg-tatami/90 border border-white/[0.08] flex items-center justify-between gap-4">
            <div>
              <p className="text-[11px] font-mono uppercase tracking-wider text-slate-500 mb-1">
                Final Evaluation
              </p>
              <div className="flex items-baseline gap-2.5">
                <h2 className="text-2xl font-extrabold tracking-tight text-white">
                  {belt.label} Belt
                </h2>
                <span className="font-kanji text-xs text-slate-500">{belt.kanji}</span>
              </div>
            </div>

            <div className="text-right">
              <div className="font-mono text-3xl font-bold text-white leading-none">
                {scorecard.total_score}
                <span className="text-sm font-normal text-slate-500">/100</span>
              </div>
              <div className="w-24 h-1.5 rounded-full bg-white/[0.07] overflow-hidden mt-2 ml-auto">
                <div
                  className={`h-full rounded-full bg-gradient-to-r ${belt.bar} transition-all duration-700`}
                  style={{ width: `${Math.max(4, Math.min(100, scorecard.total_score))}%` }}
                />
              </div>
            </div>
          </div>

          {/* 4 Rubric Dimensions (Click to expand feedback) */}
          {dimEntries.length > 0 && (
            <div className="space-y-2">
              {dimEntries.map(([key, dim], idx) => {
                const isOpenDim = expandedDim === key;
                const pct = Math.max(10, Math.min(100, (dim.score / 5) * 100));
                return (
                  <div
                    key={key}
                    style={{ animationDelay: `${idx * 45}ms` }}
                    className="w-full rounded-xl bg-tatami/60 hover:bg-tatami border border-white/[0.07] transition-colors animate-dojo-fade-up"
                  >
                    <button
                      type="button"
                      onClick={() => setExpandedDim(isOpenDim ? null : key)}
                      className="w-full text-left p-3.5"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <span className="text-xs font-medium text-slate-200">
                          {formatDimensionTitle(key)}
                        </span>
                        <div className="flex items-center gap-2.5">
                          <span className="font-mono text-xs text-slate-300">
                            {dim.score}
                            <span className="text-slate-500">/5</span>
                          </span>
                          <ChevronDown
                            className={`w-3.5 h-3.5 text-slate-500 transition-transform duration-150 ${
                              isOpenDim ? "rotate-180" : ""
                            }`}
                          />
                        </div>
                      </div>

                      <div className="w-full h-1.5 rounded-full bg-white/[0.06] overflow-hidden mt-2.5">
                        <div
                          className="h-full rounded-full bg-katana transition-all duration-500"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </button>

                    {isOpenDim && dim.feedback && (
                      <div className="px-3.5 pb-3.5 text-xs text-slate-400 leading-relaxed animate-dojo-fade-in">
                        <MessageText text={dim.feedback} />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* Strengths & Kaizen */}
          {(scorecard.strengths.length > 0 || scorecard.weaknesses.length > 0) && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {scorecard.strengths.length > 0 && (
                <div className="p-4 rounded-xl bg-bamboo/[0.05] border border-bamboo/20">
                  <h4 className="text-[11px] font-mono uppercase tracking-wider text-bamboo mb-2">
                    Strengths
                  </h4>
                  <ul className="space-y-1.5 text-xs text-slate-300 leading-relaxed">
                    {scorecard.strengths.map((s, i) => (
                      <li key={i} className="flex gap-1.5">
                        <span aria-hidden="true">•</span>
                        <MessageText text={s} className="min-w-0" />
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {scorecard.weaknesses.length > 0 && (
                <div className="p-4 rounded-xl bg-amber-500/[0.05] border border-amber-500/20">
                  <h4 className="text-[11px] font-mono uppercase tracking-wider text-amber-400 mb-2">
                    Next Steps
                  </h4>
                  <ul className="space-y-1.5 text-xs text-slate-300 leading-relaxed">
                    {scorecard.weaknesses.map((w, i) => (
                      <li key={i} className="flex gap-1.5">
                        <span aria-hidden="true">•</span>
                        <MessageText text={w} className="min-w-0" />
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* Collapsible Verbatim Transcript Receipts */}
          {scorecard.evidence && scorecard.evidence.length > 0 && (
            <div className="border-t border-white/[0.07] pt-4">
              <button
                type="button"
                onClick={() => setShowReceipts((prev) => !prev)}
                className="w-full flex items-center justify-between text-xs text-slate-400 hover:text-slate-200 transition-colors"
              >
                <span className="flex items-center gap-2">
                  <Quote className="w-3.5 h-3.5 text-katana" />
                  <span>Verbatim Transcript Receipts ({scorecard.evidence.length})</span>
                </span>
                <ChevronDown
                  className={`w-3.5 h-3.5 transition-transform duration-150 ${
                    showReceipts ? "rotate-180" : ""
                  }`}
                />
              </button>

              {showReceipts && (
                <div className="mt-3 space-y-2 animate-dojo-fade-in">
                  {scorecard.evidence.map((ev, i) => (
                    <div
                      key={i}
                      className="p-3 rounded-xl bg-obsidian border-l-2 border-katana/60 text-xs"
                    >
                      <div className="flex items-center justify-between text-[10px] font-mono text-slate-500 mb-1">
                        <span>{formatDimensionTitle(ev.rubric)}</span>
                        <span>Turn {ev.turn}</span>
                      </div>
                      <div className="font-mono text-slate-300 leading-relaxed">
                        <MessageText text={ev.quote} className="font-mono" />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-white/[0.07] flex items-center justify-between gap-3 shrink-0">
          <button
            type="button"
            onClick={() => window.print()}
            className="h-9 px-3.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-xs text-slate-300 flex items-center gap-1.5 transition-colors"
          >
            <Printer className="w-3.5 h-3.5" />
            <span>Print</span>
          </button>

          <button
            type="button"
            onClick={onReturnLobby}
            className="h-9 px-4 rounded-lg bg-torii hover:bg-orange-500 text-xs font-semibold text-white flex items-center gap-1.5 transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Choose Another Challenge</span>
          </button>
        </div>
      </div>
    </div>
  );
}
