import { beforeEach, describe, expect, it } from "vitest";

import {
  clearAuthSession,
  saveAuthSession,
  type AuthSession,
} from "./auth-session";
import {
  buildSessionAuthHeaders,
  loadGuestToken,
  rememberGuestToken,
} from "./session-auth";

const ACCOUNT: AuthSession = {
  access_token: "access-token-123",
  refresh_token: "refresh-token-123",
  token_type: "bearer",
  expires_in: 900,
  user: {
    user_id: "user-1",
    email: "dev@example.com",
    display_name: "Dev",
    created_at: "2026-12-04T00:00:00+00:00",
  },
};

describe("session-auth", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("stores the guest token and adds it as a bearer header", async () => {
    expect(loadGuestToken()).toBeNull();
    expect(await buildSessionAuthHeaders()).toEqual({});

    rememberGuestToken("guest-token-123");
    expect(loadGuestToken()).toBe("guest-token-123");
    expect(await buildSessionAuthHeaders()).toEqual({
      Authorization: "Bearer guest-token-123",
    });
  });

  it("prefers a signed-in account over the guest identity", async () => {
    rememberGuestToken("guest-token-123");
    saveAuthSession(ACCOUNT);

    expect(await buildSessionAuthHeaders()).toEqual({
      Authorization: "Bearer access-token-123",
    });

    clearAuthSession();
    expect(await buildSessionAuthHeaders()).toEqual({
      Authorization: "Bearer guest-token-123",
    });
  });

  it("clears the guest token when passed an empty value", () => {
    rememberGuestToken("guest-token-123");
    rememberGuestToken(null);

    expect(loadGuestToken()).toBeNull();
  });
});