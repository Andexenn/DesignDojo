import { describe, expect, it } from "vitest";

import { renderDiagramSvg } from "./diagram-export";
import type { DiagramState } from "./whiteboard-diagram";

const populated: DiagramState = {
  nodes: [
    { id: "client", label: "Client", category: "client", x: 0, y: 0 },
    { id: "api", label: "API & Gateway", category: "compute", x: 220, y: 0, note: "p99 80ms" },
    { id: "redis", label: "Redis Cache", category: "cache", x: 440, y: 0 },
  ],
  edges: [
    { id: "e1", source: "client", target: "api", label: "HTTPS" },
    { id: "e2", source: "api", target: "redis" },
  ],
};

describe("renderDiagramSvg", () => {
  it("produces a standalone SVG with an honest empty state", () => {
    const { svg, width, height } = renderDiagramSvg({ nodes: [], edges: [] });

    expect(svg).toContain("<svg");
    expect(svg).toContain("No components captured yet");
    expect(svg).toContain("0 nodes · 0 arrows");
    expect(width).toBeGreaterThanOrEqual(460);
    expect(height).toBeGreaterThan(0);
  });

  it("embeds populated nodes, escaped labels and edges", () => {
    const { svg } = renderDiagramSvg(populated, { title: "URL Shortener" });

    expect(svg).toContain("Client");
    expect(svg).toContain("API &amp; Gateway");
    expect(svg).toContain("HTTPS");
    expect(svg).toContain("3 nodes · 2 arrows");
    expect(svg).toContain('data-node-id="redis"');
    expect(svg).toContain("p99 80ms");
  });

  it("marks the component targeted by the active chaos drill", () => {
    const { svg } = renderDiagramSvg(populated, {
      activeScenario: "Redis cache stampede during traffic spike",
    });

    expect(svg).toContain('stroke="#fb7185"');
    expect(svg).toContain("under attack");
    expect(svg).toContain("1 under attack");
  });

  it("reflects moved nodes and updated edges", () => {
    const moved: DiagramState = {
      nodes: populated.nodes.map((node) =>
        node.id === "api" ? { ...node, x: 260, y: 140, label: "Core API" } : node
      ),
      edges: populated.edges,
    };
    const before = renderDiagramSvg(populated).svg;
    const after = renderDiagramSvg(moved).svg;

    expect(after).toContain("Core API");
    expect(after).not.toBe(before);
    expect(after).toMatch(/M \d+ \d+ C/);
  });
});
