import { describe, expect, it } from "vitest";

import {
  parseWhiteboardToDiagram,
  serializeDiagramToWhiteboard,
  type DiagramState,
} from "./whiteboard-diagram";

const diagram: DiagramState = {
  nodes: [
    { id: "client", label: "Client", category: "client", x: 20, y: 30 },
    { id: "api_service", label: "API Service", category: "compute", x: 220, y: 30 },
    { id: "redis_cache", label: "Redis Cache", category: "cache", x: 420, y: 30 },
  ],
  edges: [
    { id: "e1", source: "client", target: "api_service", label: "HTTPS" },
    { id: "e2", source: "api_service", target: "redis_cache" },
  ],
};

describe("whiteboard diagram round-trip", () => {
  it("serializes arrows and labels that parse back into the same graph", () => {
    const text = serializeDiagramToWhiteboard(diagram);
    expect(text).toContain("Client -> API Service");
    expect(text).toContain("API Service -> Redis Cache");

    const parsed = parseWhiteboardToDiagram(text);
    expect(parsed.nodes.map((node) => node.label)).toEqual([
      "Client",
      "API Service",
      "Redis Cache",
    ]);
    expect(parsed.edges).toHaveLength(2);
  });

  it("keeps existing node positions when text is refreshed", () => {
    const text = serializeDiagramToWhiteboard(diagram);
    const parsed = parseWhiteboardToDiagram(text, diagram.nodes);
    const apiNode = parsed.nodes.find((node) => node.label === "API Service");

    expect(apiNode).toMatchObject({ x: 220, y: 30 });
  });

  it("reflects an added edge in the serialized whiteboard", () => {
    const updated: DiagramState = {
      nodes: diagram.nodes,
      edges: [
        ...diagram.edges,
        { id: "e3", source: "client", target: "redis_cache" },
      ],
    };

    const text = serializeDiagramToWhiteboard(updated);
    expect(text).toContain("Client -> Redis Cache");
  });
});
