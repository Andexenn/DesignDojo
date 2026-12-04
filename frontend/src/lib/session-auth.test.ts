import { beforeEach, describe, expect, it } from "vitest";

import {
  buildSessionAuthHeaders,
  loadGuestToken,
  rememberGuestToken,
} from "./session-auth";

describe("session-auth", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("stores the guest token and adds it as a bearer header", () => {
    expect(loadGuestToken()).toBeNull();
    expect(buildSessionAuthHeaders()).toEqual({});

    rememberGuestToken("guest-token-123");
    expect(loadGuestToken()).toBe("guest-token-123");
    expect(buildSessionAuthHeaders()).toEqual({
      Authorization: "Bearer guest-token-123",
    });
  });

  it("clears the token when passed an empty value", () => {
    rememberGuestToken("guest-token-123");
    rememberGuestToken(null);

    expect(loadGuestToken()).toBeNull();
    expect(buildSessionAuthHeaders()).toEqual({});
  });
});