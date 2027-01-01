import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { StageGuideStrip } from "./StageGuideStrip";

describe("StageGuideStrip", () => {
  it("renders stage-specific guidance and wires guide + dismiss actions", () => {
    const onDismiss = vi.fn();
    const onOpenGuide = vi.fn();

    render(
      <StageGuideStrip
        stage="CLARIFYING"
        onDismiss={onDismiss}
        onOpenGuide={onOpenGuide}
      />
    );

    expect(screen.getByText(/Clarify first:/i)).toBeInTheDocument();
    expect(screen.getByText(/ask the analyst/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /full guide/i }));
    expect(onOpenGuide).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /dismiss stage tip/i }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("adapts its guidance when the interview enters Deep Dive", () => {
    render(
      <StageGuideStrip
        stage="DEEP_DIVE"
        onDismiss={vi.fn()}
        onOpenGuide={vi.fn()}
      />
    );

    expect(screen.getByText(/Defend your design:/i)).toBeInTheDocument();
  });
});
