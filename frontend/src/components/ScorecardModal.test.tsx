import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ScorecardModal } from "./ScorecardModal";
import type { ScorecardResult } from "@/lib/types";

const SCORECARD: ScorecardResult = {
  total_score: 82,
  belt: "green",
  status: "complete",
  dimensions: {
    scalability: { score: 4, weight: 25, feedback: "Solid sharding plan." },
  },
  evidence: [{ rubric: "scalability", turn: 4, quote: "We shard by short code." }],
  strengths: ["Clear capacity math"],
  weaknesses: ["No cache invalidation story"],
};

describe("ScorecardModal sharing", () => {
  it("creates, copies and revokes a public share link", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    const onCreateShareLink = vi
      .fn()
      .mockResolvedValue("https://dojo.example/share/?token=abc");
    const onRevokeShareLink = vi.fn().mockResolvedValue(undefined);

    render(
      <ScorecardModal
        scorecard={SCORECARD}
        problemTitle="Design a URL Shortener"
        isOpen
        onClose={vi.fn()}
        onReturnLobby={vi.fn()}
        onCreateShareLink={onCreateShareLink}
        onRevokeShareLink={onRevokeShareLink}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /share scorecard/i }));

    const link = await screen.findByDisplayValue("https://dojo.example/share/?token=abc");
    expect(link).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /copy share link/i }));
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith("https://dojo.example/share/?token=abc")
    );

    fireEvent.click(screen.getByRole("button", { name: /revoke share link/i }));
    await waitFor(() => expect(onRevokeShareLink).toHaveBeenCalledTimes(1));
    await waitFor(() =>
      expect(screen.queryByDisplayValue("https://dojo.example/share/?token=abc")).toBeNull()
    );
  });
});
