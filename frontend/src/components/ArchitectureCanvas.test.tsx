import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ArchitectureCanvas } from "./ArchitectureCanvas";
import type { DiagramState } from "@/lib/whiteboard-diagram";

const empty: DiagramState = { nodes: [], edges: [] };

const populated: DiagramState = {
  nodes: [
    { id: "client", label: "Client", category: "client", x: 20, y: 20 },
    { id: "api", label: "API Service", category: "compute", x: 220, y: 20 },
    { id: "redis", label: "Redis Cache", category: "cache", x: 420, y: 20 },
  ],
  edges: [
    { id: "e1", source: "client", target: "api" },
    { id: "e2", source: "api", target: "redis" },
  ],
};

describe("ArchitectureCanvas", () => {
  it("shows a zero-spoiler hint on an empty diagram", () => {
    render(
      <ArchitectureCanvas diagram={empty} onChangeDiagram={vi.fn()} />
    );

    expect(screen.getByText("Architecture Canvas")).toBeInTheDocument();
    expect(screen.getByText(/Click components above/)).toBeInTheDocument();
  });

  it("renders populated components and hides the empty state", () => {
    render(
      <ArchitectureCanvas diagram={populated} onChangeDiagram={vi.fn()} />
    );

    expect(screen.getAllByText("Client").length).toBeGreaterThan(0);
    expect(screen.getByText("API Service")).toBeInTheDocument();
    expect(screen.getByText("Redis Cache")).toBeInTheDocument();
    expect(screen.queryByText("Architecture Canvas")).not.toBeInTheDocument();
  });

  it("adds a palette component and emits the updated graph", () => {
    const onChangeDiagram = vi.fn();
    render(
      <ArchitectureCanvas
        diagram={empty}
        onChangeDiagram={onChangeDiagram}
      />
    );

    fireEvent.click(screen.getByTitle("Add API Service"));

    expect(onChangeDiagram).toHaveBeenCalledTimes(1);
    const next = onChangeDiagram.mock.calls[0][0] as DiagramState;
    expect(next.nodes).toHaveLength(1);
    expect(next.nodes[0].label).toBe("API Service");
  });

  it("edits a selected node in the inspector", () => {
    const onChangeDiagram = vi.fn();
    render(
      <ArchitectureCanvas
        diagram={populated}
        onChangeDiagram={onChangeDiagram}
      />
    );

    fireEvent.pointerDown(screen.getByText("API Service"));
    const input = screen.getByDisplayValue("API Service");
    fireEvent.change(input, { target: { value: "Core API" } });

    const last = onChangeDiagram.mock.calls.at(-1)?.[0] as DiagramState;
    expect(last.nodes.find((node) => node.id === "api")?.label).toBe("Core API");
  });

  it("highlights components under attack and offers export formats", () => {
    render(
      <ArchitectureCanvas
        diagram={populated}
        onChangeDiagram={vi.fn()}
        activeScenario="Redis cache stampede during a traffic spike"
      />
    );

    expect(
      screen.getByText("Redis Cache").closest(".animate-kumite-pulse")
    ).not.toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /export diagram/i }));
    expect(screen.getByRole("menuitem", { name: /svg/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /png/i })).toBeInTheDocument();
  });

  it("zooms the viewport", () => {
    render(
      <ArchitectureCanvas diagram={populated} onChangeDiagram={vi.fn()} />
    );

    expect(screen.getByText("100%")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /zoom out/i }));
    expect(screen.getByText("85%")).toBeInTheDocument();
  });

  it("disables export until there is something to export", () => {
    render(
      <ArchitectureCanvas diagram={empty} onChangeDiagram={vi.fn()} />
    );

    expect(
      screen.getByRole("button", { name: /export diagram/i })
    ).toBeDisabled();
  });

  it("commits dragged node coordinates once on pointerup instead of spamming onChangeDiagram", () => {
    const onChangeDiagram = vi.fn();
    const onCommitDiagram = vi.fn();
    const { container } = render(
      <ArchitectureCanvas
        diagram={populated}
        onChangeDiagram={onChangeDiagram}
        onCommitDiagram={onCommitDiagram}
      />
    );

    const canvas = container.querySelector('[data-canvas-bg="true"]') as HTMLElement;
    fireEvent.pointerDown(screen.getByText("API Service"), {
      clientX: 100,
      clientY: 100,
      pointerId: 1,
    });
    fireEvent.pointerMove(canvas, { clientX: 140, clientY: 130, pointerId: 1 });
    fireEvent.pointerMove(canvas, { clientX: 185, clientY: 165, pointerId: 1 });

    // No parent re-renders or serialization while dragging.
    expect(onChangeDiagram).not.toHaveBeenCalled();

    fireEvent.pointerUp(canvas, { clientX: 185, clientY: 165, pointerId: 1 });

    expect(onChangeDiagram).toHaveBeenCalledTimes(1);
    expect(onCommitDiagram).toHaveBeenCalledTimes(1);
    const next = onChangeDiagram.mock.calls[0][0] as DiagramState;
    expect(next.nodes.find((n) => n.id === "api")).toMatchObject({
      x: 305,
      y: 85,
    });
  });
});
