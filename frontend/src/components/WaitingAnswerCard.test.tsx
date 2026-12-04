import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { WaitingAnswerCard } from "./WaitingAnswerCard";
import { AGENTS } from "@/lib/dojo-constants";

describe("WaitingAnswerCard", () => {
  it("shows the live agent status and lets the candidate stop", () => {
    const onStop = vi.fn();

    render(
      <WaitingAnswerCard
        agent={AGENTS.analyst}
        elapsedSeconds={12}
        detail="Deciding which specialist should reply..."
        onStop={onStop}
      />
    );

    expect(
      screen.getByText("Deciding which specialist should reply...")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /stop/i }));

    expect(onStop).toHaveBeenCalledTimes(1);
  });

  it("falls back to a time-based label when no status detail is available", () => {
    render(<WaitingAnswerCard agent={AGENTS.analyst} elapsedSeconds={2} />);

    expect(screen.getByText("Thinking")).toBeInTheDocument();
  });
});