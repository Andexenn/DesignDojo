import { describe, expect, it } from "vitest";

import { buildScorecardMarkdown, scorecardMarkdownFilename } from "./scorecard-markdown";
import type { SharedScorecard } from "./types";

const SCORECARD: SharedScorecard = {
  kata: "url-shortener",
  title: "Design a URL Shortener (TinyURL / Bitly)",
  belt: "green",
  total_score: 82,
  status: "complete",
  dimensions: {
    scalability: { score: 4, weight: 30, feedback: "Solid sharding plan." },
    trade_off_articulation: { score: 3, weight: 25, feedback: "Clear | trade-off" },
  },
  strengths: ["Clear capacity math"],
  weaknesses: ["No cache invalidation story"],
  evidence: [
    { rubric: "scalability", turn: 4, quote: "We shard by short code." },
  ],
};

describe("buildScorecardMarkdown", () => {
  it("emits every section the report requires", () => {
    const markdown = buildScorecardMarkdown(SCORECARD);

    expect(markdown).toContain("# Design a URL Shortener (TinyURL / Bitly)");
    expect(markdown).toContain("**Kata:** `url-shortener`");
    expect(markdown).toContain("**Belt:** green");
    expect(markdown).toContain("**Score:** 82/100");
    expect(markdown).toContain("## Rubric");
    expect(markdown).toContain("| Scalability | 4/5 | 30% | Solid sharding plan. |");
    expect(markdown).toContain("## Strengths");
    expect(markdown).toContain("- Clear capacity math");
    expect(markdown).toContain("## Next Steps");
    expect(markdown).toContain("- No cache invalidation story");
    expect(markdown).toContain("## Transcript Evidence");
    expect(markdown).toContain("### Scalability · Turn 4");
    expect(markdown).toContain("> We shard by short code.");
  });

  it("escapes table cells and keeps long sessions intact", () => {
    const markdown = buildScorecardMarkdown(SCORECARD);
    expect(markdown).toContain("Clear \\| trade-off");

    const longSession: SharedScorecard = {
      ...SCORECARD,
      evidence: Array.from({ length: 60 }, (_, i) => ({
        rubric: "scalability",
        turn: i + 2,
        quote: `Evidence line ${i + 1}`,
      })),
    };
    const longMarkdown = buildScorecardMarkdown(longSession);
    expect(longMarkdown).toContain("### Scalability · Turn 2");
    expect(longMarkdown).toContain("### Scalability · Turn 61");
  });

  it("stays honest when a section is empty", () => {
    const empty: SharedScorecard = {
      ...SCORECARD,
      dimensions: {},
      strengths: [],
      weaknesses: [],
      evidence: [],
    };
    const markdown = buildScorecardMarkdown(empty);
    expect(markdown).toContain("_No dimension scores were recorded._");
    expect(markdown).toContain("_No strengths were recorded._");
    expect(markdown).toContain("_No next steps were recorded._");
    expect(markdown).toContain("_No verbatim receipts were recorded._");
  });

  it("builds a safe download filename", () => {
    expect(scorecardMarkdownFilename(SCORECARD)).toBe(
      "design-a-url-shortener-tinyurl-bitly-scorecard.md"
    );
  });
});
