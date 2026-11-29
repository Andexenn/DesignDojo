"use client";

import React, { useState } from "react";
import {
  CheckCircle2,
  FileCode2,
  ListChecks,
  Network,
  Trash2,
  X,
} from "lucide-react";
import type { CoverageTopic, RequirementsSnapshot, WhiteboardGraph } from "@/lib/types";

interface WorkspaceDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  whiteboard: string;
  onChangeWhiteboard: (val: string) => void;
  whiteboardGraph: WhiteboardGraph;
  componentsMentioned: string[];
  requirements: RequirementsSnapshot;
  coverage: Record<string, CoverageTopic>;
  activeScenario: string | null;
}

export function WorkspaceDrawer({
  isOpen,
  onClose,
  whiteboard,
  onChangeWhiteboard,
  whiteboardGraph,
  componentsMentioned,
  requirements,
  coverage,
  activeScenario,
}: WorkspaceDrawerProps) {
  const [tab, setTab] = useState<"whiteboard" | "notes">("whiteboard");

  if (!isOpen) return null;

  const discoveredCount =
    requirements.scaleEstimates.length +
    requirements.functional.length +
    requirements.nonFunctional.length;

  const coverageEntries = Object.values(coverage || {});
  const nodeItems =
    whiteboardGraph.nodes.length > 0
      ? whiteboardGraph.nodes.map((n) => ({ id: n.id, label: n.label, category: n.category }))
      : componentsMentioned.map((c) => ({ id: c, label: c, category: "component" }));

  return (
    <aside className="fixed inset-0 z-30 lg:static lg:inset-auto lg:w-[420px] xl:w-[460px] shrink-0 bg-[#0b0f18] border-l border-white/[0.07] flex flex-col animate-dojo-slide-right">
      {/* Drawer Header */}
      <div className="h-14 px-4 border-b border-white/[0.07] flex items-center justify-between shrink-0">
        <div className="flex items-center gap-1 p-1 rounded-xl bg-white/[0.03] border border-white/[0.06]">
          <button
            type="button"
            onClick={() => setTab("whiteboard")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors ${
              tab === "whiteboard"
                ? "bg-elevated text-slate-100 shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <FileCode2 className="w-3.5 h-3.5" />
            <span>Whiteboard</span>
          </button>

          <button
            type="button"
            onClick={() => setTab("notes")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors ${
              tab === "notes"
                ? "bg-elevated text-slate-100 shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <ListChecks className="w-3.5 h-3.5" />
            <span>Discovered</span>
            {discoveredCount > 0 && (
              <span className="px-1.5 py-0.2 rounded-full text-[10px] font-mono bg-bamboo/15 text-bamboo">
                {discoveredCount}
              </span>
            )}
          </button>
        </div>

        <button
          type="button"
          onClick={onClose}
          className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-200 flex items-center justify-center transition-colors"
          title="Collapse workspace"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* Whiteboard Tab */}
      {tab === "whiteboard" ? (
        <div className="flex-1 flex flex-col p-4 gap-4 overflow-hidden">
          <div className="flex-1 flex flex-col min-h-0">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] text-slate-500 font-mono">
                Synced on every turn
              </span>
              {whiteboard.trim().length > 0 && (
                <button
                  type="button"
                  onClick={() => onChangeWhiteboard("")}
                  className="text-[11px] text-slate-500 hover:text-slate-300 flex items-center gap-1 transition-colors"
                >
                  <Trash2 className="w-3 h-3" />
                  <span>Clear</span>
                </button>
              )}
            </div>

            <textarea
              value={whiteboard}
              onChange={(e) => onChangeWhiteboard(e.target.value)}
              placeholder={"Client -> API Gateway -> Service -> DB\n\nSketch services, schemas, or partition keys..."}
              spellCheck={false}
              className="flex-1 w-full bg-obsidian/90 border border-white/[0.08] focus:border-katana/50 rounded-xl p-3.5 font-mono text-xs text-slate-200 placeholder-slate-600 leading-relaxed focus:outline-none resize-none transition-colors"
            />
          </div>

          {/* Detected Components / Graph Nodes (Only rendered once candidate builds them) */}
          {nodeItems.length > 0 && (
            <div
              className={`p-3.5 rounded-xl bg-tatami/70 border transition-all animate-dojo-fade-up ${
                activeScenario
                  ? "border-kumite/50 animate-kumite-pulse"
                  : "border-white/[0.07]"
              }`}
            >
              <div className="flex items-center justify-between mb-2.5">
                <div className="flex items-center gap-1.5 text-[11px] text-slate-400 font-medium">
                  <Network className="w-3.5 h-3.5 text-katana" />
                  <span>Detected Components</span>
                </div>
                <span className="text-[10px] font-mono text-slate-500">
                  {nodeItems.length}
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {nodeItems.map((node) => (
                  <span
                    key={node.id}
                    className="px-2.5 py-1 rounded-lg bg-obsidian border border-white/[0.08] text-[11px] font-mono text-slate-300"
                  >
                    {node.label}
                  </span>
                ))}
              </div>
              {whiteboardGraph.edges.length > 0 && (
                <div className="mt-2.5 pt-2.5 border-t border-white/[0.06] flex flex-wrap gap-1.5">
                  {whiteboardGraph.edges.map((edge, i) => (
                    <span
                      key={`${edge.source}-${edge.target}-${i}`}
                      className="text-[10px] font-mono text-slate-500"
                    >
                      {edge.source} → {edge.target}
                      {i < whiteboardGraph.edges.length - 1 ? " ·" : ""}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      ) : (
        /* Discovered Notes Tab (Strictly Zero Spoilers — Populated ONLY From Real State) */
        <div className="flex-1 overflow-y-auto p-4 space-y-5">
          {discoveredCount === 0 && coverageEntries.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center px-6 py-12">
              <div className="w-10 h-10 rounded-xl bg-white/[0.03] border border-white/[0.07] flex items-center justify-center text-slate-500 mb-3">
                <ListChecks className="w-4 h-4" />
              </div>
              <p className="text-xs font-medium text-slate-300">Nothing captured yet</p>
              <p className="text-xs text-slate-500 mt-1 leading-relaxed max-w-[240px]">
                Verified scale numbers, constraints, and requirements appear here as you uncover
                them.
              </p>
            </div>
          ) : (
            <>
              {requirements.scaleEstimates.length > 0 && (
                <section className="animate-dojo-fade-up">
                  <h4 className="text-[11px] font-mono uppercase tracking-wider text-slate-500 mb-2">
                    Scale & Traffic
                  </h4>
                  <ul className="space-y-1.5">
                    {requirements.scaleEstimates.map((item, idx) => (
                      <li
                        key={`scale-${idx}`}
                        className="flex items-start gap-2 p-2.5 rounded-xl bg-tatami/70 border border-white/[0.07] text-xs text-slate-200 font-mono"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5 text-bamboo shrink-0 mt-0.5" />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {requirements.functional.length > 0 && (
                <section className="animate-dojo-fade-up">
                  <h4 className="text-[11px] font-mono uppercase tracking-wider text-slate-500 mb-2">
                    Functional Scope
                  </h4>
                  <ul className="space-y-1.5">
                    {requirements.functional.map((item, idx) => (
                      <li
                        key={`fn-${idx}`}
                        className="flex items-start gap-2 p-2.5 rounded-xl bg-tatami/70 border border-white/[0.07] text-xs text-slate-200"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5 text-katana shrink-0 mt-0.5" />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {requirements.nonFunctional.length > 0 && (
                <section className="animate-dojo-fade-up">
                  <h4 className="text-[11px] font-mono uppercase tracking-wider text-slate-500 mb-2">
                    Non-Functional
                  </h4>
                  <ul className="space-y-1.5">
                    {requirements.nonFunctional.map((item, idx) => (
                      <li
                        key={`nfr-${idx}`}
                        className="flex items-start gap-2 p-2.5 rounded-xl bg-tatami/70 border border-white/[0.07] text-xs text-slate-200"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {coverageEntries.length > 0 && (
                <section className="animate-dojo-fade-up pt-2 border-t border-white/[0.06]">
                  <h4 className="text-[11px] font-mono uppercase tracking-wider text-slate-500 mb-2.5">
                    Deep-Dive Coverage
                  </h4>
                  <div className="flex flex-wrap gap-1.5">
                    {coverageEntries.map((c) => (
                      <span
                        key={c.topic}
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-mono border capitalize transition-colors ${
                          c.covered
                            ? "bg-bamboo/10 border-bamboo/30 text-bamboo"
                            : "bg-white/[0.02] border-white/[0.07] text-slate-500"
                        }`}
                      >
                        {c.topic}
                      </span>
                    ))}
                  </div>
                </section>
              )}
            </>
          )}
        </div>
      )}
    </aside>
  );
}
