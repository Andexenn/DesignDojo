import { beforeEach, describe, expect, it } from "vitest";

import { loadDiagnosticsEnabled, saveDiagnosticsEnabled } from "./diagnostics";

describe("diagnostics preference", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("defaults to off", () => {
    expect(loadDiagnosticsEnabled()).toBe(false);
  });

  it("round-trips the toggle", () => {
    saveDiagnosticsEnabled(true);
    expect(loadDiagnosticsEnabled()).toBe(true);

    saveDiagnosticsEnabled(false);
    expect(loadDiagnosticsEnabled()).toBe(false);
  });
});
