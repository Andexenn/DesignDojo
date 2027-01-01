"use client";

import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeftRight,
  ArrowRight,
  Boxes,
  Cloud,
  Cpu,
  Database,
  Download,
  FileImage,
  Globe,
  HardDrive,
  Layers,
  LayoutGrid,
  Maximize2,
  MessageSquarePlus,
  Minimize2,
  MousePointer2,
  Plus,
  Server,
  Trash2,
  Undo2,
  Zap,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  autoLayoutDiagram,
  CATEGORY_STYLES,
  computeEdgeCurve,
  type DiagramEdge,
  type DiagramNode,
  type DiagramNodeCategory,
  type DiagramState,
  isNodeHitByScenario,
  NODE_HEIGHT,
  NODE_WIDTH,
  PALETTE_PRESETS,
  type PalettePreset,
  slugifyNodeId,
} from "@/lib/whiteboard-diagram";
import {
  downloadDiagramPng,
  downloadDiagramSvg,
  renderDiagramPngDataUrl,
} from "@/lib/diagram-export";
import type { ImageAttachment } from "@/lib/types";

interface ArchitectureCanvasProps {
  diagram: DiagramState;
  onChangeDiagram: (next: DiagramState) => void;
  /** Called on pointer-up so the parent can flush a coalesced whiteboard sync. */
  onCommitDiagram?: () => void;
  /** Attaches the rendered diagram to the composer as an image message. */
  onAttachDiagram?: (image: ImageAttachment) => void;
  activeScenario?: string | null;
  isExpanded?: boolean;
  onToggleExpand?: () => void;
}

function CategoryIcon({
  category,
  className = "w-3.5 h-3.5",
}: {
  category: DiagramNodeCategory;
  className?: string;
}) {
  switch (category) {
    case "client":
      return <Globe className={className} />;
    case "network":
      return <Layers className={className} />;
    case "compute":
      return <Server className={className} />;
    case "cache":
      return <Zap className={className} />;
    case "queue":
      return <Boxes className={className} />;
    case "database":
      return <Database className={className} />;
    case "storage":
      return <HardDrive className={className} />;
    case "external":
      return <Cloud className={className} />;
    default:
      return <Cpu className={className} />;
  }
}

export function ArchitectureCanvasBase({
  diagram,
  onChangeDiagram,
  onCommitDiagram,
  onAttachDiagram,
  activeScenario,
  isExpanded = false,
  onToggleExpand,
}: ArchitectureCanvasProps) {
  const canvasRef = useRef<HTMLDivElement>(null);

  const [tool, setTool] = useState<"select" | "connect">("select");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [connectSourceId, setConnectSourceId] = useState<string | null>(null);
  const [hoverTargetId, setHoverTargetId] = useState<string | null>(null);
  const [history, setHistory] = useState<DiagramState[]>([]);

  // Pan & zoom viewport state
  const [zoom, setZoom] = useState<number>(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [isPanning, setIsPanning] = useState<boolean>(false);

  // Local high-frequency drag preview so dragging stays on the GPU at 60-120fps
  // without serializing whiteboard text or re-rendering the parent Arena per frame.
  const [dragPos, setDragPos] = useState<{ id: string; x: number; y: number } | null>(null);

  // Export menu state
  const [showExport, setShowExport] = useState(false);
  const [exporting, setExporting] = useState<"svg" | "png" | null>(null);
  const [attaching, setAttaching] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  // Active pointer interactions
  const dragNodeRef = useRef<{
    id: string;
    startX: number;
    startY: number;
    origX: number;
    origY: number;
    currentX: number;
    currentY: number;
    moved: boolean;
  } | null>(null);

  const panDragRef = useRef<{
    startX: number;
    startY: number;
    origPanX: number;
    origPanY: number;
    nextPanX: number;
    nextPanY: number;
  } | null>(null);

  const draftPointerRef = useRef<{
    sourceId: string;
    clientX: number;
    clientY: number;
  } | null>(null);

  const rafIdRef = useRef<number | null>(null);

  const [draftArrow, setDraftArrow] = useState<{
    sourceId: string;
    cursorX: number;
    cursorY: number;
  } | null>(null);

  useEffect(() => {
    return () => {
      if (rafIdRef.current !== null) {
        window.cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
    };
  }, []);

  const nodeById = useMemo(() => {
    const map = new Map<string, DiagramNode>();
    for (const n of diagram.nodes) {
      if (dragPos && n.id === dragPos.id) {
        map.set(n.id, { ...n, x: dragPos.x, y: dragPos.y });
      } else {
        map.set(n.id, n);
      }
    }
    return map;
  }, [diagram.nodes, dragPos]);

  const selectedNode = selectedNodeId ? nodeById.get(selectedNodeId) || null : null;
  const selectedEdge = selectedEdgeId
    ? diagram.edges.find((e) => e.id === selectedEdgeId) || null
    : null;

  const commitChange = useCallback(
    (next: DiagramState, recordUndo: boolean = true) => {
      if (recordUndo) {
        setHistory((prev) => [...prev.slice(-29), diagram]);
      }
      onChangeDiagram(next);
    },
    [diagram, onChangeDiagram]
  );

  const handleUndo = useCallback(() => {
    setHistory((prev) => {
      if (prev.length === 0) return prev;
      const last = prev[prev.length - 1];
      onChangeDiagram(last);
      return prev.slice(0, -1);
    });
  }, [onChangeDiagram]);

  const toWorldCoords = useCallback(
    (clientX: number, clientY: number) => {
      const rect = canvasRef.current?.getBoundingClientRect();
      if (!rect) return { x: 0, y: 0 };
      return {
        x: (clientX - rect.left - pan.x) / zoom,
        y: (clientY - rect.top - pan.y) / zoom,
      };
    },
    [pan.x, pan.y, zoom]
  );

  const addEdgeBetween = useCallback(
    (sourceId: string, targetId: string) => {
      if (!sourceId || !targetId || sourceId === targetId) return;
      const exists = diagram.edges.some(
        (e) => e.source === sourceId && e.target === targetId
      );
      if (exists) return;
      const newEdge: DiagramEdge = {
        id: `e-${sourceId}-${targetId}-${Date.now().toString(36)}`,
        source: sourceId,
        target: targetId,
      };
      commitChange({
        nodes: diagram.nodes,
        edges: [...diagram.edges, newEdge],
      });
      setSelectedNodeId(null);
      setSelectedEdgeId(newEdge.id);
    },
    [commitChange, diagram.edges, diagram.nodes]
  );

  const addNodeFromPreset = useCallback(
    (preset: PalettePreset) => {
      // Ensure unique display label & ID when dropping multiple of the same type
      let label = preset.label;
      let id = slugifyNodeId(label);
      let suffix = 2;
      while (nodeById.has(id)) {
        label = `${preset.label} ${suffix}`;
        id = slugifyNodeId(label);
        suffix += 1;
      }

      // Place cleanly in visible viewport, staggered to avoid exact overlap
      const rect = canvasRef.current?.getBoundingClientRect();
      const baseW = rect ? rect.width : 380;
      const baseH = rect ? rect.height : 320;
      const count = diagram.nodes.length;
      const col = count % 3;
      const row = Math.floor(count / 3);
      const rawX = (baseW * 0.12 - pan.x) / zoom + col * 175;
      const rawY = (baseH * 0.14 - pan.y) / zoom + row * 84;

      const nextNode: DiagramNode = {
        id,
        label,
        category: preset.category,
        x: Math.round(rawX),
        y: Math.round(rawY),
      };

      commitChange({
        nodes: [...diagram.nodes, nextNode],
        edges: diagram.edges,
      });
      setSelectedEdgeId(null);
      setSelectedNodeId(nextNode.id);
    },
    [commitChange, diagram.edges, diagram.nodes, nodeById, pan.x, pan.y, zoom]
  );

  const deleteSelection = useCallback(() => {
    if (selectedNodeId) {
      commitChange({
        nodes: diagram.nodes.filter((n) => n.id !== selectedNodeId),
        edges: diagram.edges.filter(
          (e) => e.source !== selectedNodeId && e.target !== selectedNodeId
        ),
      });
      setSelectedNodeId(null);
      return;
    }
    if (selectedEdgeId) {
      commitChange({
        nodes: diagram.nodes,
        edges: diagram.edges.filter((e) => e.id !== selectedEdgeId),
      });
      setSelectedEdgeId(null);
    }
  }, [commitChange, diagram.edges, diagram.nodes, selectedEdgeId, selectedNodeId]);

  const handleFitView = useCallback(() => {
    const rect = canvasRef.current?.getBoundingClientRect();
    if (!rect || diagram.nodes.length === 0) {
      setZoom(1);
      setPan({ x: 0, y: 0 });
      return;
    }
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    for (const n of diagram.nodes) {
      minX = Math.min(minX, n.x);
      minY = Math.min(minY, n.y);
      maxX = Math.max(maxX, n.x + NODE_WIDTH);
      maxY = Math.max(maxY, n.y + NODE_HEIGHT);
    }
    const contentW = Math.max(120, maxX - minX + 64);
    const contentH = Math.max(100, maxY - minY + 64);
    const nextZoom = Math.max(0.5, Math.min(1.15, Math.min(rect.width / contentW, rect.height / contentH)));
    const nextPanX = Math.round((rect.width - (maxX - minX) * nextZoom) / 2 - minX * nextZoom);
    const nextPanY = Math.round((rect.height - (maxY - minY) * nextZoom) / 2 - minY * nextZoom);
    setZoom(Number(nextZoom.toFixed(2)));
    setPan({ x: nextPanX, y: nextPanY });
  }, [diagram.nodes]);

  const handleTidyLayout = useCallback(() => {
    if (diagram.nodes.length === 0) return;
    const laidOut = autoLayoutDiagram(diagram);
    commitChange(laidOut);
    window.requestAnimationFrame(() => {
      const rect = canvasRef.current?.getBoundingClientRect();
      if (!rect || laidOut.nodes.length === 0) return;
      let minX = Infinity;
      let minY = Infinity;
      let maxX = -Infinity;
      let maxY = -Infinity;
      for (const n of laidOut.nodes) {
        minX = Math.min(minX, n.x);
        minY = Math.min(minY, n.y);
        maxX = Math.max(maxX, n.x + NODE_WIDTH);
        maxY = Math.max(maxY, n.y + NODE_HEIGHT);
      }
      const contentW = Math.max(120, maxX - minX + 56);
      const contentH = Math.max(100, maxY - minY + 56);
      const nextZoom = Math.max(0.5, Math.min(1.05, Math.min(rect.width / contentW, rect.height / contentH)));
      setZoom(Number(nextZoom.toFixed(2)));
      setPan({
        x: Math.round((rect.width - (maxX - minX) * nextZoom) / 2 - minX * nextZoom),
        y: Math.round((rect.height - (maxY - minY) * nextZoom) / 2 - minY * nextZoom),
      });
    });
  }, [commitChange, diagram]);

  const handleExport = useCallback(
    async (format: "svg" | "png") => {
      setExporting(format);
      setExportError(null);
      try {
        if (format === "svg") {
          downloadDiagramSvg(diagram, "architecture-diagram.svg", {
            activeScenario,
          });
        } else {
          await downloadDiagramPng(diagram, "architecture-diagram.png", {
            activeScenario,
          });
        }
        setShowExport(false);
      } catch (err) {
        setExportError(
          err instanceof Error ? err.message : "Could not export the diagram."
        );
      } finally {
        setExporting(null);
      }
    },
    [activeScenario, diagram]
  );

  const handleAttachToChat = useCallback(async () => {
    if (!onAttachDiagram) return;
    setAttaching(true);
    setExportError(null);
    try {
      const rendered = await renderDiagramPngDataUrl(diagram, { activeScenario });
      const base64 = rendered.dataUrl.slice(rendered.dataUrl.indexOf(",") + 1);
      onAttachDiagram({
        name: "architecture-diagram.png",
        media_type: "image/png",
        data_url: rendered.dataUrl,
        size_bytes: Math.round(base64.length * 0.75),
      });
    } catch (err) {
      setExportError(
        err instanceof Error ? err.message : "Could not attach the diagram."
      );
    } finally {
      setAttaching(false);
    }
  }, [activeScenario, diagram, onAttachDiagram]);

  // Keyboard shortcuts: Delete selected node/edge, Ctrl+Z undo, Escape cancel connect
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;

      if (e.key === "Escape") {
        setConnectSourceId(null);
        setDraftArrow(null);
        setTool("select");
      } else if ((e.key === "Delete" || e.key === "Backspace") && (selectedNodeId || selectedEdgeId)) {
        e.preventDefault();
        deleteSelection();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        if (history.length > 0) {
          e.preventDefault();
          handleUndo();
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [deleteSelection, handleUndo, history.length, selectedEdgeId, selectedNodeId]);

  const handleCanvasPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.target !== e.currentTarget && !(e.target as HTMLElement).dataset.canvasBg) return;
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
    setConnectSourceId(null);
    panDragRef.current = {
      startX: e.clientX,
      startY: e.clientY,
      origPanX: pan.x,
      origPanY: pan.y,
      nextPanX: pan.x,
      nextPanY: pan.y,
    };
    setIsPanning(true);
    e.currentTarget.setPointerCapture?.(e.pointerId);
  };

  const flushPointerFrame = useCallback(() => {
    rafIdRef.current = null;

    if (draftPointerRef.current) {
      const { sourceId, clientX, clientY } = draftPointerRef.current;
      const world = toWorldCoords(clientX, clientY);
      setDraftArrow((prev) =>
        prev ? { ...prev, cursorX: world.x, cursorY: world.y } : null
      );
      const hit = diagram.nodes.find(
        (n) =>
          n.id !== sourceId &&
          world.x >= n.x - 10 &&
          world.x <= n.x + NODE_WIDTH + 10 &&
          world.y >= n.y - 10 &&
          world.y <= n.y + NODE_HEIGHT + 10
      );
      setHoverTargetId(hit ? hit.id : null);
      return;
    }

    if (dragNodeRef.current) {
      const drag = dragNodeRef.current;
      setDragPos({ id: drag.id, x: drag.currentX, y: drag.currentY });
      return;
    }

    if (panDragRef.current) {
      const p = panDragRef.current;
      setPan({ x: p.nextPanX, y: p.nextPanY });
    }
  }, [diagram.nodes, toWorldCoords]);

  const schedulePointerFrame = useCallback(() => {
    if (rafIdRef.current !== null) return;
    rafIdRef.current = window.requestAnimationFrame(flushPointerFrame);
  }, [flushPointerFrame]);

  const handleCanvasPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (draftArrow) {
      draftPointerRef.current = {
        sourceId: draftArrow.sourceId,
        clientX: e.clientX,
        clientY: e.clientY,
      };
      schedulePointerFrame();
      return;
    }

    if (dragNodeRef.current) {
      const drag = dragNodeRef.current;
      const dx = (e.clientX - drag.startX) / zoom;
      const dy = (e.clientY - drag.startY) / zoom;
      if (Math.abs(dx) > 2 || Math.abs(dy) > 2) {
        drag.moved = true;
      }
      drag.currentX = Math.round(drag.origX + dx);
      drag.currentY = Math.round(drag.origY + dy);
      schedulePointerFrame();
      return;
    }

    if (panDragRef.current) {
      const p = panDragRef.current;
      p.nextPanX = Math.round(p.origPanX + (e.clientX - p.startX));
      p.nextPanY = Math.round(p.origPanY + (e.clientY - p.startY));
      schedulePointerFrame();
    }
  };

  const handleCanvasPointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (rafIdRef.current !== null) {
      window.cancelAnimationFrame(rafIdRef.current);
      rafIdRef.current = null;
    }
    if (draftArrow) {
      let targetId = hoverTargetId;
      if (!targetId && draftPointerRef.current) {
        const world = toWorldCoords(
          draftPointerRef.current.clientX,
          draftPointerRef.current.clientY
        );
        const hit = diagram.nodes.find(
          (n) =>
            n.id !== draftArrow.sourceId &&
            world.x >= n.x - 10 &&
            world.x <= n.x + NODE_WIDTH + 10 &&
            world.y >= n.y - 10 &&
            world.y <= n.y + NODE_HEIGHT + 10
        );
        targetId = hit ? hit.id : null;
      }
      if (targetId && targetId !== draftArrow.sourceId) {
        addEdgeBetween(draftArrow.sourceId, targetId);
      }
      setDraftArrow(null);
      setHoverTargetId(null);
    }
    draftPointerRef.current = null;

    if (dragNodeRef.current) {
      const drag = dragNodeRef.current;
      dragNodeRef.current = null;
      setDragPos(null);
      if (drag.moved) {
        commitChange({
          nodes: diagram.nodes.map((n) =>
            n.id === drag.id ? { ...n, x: drag.currentX, y: drag.currentY } : n
          ),
          edges: diagram.edges,
        });
      }
    }

    if (panDragRef.current) {
      const p = panDragRef.current;
      panDragRef.current = null;
      setPan({ x: p.nextPanX, y: p.nextPanY });
      setIsPanning(false);
    }

    onCommitDiagram?.();
    if (e.currentTarget.hasPointerCapture?.(e.pointerId)) {
      e.currentTarget.releasePointerCapture?.(e.pointerId);
    }
  };

  const handleNodePointerDown = (e: React.PointerEvent<HTMLDivElement>, node: DiagramNode) => {
    e.stopPropagation();

    if (tool === "connect") {
      if (!connectSourceId) {
        setConnectSourceId(node.id);
        setSelectedNodeId(node.id);
        setSelectedEdgeId(null);
      } else if (connectSourceId === node.id) {
        setConnectSourceId(null);
      } else {
        addEdgeBetween(connectSourceId, node.id);
        setConnectSourceId(null);
      }
      return;
    }

    setSelectedEdgeId(null);
    setSelectedNodeId(node.id);
    dragNodeRef.current = {
      id: node.id,
      startX: e.clientX,
      startY: e.clientY,
      origX: node.x,
      origY: node.y,
      currentX: node.x,
      currentY: node.y,
      moved: false,
    };
    canvasRef.current?.setPointerCapture?.(e.pointerId);
  };

  const handlePortPointerDown = (e: React.PointerEvent<HTMLButtonElement>, node: DiagramNode) => {
    e.stopPropagation();
    const startX = node.x + NODE_WIDTH;
    const startY = node.y + NODE_HEIGHT / 2;
    setDraftArrow({ sourceId: node.id, cursorX: startX, cursorY: startY });
    setSelectedEdgeId(null);
    setSelectedNodeId(node.id);
    canvasRef.current?.setPointerCapture?.(e.pointerId);
  };

  const updateSelectedNode = (patch: Partial<Pick<DiagramNode, "label" | "category" | "note">>) => {
    if (!selectedNode) return;
    onChangeDiagram({
      nodes: diagram.nodes.map((n) => (n.id === selectedNode.id ? { ...n, ...patch } : n)),
      edges: diagram.edges,
    });
  };

  const updateSelectedEdgeLabel = (label: string) => {
    if (!selectedEdge) return;
    onChangeDiagram({
      nodes: diagram.nodes,
      edges: diagram.edges.map((ed) => (ed.id === selectedEdge.id ? { ...ed, label } : ed)),
    });
  };

  const reverseSelectedEdge = () => {
    if (!selectedEdge) return;
    commitChange({
      nodes: diagram.nodes,
      edges: diagram.edges.map((ed) =>
        ed.id === selectedEdge.id ? { ...ed, source: ed.target, target: ed.source } : ed
      ),
    });
  };

  const draftSourceNode = draftArrow ? nodeById.get(draftArrow.sourceId) : null;

  return (
    <div className="flex-1 flex flex-col min-h-0 gap-2.5">
      {/* Compact Top Toolbar */}
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-1 p-0.5 rounded-xl bg-obsidian border border-white/[0.08]">
          <button
            type="button"
            onClick={() => {
              setTool("select");
              setConnectSourceId(null);
            }}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-medium flex items-center gap-1 transition-colors ${
              tool === "select"
                ? "bg-white/10 text-white"
                : "text-slate-400 hover:text-slate-200"
            }`}
            title="Select & drag nodes"
          >
            <MousePointer2 className="w-3 h-3" />
            <span>Move</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setTool(tool === "connect" ? "select" : "connect");
              setConnectSourceId(null);
            }}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-medium flex items-center gap-1 transition-colors ${
              tool === "connect"
                ? "bg-katana/20 text-katana"
                : "text-slate-400 hover:text-slate-200"
            }`}
            title="Click source node then target node to draw arrow"
          >
            <ArrowRight className="w-3 h-3" />
            <span>Arrow</span>
          </button>
        </div>

        <div className="flex items-center gap-1">
          {onAttachDiagram && (
            <button
              type="button"
              onClick={() => void handleAttachToChat()}
              disabled={attaching || diagram.nodes.length === 0}
              className="h-7 px-2 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] disabled:opacity-35 border border-white/[0.07] text-[11px] text-slate-300 flex items-center gap-1 transition-colors"
              title="Attach this diagram to your next message"
            >
              <MessageSquarePlus className="w-3 h-3" />
              <span className="hidden sm:inline">{attaching ? "Attaching…" : "Attach"}</span>
            </button>
          )}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setExportError(null);
                setShowExport((prev) => !prev);
              }}
              disabled={diagram.nodes.length === 0}
              aria-label="Export diagram"
              aria-expanded={showExport}
              className="h-7 px-2 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] disabled:opacity-35 border border-white/[0.07] text-[11px] text-slate-300 flex items-center gap-1 transition-colors"
              title="Export the architecture diagram"
            >
              <Download className="w-3 h-3" />
              <span className="hidden sm:inline">Export</span>
            </button>
            {showExport && (
              <div
                role="menu"
                aria-label="Export diagram format"
                className="absolute right-0 top-full mt-1.5 w-40 rounded-xl bg-elevated border border-white/[0.1] shadow-2xl p-1.5 z-40 animate-dojo-scale-in"
              >
                <button
                  type="button"
                  role="menuitem"
                  disabled={exporting !== null}
                  onClick={() => void handleExport("svg")}
                  className="w-full px-2.5 py-2 rounded-lg hover:bg-white/[0.06] text-xs text-slate-200 flex items-center gap-2 transition-colors disabled:opacity-50"
                >
                  <Download className="w-3.5 h-3.5 text-katana" />
                  <span>SVG (vector)</span>
                  {exporting === "svg" && <span className="ml-auto text-[10px] text-slate-500">...</span>}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  disabled={exporting !== null}
                  onClick={() => void handleExport("png")}
                  className="w-full px-2.5 py-2 rounded-lg hover:bg-white/[0.06] text-xs text-slate-200 flex items-center gap-2 transition-colors disabled:opacity-50"
                >
                  <FileImage className="w-3.5 h-3.5 text-katana" />
                  <span>PNG (2×)</span>
                  {exporting === "png" && <span className="ml-auto text-[10px] text-slate-500">...</span>}
                </button>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={handleTidyLayout}
            disabled={diagram.nodes.length === 0}
            className="h-7 px-2 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] disabled:opacity-35 border border-white/[0.07] text-[11px] text-slate-300 flex items-center gap-1 transition-colors"
            title="Auto-arrange nodes left to right"
          >
            <LayoutGrid className="w-3 h-3" />
            <span className="hidden sm:inline">Tidy</span>
          </button>

          <button
            type="button"
            onClick={handleUndo}
            disabled={history.length === 0}
            aria-label="Undo"
            className="h-7 w-7 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] disabled:opacity-35 border border-white/[0.07] text-slate-300 flex items-center justify-center transition-colors"
            title="Undo (Ctrl+Z)"
          >
            <Undo2 className="w-3 h-3" />
          </button>

          <button
            type="button"
            onClick={() => setZoom((z) => Number(Math.max(0.5, z - 0.15).toFixed(2)))}
            aria-label="Zoom out"
            className="h-7 w-7 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] border border-white/[0.07] text-slate-300 flex items-center justify-center transition-colors"
            title="Zoom out"
          >
            <ZoomOut className="w-3 h-3" />
          </button>

          <button
            type="button"
            onClick={handleFitView}
            className="h-7 px-1.5 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] border border-white/[0.07] text-[10px] font-mono text-slate-400 hover:text-slate-200 transition-colors"
            title="Fit diagram to view"
          >
            {Math.round(zoom * 100)}%
          </button>

          <button
            type="button"
            onClick={() => setZoom((z) => Number(Math.min(1.6, z + 0.15).toFixed(2)))}
            aria-label="Zoom in"
            className="h-7 w-7 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] border border-white/[0.07] text-slate-300 flex items-center justify-center transition-colors"
            title="Zoom in"
          >
            <ZoomIn className="w-3 h-3" />
          </button>

          {diagram.nodes.length > 0 && (
            <button
              type="button"
              onClick={() => {
                commitChange({ nodes: [], edges: [] });
                setSelectedNodeId(null);
                setSelectedEdgeId(null);
              }}
              aria-label="Clear canvas"
              className="h-7 w-7 rounded-lg bg-white/[0.03] hover:bg-kumite/15 border border-white/[0.07] hover:border-kumite/30 text-slate-400 hover:text-rose-300 flex items-center justify-center transition-colors"
              title="Clear whiteboard"
            >
              <Trash2 className="w-3 h-3" />
            </button>
          )}

          {onToggleExpand && (
            <button
              type="button"
              onClick={onToggleExpand}
              aria-label={isExpanded ? "Minimize canvas" : "Expand canvas"}
              className="h-7 w-7 rounded-lg bg-white/[0.03] hover:bg-white/[0.08] border border-white/[0.07] text-slate-300 flex items-center justify-center transition-colors"
              title={isExpanded ? "Return to side drawer" : "Expand full canvas"}
            >
              {isExpanded ? (
                <Minimize2 className="w-3 h-3" />
              ) : (
                <Maximize2 className="w-3 h-3" />
              )}
            </button>
          )}
        </div>
      </div>

      {exportError && (
        <p
          role="alert"
          className="text-[11px] text-rose-300 bg-kumite/10 border border-kumite/35 rounded-lg px-2.5 py-1.5"
        >
          {exportError}
        </p>
      )}

      {/* Component Palette */}
      <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
        {PALETTE_PRESETS.map((preset) => {
          const st = CATEGORY_STYLES[preset.category];
          return (
            <button
              key={preset.label}
              type="button"
              onClick={() => addNodeFromPreset(preset)}
              className="shrink-0 px-2 py-1 rounded-lg bg-obsidian hover:bg-white/[0.07] border border-white/[0.08] hover:border-white/[0.18] text-[11px] text-slate-200 flex items-center gap-1.5 transition-colors"
              title={`Add ${preset.label}`}
            >
              <span className={`w-1.5 h-1.5 rounded-full ${st.dot}`} />
              <span>{preset.shortLabel}</span>
            </button>
          );
        })}
        <button
          type="button"
          onClick={() =>
            addNodeFromPreset({ label: "Component", shortLabel: "Custom", category: "compute" })
          }
          className="shrink-0 px-2 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] border border-dashed border-white/[0.16] text-[11px] text-slate-300 flex items-center gap-1 transition-colors"
          title="Add custom component box"
        >
          <Plus className="w-3 h-3" />
          <span>Custom</span>
        </button>
      </div>

      {/* Interactive Drawing Surface */}
      <div
        ref={canvasRef}
        data-canvas-bg="true"
        onPointerDown={handleCanvasPointerDown}
        onPointerMove={handleCanvasPointerMove}
        onPointerUp={handleCanvasPointerUp}
        onPointerCancel={handleCanvasPointerUp}
        onWheel={(e) => {
          if (!e.ctrlKey && !e.metaKey) return;
          e.preventDefault();
          const delta = e.deltaY > 0 ? -0.1 : 0.1;
          setZoom((z) => Number(Math.max(0.5, Math.min(1.6, z + delta)).toFixed(2)));
        }}
        className={`relative flex-1 min-h-[260px] rounded-xl bg-obsidian border overflow-hidden select-none touch-none ${
          activeScenario ? "border-kumite/50" : "border-white/[0.08]"
        } ${tool === "connect" ? "cursor-crosshair" : "cursor-grab active:cursor-grabbing"}`}
        style={{
          backgroundImage:
            "radial-gradient(circle, rgba(148, 163, 184, 0.16) 1px, transparent 1px)",
          backgroundSize: `${Math.round(20 * zoom)}px ${Math.round(20 * zoom)}px`,
          backgroundPosition: `${pan.x}px ${pan.y}px`,
        }}
      >
        {/* Empty Canvas Hint (Zero Spoilers) */}
        {diagram.nodes.length === 0 && (
          <div
            data-canvas-bg="true"
            className="absolute inset-0 flex flex-col items-center justify-center text-center px-6 pointer-events-none"
          >
            <div className="w-10 h-10 rounded-xl bg-white/[0.03] border border-white/[0.08] flex items-center justify-center text-slate-500 mb-2.5">
              <Layers className="w-4 h-4" />
            </div>
            <p className="text-xs font-medium text-slate-300">Architecture Canvas</p>
            <p className="text-[11px] text-slate-500 mt-1 max-w-[260px] leading-relaxed">
              Click components above to drop boxes. Drag from a box&apos;s right handle (or use{" "}
              <span className="text-slate-300">Arrow</span>) to connect them. Syncs directly to the
              panel.
            </p>
          </div>
        )}

        {/* Connect-Mode Banner */}
        {tool === "connect" && (
          <div className="absolute top-2.5 left-1/2 -translate-x-1/2 z-20 px-3 py-1 rounded-full bg-katana/15 border border-katana/40 text-[11px] text-katana font-medium pointer-events-none">
            {connectSourceId
              ? `Click target box to connect from "${nodeById.get(connectSourceId)?.label || ""}"`
              : "Click a source box to start an arrow"}
          </div>
        )}

        {/* World-Space Transformed Layer */}
        <div
          data-canvas-bg="true"
          className="absolute inset-0 origin-top-left"
          style={{
            transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})`,
            willChange: isPanning ? "transform" : undefined,
          }}
        >
          {/* SVG Edges Layer */}
          <svg
            className="absolute inset-0 overflow-visible pointer-events-none"
            width="1"
            height="1"
          >
            <defs>
              <marker
                id="dojo-arrow"
                viewBox="0 0 10 10"
                refX="8.5"
                refY="5"
                markerWidth="6.5"
                markerHeight="6.5"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
              </marker>
              <marker
                id="dojo-arrow-selected"
                viewBox="0 0 10 10"
                refX="8.5"
                refY="5"
                markerWidth="7"
                markerHeight="7"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#38bdf8" />
              </marker>
            </defs>

            {diagram.edges.map((edge) => {
              const src = nodeById.get(edge.source);
              const dst = nodeById.get(edge.target);
              if (!src || !dst) return null;
              const { path, midX, midY } = computeEdgeCurve(src, dst);
              const isSelected = edge.id === selectedEdgeId;

              return (
                <g key={edge.id} className="pointer-events-auto">
                  {/* Wide transparent hit area for effortless clicking */}
                  <path
                    d={path}
                    fill="none"
                    stroke="transparent"
                    strokeWidth={16}
                    className="cursor-pointer"
                    onPointerDown={(e) => {
                      e.stopPropagation();
                      setSelectedNodeId(null);
                      setSelectedEdgeId(edge.id);
                    }}
                  />
                  <path
                    d={path}
                    fill="none"
                    stroke={isSelected ? "#38bdf8" : "#64748b"}
                    strokeWidth={isSelected ? 2.4 : 1.75}
                    markerEnd={isSelected ? "url(#dojo-arrow-selected)" : "url(#dojo-arrow)"}
                    className="transition-colors pointer-events-none"
                  />
                  {edge.label && (
                    <g
                      transform={`translate(${midX}, ${midY})`}
                      className="cursor-pointer"
                      onPointerDown={(e) => {
                        e.stopPropagation();
                        setSelectedNodeId(null);
                        setSelectedEdgeId(edge.id);
                      }}
                    >
                      <rect
                        x={-Math.max(24, edge.label.length * 3.4 + 10)}
                        y={-10}
                        width={Math.max(48, edge.label.length * 6.8 + 20)}
                        height={20}
                        rx={6}
                        fill="#0e1320"
                        stroke={isSelected ? "#38bdf8" : "rgba(255,255,255,0.14)"}
                        strokeWidth={1}
                      />
                      <text
                        textAnchor="middle"
                        dominantBaseline="central"
                        fill={isSelected ? "#7dd3fc" : "#cbd5e1"}
                        fontSize={10}
                        fontFamily="var(--font-mono), monospace"
                      >
                        {edge.label}
                      </text>
                    </g>
                  )}
                </g>
              );
            })}

            {/* Live Draft Connection Preview */}
            {draftArrow && draftSourceNode && (
              <path
                d={`M ${draftSourceNode.x + NODE_WIDTH} ${draftSourceNode.y + NODE_HEIGHT / 2} C ${
                  draftSourceNode.x + NODE_WIDTH + 50
                } ${draftSourceNode.y + NODE_HEIGHT / 2}, ${draftArrow.cursorX - 50} ${
                  draftArrow.cursorY
                }, ${draftArrow.cursorX} ${draftArrow.cursorY}`}
                fill="none"
                stroke="#38bdf8"
                strokeWidth={2}
                strokeDasharray="5 4"
                markerEnd="url(#dojo-arrow-selected)"
              />
            )}
          </svg>

          {/* Draggable Architecture Nodes */}
          {diagram.nodes.map((rawNode) => {
            const node =
              dragPos && dragPos.id === rawNode.id
                ? { ...rawNode, x: dragPos.x, y: dragPos.y }
                : rawNode;
            const isDraggingThis = dragPos?.id === rawNode.id;
            const st = CATEGORY_STYLES[node.category] || CATEGORY_STYLES.compute;
            const isSelected = node.id === selectedNodeId;
            const isSource = node.id === connectSourceId;
            const isDropTarget = node.id === hoverTargetId;
            const isChaosTarget = isNodeHitByScenario(node, activeScenario);

            return (
              <div
                key={node.id}
                onPointerDown={(e) => handleNodePointerDown(e, node)}
                style={{
                  left: 0,
                  top: 0,
                  transform: `translate3d(${node.x}px, ${node.y}px, 0)`,
                  width: NODE_WIDTH,
                  minHeight: NODE_HEIGHT,
                  willChange: isDraggingThis ? "transform" : undefined,
                }}
                className={`absolute group rounded-xl bg-[#111726]/95 border px-2.5 py-2 shadow-lg ${
                  isDraggingThis ? "" : "transition-shadow"
                } ${
                  isDropTarget
                    ? "border-katana ring-2 ring-katana/40 shadow-katana/20"
                    : isChaosTarget
                      ? "border-kumite ring-2 ring-kumite/30 animate-kumite-pulse"
                      : isSelected || isSource
                        ? "border-katana ring-1 ring-katana/40"
                        : `${st.border} hover:border-white/30`
                }`}
              >
                <div className="flex items-center gap-1.5">
                  <span
                    className={`w-5 h-5 rounded-md border flex items-center justify-center shrink-0 ${st.badge}`}
                  >
                    <CategoryIcon category={node.category} className="w-3 h-3" />
                  </span>
                  <span className="text-[11px] font-semibold text-slate-100 truncate">
                    {node.label}
                  </span>
                </div>

                {node.note ? (
                  <p className="text-[10px] font-mono text-slate-400 truncate mt-1 pl-0.5">
                    {node.note}
                  </p>
                ) : (
                  <p className="text-[9px] font-mono uppercase tracking-wider text-slate-500 mt-1 pl-0.5">
                    {node.category}
                  </p>
                )}

                {/* Right-side Drag-to-Connect Handle */}
                <button
                  type="button"
                  aria-label={`Draw arrow from ${node.label}`}
                  onPointerDown={(e) => handlePortPointerDown(e, node)}
                  title="Drag to another box to connect"
                  className="absolute -right-2 top-1/2 -translate-y-1/2 w-4 h-4 rounded-full bg-[#0e1320] border-2 border-katana/70 hover:border-katana hover:scale-125 flex items-center justify-center transition-transform cursor-crosshair shadow"
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-katana" />
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {/* Contextual Selection Inspector (Node or Edge) */}
      {selectedNode && (
        <div className="p-2.5 rounded-xl bg-tatami/90 border border-white/[0.1] space-y-2 text-xs animate-dojo-fade-up">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
              Selected Node
            </span>
            <button
              type="button"
              onClick={deleteSelection}
              className="text-[11px] text-rose-300 hover:text-rose-200 flex items-center gap-1 transition-colors"
            >
              <Trash2 className="w-3 h-3" />
              <span>Delete</span>
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="text"
              value={selectedNode.label}
              onChange={(e) => updateSelectedNode({ label: e.target.value })}
              placeholder="Component name"
              className="bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-lg px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none"
            />
            <select
              value={selectedNode.category}
              onChange={(e) =>
                updateSelectedNode({ category: e.target.value as DiagramNodeCategory })
              }
              className="bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-lg px-2 py-1.5 text-xs text-slate-200 capitalize focus:outline-none"
            >
              {(Object.keys(CATEGORY_STYLES) as DiagramNodeCategory[]).map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>
          <input
            type="text"
            value={selectedNode.note || ""}
            onChange={(e) => updateSelectedNode({ note: e.target.value })}
            placeholder="Optional note (e.g. TTL 5m, sharded by user_id)"
            className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-lg px-2.5 py-1.5 text-[11px] font-mono text-slate-200 placeholder-slate-500 focus:outline-none"
          />
        </div>
      )}

      {selectedEdge && (
        <div className="p-2.5 rounded-xl bg-tatami/90 border border-katana/30 space-y-2 text-xs animate-dojo-fade-up">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[10px] font-mono text-katana truncate">
              {nodeById.get(selectedEdge.source)?.label || selectedEdge.source} →{" "}
              {nodeById.get(selectedEdge.target)?.label || selectedEdge.target}
            </span>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={reverseSelectedEdge}
                className="text-[11px] text-slate-300 hover:text-white flex items-center gap-1 transition-colors"
                title="Reverse arrow direction"
              >
                <ArrowLeftRight className="w-3 h-3" />
                <span>Flip</span>
              </button>
              <button
                type="button"
                onClick={deleteSelection}
                className="text-[11px] text-rose-300 hover:text-rose-200 flex items-center gap-1 transition-colors"
              >
                <Trash2 className="w-3 h-3" />
                <span>Delete</span>
              </button>
            </div>
          </div>
          <input
            type="text"
            value={selectedEdge.label || ""}
            onChange={(e) => updateSelectedEdgeLabel(e.target.value)}
            placeholder="Edge label (e.g. sync HTTP, async queue, read-through)"
            className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-lg px-2.5 py-1.5 text-[11px] font-mono text-slate-200 placeholder-slate-500 focus:outline-none"
          />
        </div>
      )}
    </div>
  );
}

ArchitectureCanvasBase.displayName = "ArchitectureCanvas";

/**
 * Memoized so chat/turn updates in the arena do not re-render the whole diagram.
 * Props are memoized by the WorkspaceDrawer; internal state keeps pan/zoom local.
 */
export const ArchitectureCanvas = memo(ArchitectureCanvasBase);
