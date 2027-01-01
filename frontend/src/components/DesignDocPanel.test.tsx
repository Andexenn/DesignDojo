import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { DesignDocPanel } from "./DesignDocPanel";
import type { DesignDoc } from "@/lib/types";

const POPULATED: DesignDoc = {
  functional: [{ text: "URL shortening", turn: 2 }],
  non_functional: [{ text: "Low latency targets", turn: 3 }],
  capacity: [{ text: "100M URLs per month", turn: 4 }],
  apis: [{ method: "POST", path: "/links", purpose: "Create a short link", turn: 5 }],
  data_model: [
    { name: "Links", fields: [], relationships: ["Link Service → Links"], turn: 5 },
  ],
  tradeoffs: [
    { topic: "sharding", decision: "We shard by short code prefix.", turn: 4 },
  ],
  updated_at_turn: 5,
};

describe("DesignDocPanel", () => {
  it("renders every engine-sourced section", () => {
    render(<DesignDocPanel designDoc={POPULATED} />);

    expect(screen.getByText("URL shortening")).toBeInTheDocument();
    expect(screen.getByText("Low latency targets")).toBeInTheDocument();
    expect(screen.getByText("100M URLs per month")).toBeInTheDocument();
    expect(screen.getByText("POST")).toBeInTheDocument();
    expect(screen.getByText("/links")).toBeInTheDocument();
    expect(screen.getByText("Links")).toBeInTheDocument();
    expect(screen.getByText("sharding")).toBeInTheDocument();
    expect(screen.getByText(/short code prefix/i)).toBeInTheDocument();
  });

  it("keeps empty sections honest instead of inventing content", () => {
    render(
      <DesignDocPanel
        designDoc={{
          functional: [],
          non_functional: [],
          capacity: [],
          apis: [],
          data_model: [],
          tradeoffs: [],
          updated_at_turn: 1,
        }}
      />
    );

    expect(
      screen.getByText(/your design doc fills in automatically/i)
    ).toBeInTheDocument();
    expect(screen.getAllByText(/not established yet/i).length).toBe(6);
  });
});
