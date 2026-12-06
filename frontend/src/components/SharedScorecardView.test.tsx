import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SharedScorecardView } from "./SharedScorecardView";

const SCORECARD = {
  kata: "url-shortener",
  title: "Design a URL Shortener (TinyURL / Bitly)",
  belt: "green",
  total_score: 82,
  status: "complete",
  dimensions: {
    scalability: { score: 4, weight: 25, feedback: "Solid sharding plan." },
    reliability: { score: 3, weight: 25, feedback: "Add failover detail." },
  },
  strengths: ["Clear capacity math"],
  weaknesses: ["No cache invalidation story"],
  evidence: [{ rubric: "scalability", turn: 4, quote: "We shard by short code." }],
};

describe("SharedScorecardView", () => {
  it("renders the kata, belt, score, dimensions and evidence receipts", () => {
    render(<SharedScorecardView scorecard={SCORECARD} />);

    expect(screen.getByText(SCORECARD.title)).toBeInTheDocument();
    expect(screen.getByText("Green Belt")).toBeInTheDocument();
    expect(screen.getByText("82")).toBeInTheDocument();
    expect(screen.getAllByText("Scalability").length).toBeGreaterThan(0);
    expect(screen.getByText("Solid sharding plan.")).toBeInTheDocument();
    expect(screen.getByText("Clear capacity math")).toBeInTheDocument();
    expect(screen.getByText(/We shard by short code/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /markdown/i })).toBeInTheDocument();
  });
});
