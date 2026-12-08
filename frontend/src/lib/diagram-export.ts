import {
  CATEGORY_STYLES,
  computeEdgeCurve,
  type DiagramState,
  isNodeHitByScenario,
  NODE_HEIGHT,
  NODE_WIDTH,
} from "@/lib/whiteboard-diagram";

export interface DiagramSvgOptions {
  activeScenario?: string | null;
  title?: string;
}

export interface DiagramSvgResult {
  svg: string;
  width: number;
  height: number;
}

const PADDING = 36;
const HEADER_HEIGHT = 54;
const MIN_WIDTH = 460;

function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function truncate(value: string, max: number): string {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

/**
 * Renders the live diagram to a standalone SVG from structured node/edge state.
 * The same function backs the SVG download and the raster PNG export.
 */
export function renderDiagramSvg(
  diagram: DiagramState,
  options: DiagramSvgOptions = {}
): DiagramSvgResult {
  const nodes = diagram.nodes;
  const minX = nodes.length ? Math.min(...nodes.map((n) => n.x)) : 0;
  const minY = nodes.length ? Math.min(...nodes.map((n) => n.y)) : 0;
  const maxX = nodes.length
    ? Math.max(...nodes.map((n) => n.x + NODE_WIDTH))
    : 320;
  const maxY = nodes.length
    ? Math.max(...nodes.map((n) => n.y + NODE_HEIGHT))
    : 120;

  const contentWidth = maxX - minX;
  const contentHeight = maxY - minY;
  const width = Math.max(MIN_WIDTH, Math.round(contentWidth + PADDING * 2));
  const height = Math.round(HEADER_HEIGHT + contentHeight + PADDING * 2);
  const offsetX = PADDING - minX;
  const offsetY = HEADER_HEIGHT + PADDING - minY;
  const title = options.title || "DesignDojo · Architecture";
  const attackedCount = nodes.filter((node) =>
    isNodeHitByScenario(node, options.activeScenario)
  ).length;

  const nodeMarkup = nodes
    .map((node) => {
      const accent = CATEGORY_STYLES[node.category]?.accent || "#94a3b8";
      const underAttack = isNodeHitByScenario(node, options.activeScenario);
      const border = underAttack ? "#fb7185" : accent;
      const label = escapeXml(truncate(node.label, 22));
      const note = node.note
        ? escapeXml(truncate(node.note, 24))
        : node.category;
      return `
  <g data-node-id="${escapeXml(node.id)}">
    <rect x="${node.x}" y="${node.y}" width="${NODE_WIDTH}" height="${NODE_HEIGHT}" rx="11"
      fill="#111726" stroke="${border}" stroke-width="${underAttack ? 2.4 : 1.2}"${
        underAttack ? ' stroke-dasharray="6 3"' : ""
      } />
    <rect x="${node.x + 10}" y="${node.y + 10}" width="4" height="${NODE_HEIGHT - 20}" rx="2" fill="${accent}" />
    <text x="${node.x + 22}" y="${node.y + 23}" fill="#e2e8f0" font-size="11.5"
      font-weight="600" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${label}</text>
    <text x="${node.x + 22}" y="${node.y + 40}" fill="${
      underAttack ? "#fda4af" : "#94a3b8"
    }" font-size="9.5" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${escapeXml(
        underAttack ? "under attack" : note
      )}</text>
  </g>`;
    })
    .join("");

  const edgeMarkup = diagram.edges
    .map((edge) => {
      const src = nodes.find((n) => n.id === edge.source);
      const dst = nodes.find((n) => n.id === edge.target);
      if (!src || !dst) return "";
      const { path, midX, midY } = computeEdgeCurve(src, dst);
      const label = edge.label
        ? `
    <g>
      <rect x="${midX - Math.max(26, edge.label.length * 3.4 + 10)}" y="${midY - 10}"
        width="${Math.max(52, edge.label.length * 6.8 + 20)}" height="20" rx="6"
        fill="#0e1320" stroke="rgba(255,255,255,0.16)" />
      <text x="${midX}" y="${midY + 3.5}" text-anchor="middle" fill="#cbd5e1"
        font-size="9.5" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${escapeXml(
          truncate(edge.label, 28)
        )}</text>
    </g>`
        : "";
      return `
  <path d="${path}" fill="none" stroke="#64748b" stroke-width="1.7"
    marker-end="url(#dojo-export-arrow)" />${label}`;
    })
    .join("");

  const emptyMarkup = nodes.length
    ? ""
    : `
  <text x="${width / 2}" y="${height / 2 + 8}" text-anchor="middle" fill="#94a3b8"
    font-size="12" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">No components captured yet</text>`;

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"
  viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeXml(title)}">
  <defs>
    <marker id="dojo-export-arrow" viewBox="0 0 10 10" refX="8.5" refY="5"
      markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
    </marker>
  </defs>
  <rect width="${width}" height="${height}" fill="#0b0f18" />
  <text x="${PADDING}" y="30" fill="#e2e8f0" font-size="14" font-weight="700"
    font-family="ui-sans-serif, system-ui, sans-serif">${escapeXml(title)}</text>
  <text x="${PADDING}" y="45" fill="#64748b" font-size="10"
    font-family="ui-monospace, SFMono-Regular, Menlo, monospace">${nodes.length} nodes · ${
      diagram.edges.length
    } arrows${attackedCount ? ` · ${attackedCount} under attack` : ""}</text>
  <line x1="${PADDING}" y1="${HEADER_HEIGHT - 8}" x2="${width - PADDING}" y2="${
    HEADER_HEIGHT - 8
  }" stroke="rgba(255,255,255,0.08)" />
  <g transform="translate(${offsetX} ${offsetY})">${edgeMarkup}${nodeMarkup}</g>${emptyMarkup}
</svg>`;

  return { svg, width, height };
}

function triggerDownload(href: string, filename: string): void {
  const anchor = document.createElement("a");
  anchor.href = href;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
}

export function downloadDiagramSvg(
  diagram: DiagramState,
  filename = "architecture-diagram.svg",
  options: DiagramSvgOptions = {}
): DiagramSvgResult {
  const rendered = renderDiagramSvg(diagram, options);
  const blob = new Blob([rendered.svg], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  triggerDownload(url, filename);
  // Give the browser a frame to start the download before revoking.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  return rendered;
}

export async function downloadDiagramPng(
  diagram: DiagramState,
  filename = "architecture-diagram.png",
  options: DiagramSvgOptions & { scale?: number } = {}
): Promise<DiagramSvgResult> {
  const { scale = 2, ...svgOptions } = options;
  const rendered = renderDiagramSvg(diagram, svgOptions);
  const svgBlob = new Blob([rendered.svg], {
    type: "image/svg+xml;charset=utf-8",
  });
  const svgUrl = URL.createObjectURL(svgBlob);

  try {
    const image = new Image();
    image.decoding = "sync";
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve();
      image.onerror = () => reject(new Error("Could not rasterize the diagram."));
      image.src = svgUrl;
    });

    const canvas = document.createElement("canvas");
    canvas.width = Math.round(rendered.width * scale);
    canvas.height = Math.round(rendered.height * scale);
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Canvas rendering is not supported.");
    context.scale(scale, scale);
    context.drawImage(image, 0, 0);

    const pngBlob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/png")
    );
    if (!pngBlob) throw new Error("Could not encode the diagram as PNG.");
    const pngUrl = URL.createObjectURL(pngBlob);
    triggerDownload(pngUrl, filename);
    window.setTimeout(() => URL.revokeObjectURL(pngUrl), 1000);
  } finally {
    URL.revokeObjectURL(svgUrl);
  }

  return rendered;
}

/**
 * Rasterizes the diagram to an inline PNG data URL for the composer attachment
 * flow (no download). Mirrors `downloadDiagramPng`'s scale and styling.
 */
export async function renderDiagramPngDataUrl(
  diagram: DiagramState,
  options: DiagramSvgOptions & { scale?: number } = {}
): Promise<{ dataUrl: string; width: number; height: number }> {
  const { scale = 2, ...svgOptions } = options;
  const rendered = renderDiagramSvg(diagram, svgOptions);
  const svgBlob = new Blob([rendered.svg], {
    type: "image/svg+xml;charset=utf-8",
  });
  const svgUrl = URL.createObjectURL(svgBlob);

  try {
    const image = new Image();
    image.decoding = "sync";
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve();
      image.onerror = () => reject(new Error("Could not rasterize the diagram."));
      image.src = svgUrl;
    });

    const canvas = document.createElement("canvas");
    canvas.width = Math.round(rendered.width * scale);
    canvas.height = Math.round(rendered.height * scale);
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Canvas rendering is not supported.");
    context.scale(scale, scale);
    context.drawImage(image, 0, 0);
    return {
      dataUrl: canvas.toDataURL("image/png"),
      width: rendered.width,
      height: rendered.height,
    };
  } finally {
    URL.revokeObjectURL(svgUrl);
  }
}
