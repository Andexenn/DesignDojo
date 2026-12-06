import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { RubricProgressPanel } from "./RubricProgressPanel";

const TOPICS = ["sharding", "caching", "failure_resilience", "replication_consistency"];

describe("RubricProgressPanel", () => {
  it("shows the four stages with the current one marked", () => {
    render(<RubricProgressPanel stage="DEEP_DIVE" coverage={{}} topics={TOPICS} />);

    expect(screen.getByText("Clarify")).toBeInTheDocument();
    expect(screen.getByText("High-Level")).toBeInTheDocument();
    expect(screen.getByText("Deep Dive")).toBeInTheDocument();
    expect(screen.getByText("Wrap-Up")).toBeInTheDocument();
    expect(screen.getByText("Deep Dive").closest("li")).toHaveAttribute(
      "aria-current",
      "step"
    );
  });

  it("marks addressed topics and keeps outstanding topics visible", () => {
    render(
      <RubricProgressPanel
        stage="DEEP_DIVE"
        topics={TOPICS}
        coverage={{
          sharding: {
            topic: "sharding",
            covered: true,
            turn_covered: 4,
            evidence_quote: "We shard by short code prefix.",
          },
        }}
      />
    );

    expect(screen.getByText("Sharding")).toBeInTheDocument();
    expect(screen.getByText("Caching")).toBeInTheDocument();
    expect(screen.getByText("Failure Resilience")).toBeInTheDocument();
    expect(screen.getByText("Replication Consistency")).toBeInTheDocument();

    expect(screen.getByText("Addressed")).toBeInTheDocument();
    expect(screen.getAllByText("Outstanding")).toHaveLength(3);
    expect(screen.getByText("1/4 covered")).toBeInTheDocument();
    expect(screen.getByText(/We shard by short code prefix/i)).toBeInTheDocument();
    expect(screen.getByText("Turn 4:")).toBeInTheDocument();
  });

  it("includes a topic the engine tracked even if it is not in the catalog", () => {
    render(
      <RubricProgressPanel
        stage="WRAP_UP"
        topics={["sharding"]}
        coverage={{
          sharding: { topic: "sharding", covered: false },
          indexes: { topic: "indexes", covered: true, turn_covered: 6, evidence_quote: "Add a B-tree index." },
        }}
      />
    );

    expect(screen.getByText("Indexes")).toBeInTheDocument();
    expect(screen.getByText("1/2 covered")).toBeInTheDocument();
    expect(screen.getByText("Wrap-Up").closest("li")).toHaveAttribute(
      "aria-current",
      "step"
    );
  });
});
