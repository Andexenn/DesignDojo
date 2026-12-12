import { describe, expect, it } from "vitest";

import { formatCompactTokens } from "./format";

describe("formatCompactTokens", () => {
  it("renders the session budget without a trailing zero decimal", () => {
    expect(formatCompactTokens(100_000)).toBe("100k");
    expect(formatCompactTokens(1_000_000)).toBe("1M");
  });

  it("keeps one decimal for fractional magnitudes", () => {
    expect(formatCompactTokens(28_600)).toBe("28.6k");
    expect(formatCompactTokens(1_250_000)).toBe("1.3M");
    expect(formatCompactTokens(1_500)).toBe("1.5k");
  });

  it("treats empty, negative and sub-thousand values plainly", () => {
    expect(formatCompactTokens(0)).toBe("0");
    expect(formatCompactTokens(-5)).toBe("0");
    expect(formatCompactTokens(Number.NaN)).toBe("0");
    expect(formatCompactTokens(999)).toBe("999");
  });
});
