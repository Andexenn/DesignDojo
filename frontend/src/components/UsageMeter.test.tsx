import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { QuotaExhaustedCard } from "./QuotaExhaustedCard";
import { UsageMeter } from "./UsageMeter";

describe("UsageMeter", () => {
  it("shows remaining turns and when the budget resets", () => {
    render(
      <UsageMeter
        remaining={12}
        limit={20}
        resetAt={Date.now() / 1000 + 3600}
      />
    );

    expect(screen.getByText("12 of 20 turns left")).toBeInTheDocument();
    expect(screen.getByText(/resets in/i)).toBeInTheDocument();
  });

  it("marks a near-limit budget without hiding the numbers", () => {
    render(
      <UsageMeter remaining={2} limit={20} resetAt={Date.now() / 1000 + 600} />
    );

    expect(screen.getByText("2 of 20 turns left")).toBeInTheDocument();
    expect(screen.getByTestId("usage-meter")).toHaveAttribute("data-near-limit", "true");
  });
});

describe("QuotaExhaustedCard", () => {
  it("offers both escape hatches without a red error wall", () => {
    const onUseByok = vi.fn();
    const onUpgrade = vi.fn();

    render(
      <QuotaExhaustedCard
        limit={20}
        resetAt={Date.now() / 1000 + 1800}
        onUseByok={onUseByok}
        onUpgrade={onUpgrade}
      />
    );

    expect(screen.getByText(/used all 20 free turns/i)).toBeInTheDocument();
    expect(screen.getByText(/progress is saved/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /use your own key/i }));
    expect(onUseByok).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /upgrade/i }));
    expect(onUpgrade).toHaveBeenCalledTimes(1);
  });
});
