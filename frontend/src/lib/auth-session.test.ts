import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  clearAuthSession,
  getValidAccessToken,
  isAccessTokenFresh,
  loadAuthSession,
  saveAuthSession,
  type AuthSession,
} from "./auth-session";

function tokenWithExpiry(expiresAt: number): string {
  const payload = btoa(JSON.stringify({ exp: expiresAt }))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
  return `header.${payload}.signature`;
}

function sessionWith(token: string, refreshToken = "refresh-1"): AuthSession {
  return {
    access_token: token,
    refresh_token: refreshToken,
    token_type: "bearer",
    expires_in: 900,
    user: {
      user_id: "user-1",
      email: "dev@example.com",
      display_name: "Dev",
      created_at: "2026-12-04T00:00:00+00:00",
    },
  };
}

describe("auth-session", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("round-trips and clears the stored account", () => {
    const session = sessionWith(tokenWithExpiry(Math.floor(Date.now() / 1000) + 600));
    expect(loadAuthSession()).toBeNull();

    saveAuthSession(session);
    expect(loadAuthSession()).toEqual(session);

    clearAuthSession();
    expect(loadAuthSession()).toBeNull();
  });

  it("ignores malformed stored values", () => {
    window.localStorage.setItem("designdojo_auth_v1", "{not-json");
    expect(loadAuthSession()).toBeNull();

    window.localStorage.setItem("designdojo_auth_v1", JSON.stringify({ access_token: "a" }));
    expect(loadAuthSession()).toBeNull();
  });

  it("knows when the access token is about to expire", () => {
    const now = Math.floor(Date.now() / 1000);
    expect(isAccessTokenFresh(sessionWith(tokenWithExpiry(now + 600)))).toBe(true);
    expect(isAccessTokenFresh(sessionWith(tokenWithExpiry(now - 5)))).toBe(false);
  });

  it("refreshes an expired access token once for concurrent callers", async () => {
    const now = Math.floor(Date.now() / 1000);
    const refreshed = tokenWithExpiry(now + 900);
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        access_token: refreshed,
        refresh_token: "refresh-2",
        token_type: "bearer",
        expires_in: 900,
      }),
    }));
    vi.stubGlobal("fetch", fetchMock as unknown as typeof fetch);

    saveAuthSession(sessionWith(tokenWithExpiry(now - 10)));

    const [first, second] = await Promise.all([getValidAccessToken(), getValidAccessToken()]);
    expect(first).toBe(refreshed);
    expect(second).toBe(refreshed);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(loadAuthSession()?.refresh_token).toBe("refresh-2");
  });

  it("drops the account when the refresh token is rejected", async () => {
    const now = Math.floor(Date.now() / 1000);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({ ok: false, status: 401, json: async () => ({}) })) as unknown as typeof fetch
    );
    saveAuthSession(sessionWith(tokenWithExpiry(now - 10)));

    expect(await getValidAccessToken()).toBeNull();
    expect(loadAuthSession()).toBeNull();
  });
});