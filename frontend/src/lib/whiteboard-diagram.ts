export type DiagramNodeCategory =
  | "client"
  | "network"
  | "compute"
  | "cache"
  | "queue"
  | "database"
  | "storage"
  | "external";

export interface DiagramNode {
  id: string;
  label: string;
  category: DiagramNodeCategory;
  x: number;
  y: number;
  note?: string;
}

export interface DiagramEdge {
  id: string;
  source: string;
  target: string;
  label?: string;
}

export interface DiagramState {
  nodes: DiagramNode[];
  edges: DiagramEdge[];
}

export interface PalettePreset {
  label: string;
  shortLabel: string;
  category: DiagramNodeCategory;
}

export const NODE_WIDTH = 148;
export const NODE_HEIGHT = 56;

export const PALETTE_PRESETS: PalettePreset[] = [
  { label: "Client", shortLabel: "Client", category: "client" },
  { label: "CDN", shortLabel: "CDN", category: "network" },
  { label: "Load Balancer", shortLabel: "LB", category: "network" },
  { label: "API Gateway", shortLabel: "Gateway", category: "network" },
  { label: "API Service", shortLabel: "Service", category: "compute" },
  { label: "Worker Pool", shortLabel: "Worker", category: "compute" },
  { label: "Redis Cache", shortLabel: "Redis", category: "cache" },
  { label: "Kafka Queue", shortLabel: "Queue", category: "queue" },
  { label: "PostgreSQL", shortLabel: "SQL DB", category: "database" },
  { label: "DynamoDB", shortLabel: "NoSQL", category: "database" },
  { label: "Object Store", shortLabel: "S3 / Blob", category: "storage" },
  { label: "External API", shortLabel: "3rd Party", category: "external" },
];

export const CATEGORY_STYLES: Record<
  DiagramNodeCategory,
  { badge: string; border: string; accent: string; dot: string }
> = {
  client: {
    badge: "text-slate-200 bg-slate-500/15 border-slate-400/30",
    border: "border-slate-400/40",
    accent: "#94a3b8",
    dot: "bg-slate-300",
  },
  network: {
    badge: "text-sky-300 bg-sky-500/15 border-sky-400/30",
    border: "border-sky-400/45",
    accent: "#38bdf8",
    dot: "bg-sky-400",
  },
  compute: {
    badge: "text-orange-300 bg-orange-500/15 border-orange-400/30",
    border: "border-orange-400/45",
    accent: "#ea580c",
    dot: "bg-orange-400",
  },
  cache: {
    badge: "text-amber-300 bg-amber-500/15 border-amber-400/30",
    border: "border-amber-400/45",
    accent: "#f59e0b",
    dot: "bg-amber-400",
  },
  queue: {
    badge: "text-violet-300 bg-violet-500/15 border-violet-400/30",
    border: "border-violet-400/45",
    accent: "#a78bfa",
    dot: "bg-violet-400",
  },
  database: {
    badge: "text-emerald-300 bg-emerald-500/15 border-emerald-400/30",
    border: "border-emerald-400/45",
    accent: "#10b981",
    dot: "bg-emerald-400",
  },
  storage: {
    badge: "text-teal-300 bg-teal-500/15 border-teal-400/30",
    border: "border-teal-400/45",
    accent: "#2dd4bf",
    dot: "bg-teal-400",
  },
  external: {
    badge: "text-rose-300 bg-rose-500/15 border-rose-400/30",
    border: "border-rose-400/45",
    accent: "#fb7185",
    dot: "bg-rose-400",
  },
};

export function slugifyNodeId(label: string): string {
  const slug = label
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return slug || "node";
}

/** Cubic path between two nodes plus its midpoint, shared by canvas and export. */
export function computeEdgeCurve(
  src: DiagramNode,
  dst: DiagramNode
): { path: string; midX: number; midY: number } {
  const srcCx = src.x + NODE_WIDTH / 2;
  const srcCy = src.y + NODE_HEIGHT / 2;
  const dstCx = dst.x + NODE_WIDTH / 2;
  const dstCy = dst.y + NODE_HEIGHT / 2;

  const dx = dstCx - srcCx;
  const dy = dstCy - srcCy;

  let sx: number;
  let sy: number;
  let tx: number;
  let ty: number;
  let c1x: number;
  let c1y: number;
  let c2x: number;
  let c2y: number;

  if (Math.abs(dx) >= Math.abs(dy) * 0.65) {
    const forward = dx >= 0;
    sx = forward ? src.x + NODE_WIDTH : src.x;
    sy = srcCy;
    tx = forward ? dst.x : dst.x + NODE_WIDTH;
    ty = dstCy;
    const bend = Math.max(40, Math.min(130, Math.abs(tx - sx) * 0.45));
    c1x = forward ? sx + bend : sx - bend;
    c1y = sy;
    c2x = forward ? tx - bend : tx + bend;
    c2y = ty;
  } else {
    const downward = dy >= 0;
    sx = srcCx;
    sy = downward ? src.y + NODE_HEIGHT : src.y;
    tx = dstCx;
    ty = downward ? dst.y : dst.y + NODE_HEIGHT;
    const bend = Math.max(36, Math.min(110, Math.abs(ty - sy) * 0.45));
    c1x = sx;
    c1y = downward ? sy + bend : sy - bend;
    c2x = tx;
    c2y = downward ? ty - bend : ty + bend;
  }

  const midX = 0.125 * sx + 0.375 * c1x + 0.375 * c2x + 0.125 * tx;
  const midY = 0.125 * sy + 0.375 * c1y + 0.375 * c2y + 0.125 * ty;

  return {
    path: `M ${sx} ${sy} C ${c1x} ${c1y}, ${c2x} ${c2y}, ${tx} ${ty}`,
    midX,
    midY,
  };
}

/** True when the active chaos drill is targeting this component. */
export function isNodeHitByScenario(
  node: DiagramNode,
  activeScenario: string | null | undefined
): boolean {
  if (!activeScenario) return false;
  const sc = activeScenario.toLowerCase();
  const lbl = node.label.toLowerCase();
  if (sc.includes(lbl) && lbl.length >= 3) return true;
  if (node.category === "cache" && /(cache|redis|stampede|hot.?key|evict)/.test(sc)) return true;
  if (
    node.category === "database" &&
    /(db|database|primary|replica|shard|partition|failover|sql|dynamo|cassandra)/.test(sc)
  )
    return true;
  if (node.category === "queue" && /(queue|kafka|sqs|broker|lag|backlog|dlq|consumer)/.test(sc))
    return true;
  if (node.category === "network" && /(gateway|load.?bal|cdn|ddos|traffic|spike|region)/.test(sc))
    return true;
  if (node.category === "external" && /(third.?party|external|fee.?api|timeout|outage)/.test(sc))
    return true;
  return false;
}

export function inferCategory(label: string): DiagramNodeCategory {
  const lower = label.toLowerCase();
  if (/(client|browser|mobile|user|app|gate|plaza|vehicle)/.test(lower)) return "client";
  if (/(cdn|load.?bal|lb\b|gateway|nginx|proxy|dns|waf|ingress)/.test(lower)) return "network";
  if (/(redis|memcache|cache)/.test(lower)) return "cache";
  if (/(kafka|sqs|rabbitmq|pubsub|queue|broker|stream|event.?bus|topic)/.test(lower)) return "queue";
  if (/(postgres|mysql|dynamo|cassandra|mongo|sql|db\b|database|shard|replica|ledger)/.test(lower))
    return "database";
  if (/(s3|blob|object|storage|bucket|gcs|hdfs)/.test(lower)) return "storage";
  if (/(fcm|apns|twilio|third.?party|external|payment|fee.?api|sms|email|webhook)/.test(lower))
    return "external";
  return "compute";
}

/**
 * Computes a clean left-to-right layered topological layout for nodes and edges.
 */
export function autoLayoutDiagram(state: DiagramState): DiagramState {
  if (state.nodes.length === 0) return state;

  const inDegree = new Map<string, number>();
  const outgoing = new Map<string, string[]>();
  for (const n of state.nodes) {
    inDegree.set(n.id, 0);
    outgoing.set(n.id, []);
  }
  for (const e of state.edges) {
    if (outgoing.has(e.source) && inDegree.has(e.target) && e.source !== e.target) {
      outgoing.get(e.source)!.push(e.target);
      inDegree.set(e.target, (inDegree.get(e.target) || 0) + 1);
    }
  }

  // BFS topological layering (handles cycles gracefully via visited depth cap)
  const layerMap = new Map<string, number>();
  const queue: string[] = [];
  for (const n of state.nodes) {
    if ((inDegree.get(n.id) || 0) === 0) {
      layerMap.set(n.id, 0);
      queue.push(n.id);
    }
  }
  if (queue.length === 0 && state.nodes.length > 0) {
    layerMap.set(state.nodes[0].id, 0);
    queue.push(state.nodes[0].id);
  }

  let safety = 0;
  while (queue.length > 0 && safety < state.nodes.length * 4) {
    safety += 1;
    const cur = queue.shift()!;
    const curLayer = layerMap.get(cur) || 0;
    for (const nxt of outgoing.get(cur) || []) {
      const prev = layerMap.get(nxt);
      if (prev === undefined || (prev < curLayer + 1 && curLayer + 1 < state.nodes.length)) {
        layerMap.set(nxt, curLayer + 1);
        queue.push(nxt);
      }
    }
  }

  // Assign any disconnected or cyclic stragglers
  let maxLayer = 0;
  layerMap.forEach((v) => {
    if (v > maxLayer) maxLayer = v;
  });
  for (const n of state.nodes) {
    if (!layerMap.has(n.id)) {
      layerMap.set(n.id, 0);
    }
  }

  const columns = new Map<number, DiagramNode[]>();
  for (const n of state.nodes) {
    const col = layerMap.get(n.id) || 0;
    if (!columns.has(col)) columns.set(col, []);
    columns.get(col)!.push(n);
  }

  const colSpacing = 210;
  const rowSpacing = 92;
  const padX = 36;
  const padY = 40;

  const positioned = new Map<string, { x: number; y: number }>();
  const sortedCols = Array.from(columns.keys()).sort((a, b) => a - b);
  let maxRows = 1;
  for (const col of sortedCols) {
    maxRows = Math.max(maxRows, columns.get(col)!.length);
  }
  const totalHeight = maxRows * rowSpacing;

  for (const col of sortedCols) {
    const group = columns.get(col)!;
    const groupHeight = group.length * rowSpacing;
    const startY = padY + Math.max(0, Math.round((totalHeight - groupHeight) / 2));
    group.forEach((node, idx) => {
      positioned.set(node.id, {
        x: padX + col * colSpacing,
        y: startY + idx * rowSpacing,
      });
    });
  }

  return {
    nodes: state.nodes.map((n) => {
      const pos = positioned.get(n.id);
      return pos ? { ...n, x: pos.x, y: pos.y } : n;
    }),
    edges: state.edges,
  };
}

/**
 * Deterministically serializes the structured canvas into clean ASCII `A -> B` topology text
 * compatible with `GraphBuilderWorker`, all text-only LLMs (Qwen3.5/Phi-4/LFM2.5), and OpenJev.
 */
export function serializeDiagramToWhiteboard(state: DiagramState): string {
  if (state.nodes.length === 0) return "";

  const nodeById = new Map(state.nodes.map((n) => [n.id, n]));
  const lines: string[] = [];
  const connectedIds = new Set<string>();

  // 1. Pure `Source -> Target` lines first (cleanest input for GraphBuilderWorker._parse_arrow_syntax)
  const seenEdges = new Set<string>();
  for (const edge of state.edges) {
    const src = nodeById.get(edge.source);
    const dst = nodeById.get(edge.target);
    if (!src || !dst) continue;
    const key = `${src.id}->${dst.id}`;
    if (seenEdges.has(key)) continue;
    seenEdges.add(key);
    connectedIds.add(src.id);
    connectedIds.add(dst.id);
    lines.push(`${src.label} -> ${dst.label}`);
  }

  // 2. Standalone components not yet connected by an edge
  const standalone = state.nodes.filter((n) => !connectedIds.has(n.id));
  if (standalone.length > 0) {
    if (lines.length > 0) lines.push("");
    lines.push(`Components: ${standalone.map((n) => n.label).join(", ")}`);
  }

  // 3. Optional edge labels and node notes (no `->` arrows here so GraphBuilderWorker ignores them)
  const noteLines: string[] = [];
  for (const edge of state.edges) {
    const cleanLabel = (edge.label || "").trim();
    if (!cleanLabel) continue;
    const src = nodeById.get(edge.source);
    const dst = nodeById.get(edge.target);
    if (src && dst) {
      noteLines.push(`- Edge (${src.label} to ${dst.label}): ${cleanLabel}`);
    }
  }
  for (const node of state.nodes) {
    const cleanNote = (node.note || "").trim();
    if (cleanNote) {
      noteLines.push(`- ${node.label}: ${cleanNote}`);
    }
  }
  if (noteLines.length > 0) {
    if (lines.length > 0) lines.push("");
    lines.push("Notes:");
    lines.push(...noteLines);
  }

  return lines.join("\n").trim();
}

const ARROW_SPLIT_RE = /\s*(?:-+>|=>|→)\s*/;
const EDGE_NOTE_RE = /^-\s*Edge\s*\((.+?)\s+to\s+(.+?)\)\s*:\s*(.+)$/i;
const NODE_NOTE_RE = /^-\s*([^:]+?)\s*:\s*(.+)$/;

/**
 * Parses `whiteboard` text back into structured `{ nodes, edges }` for 2-way Draw <-> Text sync,
 * preserving existing node `(x, y)` coordinates where possible.
 */
export function parseWhiteboardToDiagram(
  text: string,
  existingNodes: DiagramNode[] = []
): DiagramState {
  const trimmed = (text || "").trim();
  if (!trimmed) {
    return { nodes: [], edges: [] };
  }

  const existingById = new Map(existingNodes.map((n) => [n.id, n]));
  const nodeMap = new Map<string, DiagramNode>();
  const edgeMap = new Map<string, DiagramEdge>();
  let hadNewNode = false;

  const ensureNode = (rawLabel: string): DiagramNode | null => {
    const label = rawLabel.trim().replace(/^[-*•]\s*/, "");
    if (!label || label.length > 64) return null;
    const id = slugifyNodeId(label);
    const existing = nodeMap.get(id);
    if (existing) return existing;

    const prev = existingById.get(id);
    const created: DiagramNode = {
      id,
      label,
      category: prev?.category || inferCategory(label),
      x: prev ? prev.x : 0,
      y: prev ? prev.y : 0,
      note: prev?.note,
    };
    if (!prev) hadNewNode = true;
    nodeMap.set(id, created);
    return created;
  };

  let inNotesSection = false;
  for (const rawLine of trimmed.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line) continue;

    if (/^notes\s*:$/i.test(line)) {
      inNotesSection = true;
      continue;
    }

    if (inNotesSection) {
      const edgeMatch = EDGE_NOTE_RE.exec(line);
      if (edgeMatch) {
        const srcId = slugifyNodeId(edgeMatch[1]);
        const dstId = slugifyNodeId(edgeMatch[2]);
        const edgeKey = `${srcId}->${dstId}`;
        const edge = edgeMap.get(edgeKey);
        if (edge) {
          edge.label = edgeMatch[3].trim();
        }
        continue;
      }
      const nodeMatch = NODE_NOTE_RE.exec(line);
      if (nodeMatch) {
        const nid = slugifyNodeId(nodeMatch[1]);
        const node = nodeMap.get(nid);
        if (node) {
          node.note = nodeMatch[2].trim();
        }
        continue;
      }
    }

    if (/^components\s*:/i.test(line)) {
      const rest = line.replace(/^components\s*:/i, "");
      for (const part of rest.split(",")) {
        ensureNode(part);
      }
      continue;
    }

    if (ARROW_SPLIT_RE.test(line)) {
      // Strip optional leading prefix like "Write path: Client -> API"
      let working = line;
      const parts = working.split(ARROW_SPLIT_RE).map((p) => p.trim()).filter(Boolean);
      if (parts.length >= 2) {
        if (parts[0].includes(":")) {
          const afterColon = parts[0].split(":").slice(-1)[0].trim();
          if (afterColon) parts[0] = afterColon;
        }
        const resolved: DiagramNode[] = [];
        for (const p of parts) {
          const n = ensureNode(p);
          if (n) resolved.push(n);
        }
        for (let i = 0; i < resolved.length - 1; i += 1) {
          const src = resolved[i];
          const dst = resolved[i + 1];
          const edgeKey = `${src.id}->${dst.id}`;
          if (!edgeMap.has(edgeKey)) {
            edgeMap.set(edgeKey, {
              id: `e-${src.id}-${dst.id}`,
              source: src.id,
              target: dst.id,
            });
          }
        }
      }
    }
  }

  const parsedState: DiagramState = {
    nodes: Array.from(nodeMap.values()),
    edges: Array.from(edgeMap.values()),
  };

  if (hadNewNode) {
    return autoLayoutDiagram(parsedState);
  }
  return parsedState;
}
