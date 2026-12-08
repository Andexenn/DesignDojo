import { describe, expect, it } from "vitest";

import { readSuggestedReplies } from "./suggestions";
import type { InterviewStatePayload } from "./types";

function stateWith(replies: unknown): InterviewStatePayload {
  return {
    problem: "url-shortener",
    stage: "CLARIFYING",
    turnCount: 1,
    route: { suggested_replies: replies },
  } as InterviewStatePayload;
}

describe("readSuggestedReplies", () => {
  it("returns the engine chips in priority order", () => {
    expect(
      readSuggestedReplies(
        stateWith(["Scope first, then scale", "Assume 100M requests per month"])
      )
    ).toEqual(["Scope first, then scale", "Assume 100M requests per month"]);
  });

  it("drops non-strings, blanks, duplicates and overlong chips", () => {
    const long = "x".repeat(49);
    expect(
      readSuggestedReplies(
        stateWith(["Ask about scope", "   ", 42, "ask about SCOPE", long, "Assume 100M"])
      )
    ).toEqual(["Ask about scope", "Assume 100M"]);
  });

  it("caps the list at four chips", () => {
    expect(
      readSuggestedReplies(stateWith(["a", "b", "c", "d", "e"]))
    ).toHaveLength(4);
  });

  it("tolerates a missing or malformed route payload", () => {
    expect(readSuggestedReplies(undefined)).toEqual([]);
    expect(readSuggestedReplies(null)).toEqual([]);
    expect(readSuggestedReplies(stateWith("nope"))).toEqual([]);
  });
});
