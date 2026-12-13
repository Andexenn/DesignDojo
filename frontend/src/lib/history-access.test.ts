import { describe, expect, it } from "vitest";

import { canRequestAccountHistory } from "./history-access";

describe("canRequestAccountHistory", () => {
  it("refuses to call before capabilities resolve", () => {
    expect(
      canRequestAccountHistory({
        mode: "local",
        authEnabled: false,
        hasAuthSession: false,
        capabilitiesResolved: false,
      })
    ).toBe(false);
  });

  it("allows local single-tenant deployments without an account", () => {
    expect(
      canRequestAccountHistory({
        mode: "local",
        authEnabled: false,
        hasAuthSession: false,
        capabilitiesResolved: true,
      })
    ).toBe(true);
  });

  it("blocks cloud guests, whose history endpoint is 403 by design", () => {
    expect(
      canRequestAccountHistory({
        mode: "cloud",
        authEnabled: true,
        hasAuthSession: false,
        capabilitiesResolved: true,
      })
    ).toBe(false);
  });

  it("allows signed-in cloud users", () => {
    expect(
      canRequestAccountHistory({
        mode: "cloud",
        authEnabled: true,
        hasAuthSession: true,
        capabilitiesResolved: true,
      })
    ).toBe(true);
  });

  it("blocks cloud deployments that have auth disabled and no session", () => {
    expect(
      canRequestAccountHistory({
        mode: "cloud",
        authEnabled: false,
        hasAuthSession: false,
        capabilitiesResolved: true,
      })
    ).toBe(false);
  });
});
