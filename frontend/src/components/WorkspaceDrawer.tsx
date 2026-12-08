"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  FileCode2,
  ListChecks,
  Network,
  PenTool,
  Target,
  Trash2,
  X,
} from "lucide-react";
import { ArchitectureCanvas } from "@/components/ArchitectureCanvas";
import { DesignDocPanel } from "@/components/DesignDocPanel";
import { RubricProgressPanel } from "@/components/RubricProgressPanel";
import {
  type DiagramState,
  parseWhiteboardToDiagram,
  serializeDiagramToWhiteboard,
} from "@/lib/whiteboard-diagram";
import type {
  CoverageTopic,
  DesignDoc,
  ImageAttachment,
  RequirementsSnapshot,
  StageKey,
  WhiteboardGraph,
} from "@/lib/types";

export type WorkspaceTab = "doc" | "whiteboard" | "notes" | "rubric";

interface WorkspaceDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  tab: WorkspaceTab;
  onTabChange: (tab: WorkspaceTab) => void;
  whiteboard: string;
  onChangeWhiteboard: (val: string) => void;
  /** Sends the rendered diagram to the composer as an image attachment. */
  onAttachDiagram?: (image: ImageAttachment) => void;
  whiteboardGraph: WhiteboardGraph;
  componentsMentioned: string[];
  requirements: RequirementsSnapshot;
  designDoc: DesignDoc;
  coverage: Record<string, CoverageTopic>;
  coverageTopics: string[];
  stage: StageKey;
  activeScenario: string | null;
}

export function WorkspaceDrawer({
  isOpen,
  onClose,
  tab,
  onTabChange,
  whiteboard,
  onChangeWhiteboard,
  onAttachDiagram,
  whiteboardGraph,
  componentsMentioned,
  requirements,
  designDoc,
  coverage,
  coverageTopics,
  stage,
  activeScenario,
}: WorkspaceDrawerProps) {
  const [editorMode, setEditorMode] = useState<"draw" | "text">("draw");
  const [isExpanded, setIsExpanded] = useState<boolean>(false);
  const [drawerWidth, setDrawerWidth] = useState<number>(480);
  const resizeRef = useRef<{ startX: number; startWidth: number } | null>(null);
  const touchStartRef = useRef<number | null>(null);
  const TABS: WorkspaceTab[] = ["doc", "whiteboard", "notes", "rubric"];

  const [diagram, setDiagram] = useState<DiagramState>(() =>
    parseWhiteboardToDiagram(whiteboard)
  );
  const lastSerializedRef = useRef<string>(whiteboard);
  const pendingSerializedRef = useRef<string | null>(null);
  const flushTimerRef = useRef<number | null>(null);

  /** Pushes the latest diagram text to the session, coalescing drag frames. */
  const flushWhiteboard = useCallback(() => {
    if (flushTimerRef.current !== null) {
      window.clearTimeout(flushTimerRef.current);
      flushTimerRef.current = null;
    }
    const pending = pendingSerializedRef.current;
    pendingSerializedRef.current = null;
    if (pending !== null) onChangeWhiteboard(pending);
  }, [onChangeWhiteboard]);

  // Sync external whiteboard changes (Text tab edits, session reset) into canvas without losing node positions
  useEffect(() => {
    if (whiteboard === lastSerializedRef.current) return;
    lastSerializedRef.current = whiteboard;
    pendingSerializedRef.current = null;
    if (flushTimerRef.current !== null) {
      window.clearTimeout(flushTimerRef.current);
      flushTimerRef.current = null;
    }
    setDiagram((prev) => parseWhiteboardToDiagram(whiteboard, prev.nodes));
  }, [whiteboard]);

  // Close expanded full-canvas modal cleanly on Escape (when not editing an input)
  useEffect(() => {
    if (!isExpanded) return;
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (e.key === "Escape" && tag !== "INPUT" && tag !== "TEXTAREA") {
        setIsExpanded(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isExpanded]);

  const handleDiagramChange = useCallback(
    (next: DiagramState) => {
      setDiagram(next);
      const serialized = serializeDiagramToWhiteboard(next);
      lastSerializedRef.current = serialized;
      pendingSerializedRef.current = serialized;
      // Dragging fires per pointermove; coalesce into ~8 updates/sec so the page
      // transcript does not re-render on every frame. `flushWhiteboard` runs on
      // pointer-up, unmount and external resets so no edit is ever lost.
      if (flushTimerRef.current === null) {
        flushTimerRef.current = window.setTimeout(() => {
          flushTimerRef.current = null;
          const pending = pendingSerializedRef.current;
          pendingSerializedRef.current = null;
          if (pending !== null) onChangeWhiteboard(pending);
        }, 120);
      }
    },
    [onChangeWhiteboard]
  );

  useEffect(() => () => flushWhiteboard(), [flushWhiteboard]);

  const expandCanvas = useCallback(() => setIsExpanded(true), []);
  const collapseCanvas = useCallback(() => setIsExpanded(false), []);
  const handleAttachDiagram = useCallback(
    (image: ImageAttachment) => {
      onAttachDiagram?.(image);
      setIsExpanded(false);
    },
    [onAttachDiagram]
  );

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
    <>
      <aside
        className="fixed inset-0 z-30 lg:static lg:inset-auto lg:w-[var(--drawer-width)] shrink-0 bg-[#0b0f18] border-l border-white/[0.07] flex flex-col animate-dojo-slide-right lg:relative"
        style={{ "--drawer-width": `${drawerWidth}px` } as React.CSSProperties}
      >
        <div
          role="separator"
          aria-label="Resize design doc pane"
          className="hidden lg:block absolute left-0 top-0 z-10 h-full w-1.5 -translate-x-1/2 cursor-col-resize hover:bg-katana/40"
          onPointerDown={(event) => {
            resizeRef.current = { startX: event.clientX, startWidth: drawerWidth };
            event.currentTarget.setPointerCapture(event.pointerId);
          }}
          onPointerMove={(event) => {
            const state = resizeRef.current;
            if (!state) return;
            const next = state.startWidth + (state.startX - event.clientX);
            setDrawerWidth(Math.max(340, Math.min(640, next)));
          }}
          onPointerUp={(event) => {
            resizeRef.current = null;
            event.currentTarget.releasePointerCapture(event.pointerId);
          }}
        />
        {/* Drawer Header */}
        <div className="h-14 px-3 gap-2 border-b border-white/[0.07] flex items-center justify-between shrink-0">
          <div
            className="flex items-center gap-1 p-1 rounded-xl bg-white/[0.03] border border-white/[0.06] overflow-x-auto flex-1 min-w-0"
            onTouchStart={(event) => {
              touchStartRef.current = event.touches[0]?.clientX ?? null;
            }}
            onTouchEnd={(event) => {
              const start = touchStartRef.current;
              touchStartRef.current = null;
              if (start === null) return;
              const delta =
                (event.changedTouches[0]?.clientX ?? start) - start;
              if (Math.abs(delta) < 60) return;
              const current = TABS.indexOf(tab);
              const next =
                delta < 0
                  ? Math.min(TABS.length - 1, current + 1)
                  : Math.max(0, current - 1);
              onTabChange(TABS[next]);
            }}
          >
            <button
              type="button"
              onClick={() => onTabChange("doc")}
              className={`px-2 py-1.5 rounded-lg text-[11px] font-medium flex items-center gap-1 transition-colors shrink-0 ${
                tab === "doc"
                  ? "bg-elevated text-slate-100 shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <BookOpen className="w-3 h-3" />
              <span>Design Doc</span>
            </button>

            <button
              type="button"
              onClick={() => onTabChange("whiteboard")}
              className={`px-2 py-1.5 rounded-lg text-[11px] font-medium flex items-center gap-1 transition-colors shrink-0 ${
                tab === "whiteboard"
                  ? "bg-elevated text-slate-100 shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <PenTool className="w-3 h-3" />
              <span>Architecture</span>
            </button>

            <button
              type="button"
              onClick={() => onTabChange("notes")}
              className={`px-2 py-1.5 rounded-lg text-[11px] font-medium flex items-center gap-1 transition-colors shrink-0 ${
                tab === "notes"
                  ? "bg-elevated text-slate-100 shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <ListChecks className="w-3 h-3" />
              <span>Discovered</span>
              {discoveredCount > 0 && (
                <span className="px-1 py-0.2 rounded-full text-[10px] font-mono bg-bamboo/15 text-bamboo">
                  {discoveredCount}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => onTabChange("rubric")}
              className={`px-2 py-1.5 rounded-lg text-[11px] font-medium flex items-center gap-1 transition-colors shrink-0 ${
                tab === "rubric"
                  ? "bg-elevated text-slate-100 shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Target className="w-3 h-3" />
              <span>Rubric</span>
            </button>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Collapse workspace"
            className="w-8 h-8 shrink-0 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-200 flex items-center justify-center transition-colors"
            title="Collapse workspace"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Design Doc Tab */}
        {tab === "doc" ? (
          <DesignDocPanel designDoc={designDoc} />
        ) : tab === "whiteboard" ? (
          <div className="flex-1 flex flex-col p-4 gap-3 overflow-hidden">
            {/* Draw <-> Text Mode Switcher */}
            <div className="flex items-center justify-between gap-2 shrink-0">
              <div className="flex items-center gap-1 p-0.5 rounded-lg bg-white/[0.03] border border-white/[0.07]">
                <button
                  type="button"
                  onClick={() => setEditorMode("draw")}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-medium flex items-center gap-1 transition-colors ${
                    editorMode === "draw"
                      ? "bg-white/10 text-white"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <PenTool className="w-3 h-3" />
                  <span>Draw</span>
                </button>
                <button
                  type="button"
                  onClick={() => setEditorMode("text")}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-medium flex items-center gap-1 transition-colors ${
                    editorMode === "text"
                      ? "bg-white/10 text-white"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <FileCode2 className="w-3 h-3" />
                  <span>Text</span>
                </button>
              </div>

              <span className="text-[11px] text-slate-500 font-mono">
                {diagram.nodes.length > 0
                  ? `${diagram.nodes.length} nodes · ${diagram.edges.length} arrows`
                  : "Synced on every turn"}
              </span>
            </div>

            {editorMode === "draw" ? (
              isExpanded ? (
                <div className="flex-1 flex items-center justify-center text-[11px] text-slate-500">
                  Editing in the expanded whiteboard…
                </div>
              ) : (
                <ArchitectureCanvas
                  diagram={diagram}
                  onChangeDiagram={handleDiagramChange}
                  onCommitDiagram={flushWhiteboard}
                  onAttachDiagram={handleAttachDiagram}
                  activeScenario={activeScenario}
                  isExpanded={false}
                  onToggleExpand={expandCanvas}
                />
              )
            ) : (
              <div className="flex-1 flex flex-col min-h-0">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[11px] text-slate-500 font-mono">
                    Two-way synced with Draw canvas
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
                  placeholder={
                    "Client -> Load Balancer -> API Service\nAPI Service -> Redis\nAPI Service -> PostgreSQL\n\nTwo-way synced: switch to Draw anytime to arrange boxes visually."
                  }
                  spellCheck={false}
                  className="flex-1 w-full bg-obsidian/90 border border-white/[0.08] focus:border-katana/50 rounded-xl p-3.5 font-mono text-xs text-slate-200 placeholder-slate-600 leading-relaxed focus:outline-none resize-none transition-colors"
                />
              </div>
            )}

            {/* Panel-Detected Components Summary */}
            {nodeItems.length > 0 && (
              <div
                className={`p-3 rounded-xl bg-tatami/70 border transition-all animate-dojo-fade-up shrink-0 ${
                  activeScenario
                    ? "border-kumite/50 animate-kumite-pulse"
                    : "border-white/[0.07]"
                }`}
              >
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-1.5 text-[11px] text-slate-400 font-medium">
                    <Network className="w-3.5 h-3.5 text-katana" />
                    <span>Panel-Tracked Components</span>
                  </div>
                  <span className="text-[10px] font-mono text-slate-500">{nodeItems.length}</span>
                </div>
                <div className="flex flex-wrap gap-1.5 max-h-20 overflow-y-auto">
                  {nodeItems.map((node) => (
                    <span
                      key={node.id}
                      className="px-2 py-0.5 rounded-md bg-obsidian border border-white/[0.08] text-[10px] font-mono text-slate-300"
                    >
                      {node.label}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : tab === "rubric" ? (
          <RubricProgressPanel stage={stage} coverage={coverage} topics={coverageTopics} />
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

      {/* Expanded Full-Canvas Overlay Modal */}
      {isExpanded && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Expanded Architecture Whiteboard"
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4 sm:p-6 animate-dojo-fade-in"
          onClick={() => setIsExpanded(false)}
        >
          <div
            className="w-full max-w-5xl h-[84vh] bg-[#0b0f18] border border-white/[0.12] rounded-2xl p-4 sm:p-5 shadow-2xl flex flex-col gap-3 animate-dojo-scale-in"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between shrink-0">
              <div className="flex items-center gap-2">
                <PenTool className="w-4 h-4 text-katana" />
                <h3 className="text-sm font-semibold text-slate-100">Architecture Whiteboard</h3>
                <span className="text-[11px] font-mono text-slate-500">
                  {diagram.nodes.length} nodes · {diagram.edges.length} arrows · auto-synced to LLM
                </span>
              </div>
              <button
                type="button"
                onClick={() => setIsExpanded(false)}
                className="h-8 px-3 rounded-lg bg-white/[0.06] hover:bg-white/[0.12] text-xs text-slate-200 font-medium transition-colors"
              >
                Done
              </button>
            </div>

            <ArchitectureCanvas
              diagram={diagram}
              onChangeDiagram={handleDiagramChange}
              activeScenario={activeScenario}
              isExpanded={true}
              onToggleExpand={collapseCanvas}
              onCommitDiagram={flushWhiteboard}
              onAttachDiagram={handleAttachDiagram}
            />
          </div>
        </div>
      )}
    </>
  );
}
