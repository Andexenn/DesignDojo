"use client";

import { apiUrl } from "@/lib/dojo-constants";

const AUTH_STORAGE_KEY = "designdojo_auth_v1";
const REFRESH_SKEW_SECONDS = 30;

/** Dispatched whenever the stored account session changes (save, refresh or clear). */
export const AUTH_CHANGED_EVENT = "designdojo:auth-changed";

export type AuthMode = "login" | "signup";

export interface AuthUser {
  user_id: string;
  email: string;
  display_name: string;
  created_at: string;
}

export interface AuthSession {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

interface TokenPairResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  refresh_token: string;
}

function notifyAuthChanged(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(AUTH_CHANGED_EVENT));
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

/** Reads the stored account session, rejecting anything that is not a usable pair. */
export function loadAuthSession(): AuthSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(AUTH_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as unknown;
    if (!isRecord(parsed)) return null;
    const user = parsed.user;
    if (
      typeof parsed.access_token !== "string" ||
      !parsed.access_token ||
      typeof parsed.refresh_token !== "string" ||
      !parsed.refresh_token ||
      !isRecord(user) ||
      typeof user.user_id !== "string" ||
      typeof user.email !== "string"
    ) {
      return null;
    }
    return parsed as unknown as AuthSession;
  } catch {
    return null;
  }
}

export function saveAuthSession(session: AuthSession): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(session));
  } catch {
    // Ignore storage quota / privacy restrictions
  }
  notifyAuthChanged();
}

export function clearAuthSession(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(AUTH_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
  notifyAuthChanged();
}

function decodeJwtExpiry(token: string): number | null {
  const payload = token.split(".")[1];
  if (!payload) return null;
  try {
    const padded = payload.replace(/-/g, "+").replace(/_/g, "/");
    const decoded = JSON.parse(
      atob(padded + "=".repeat((4 - (padded.length % 4)) % 4))
    ) as unknown;
    if (!isRecord(decoded) || typeof decoded.exp !== "number") return null;
    return decoded.exp;
  } catch {
    return null;
  }
}

/** True when the access token can still be used; undecodable tokens are left to the server. */
export function isAccessTokenFresh(
  session: AuthSession,
  skewSeconds: number = REFRESH_SKEW_SECONDS
): boolean {
  const expiresAt = decodeJwtExpiry(session.access_token);
  if (expiresAt === null) return true;
  return expiresAt > Math.floor(Date.now() / 1000) + skewSeconds;
}

let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(session: AuthSession): Promise<string | null> {
  try {
    const response = await fetch(apiUrl("/auth/refresh"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: session.refresh_token }),
    });
    if (!response.ok) {
      // The refresh token was revoked, reused or expired: drop the stale account.
      clearAuthSession();
      return null;
    }
    const pair = (await response.json()) as TokenPairResponse;
    const next: AuthSession = {
      ...session,
      access_token: pair.access_token,
      refresh_token: pair.refresh_token,
      token_type: pair.token_type,
      expires_in: pair.expires_in,
    };
    saveAuthSession(next);
    return next.access_token;
  } catch {
    // Transient network failure: keep the current token and let the request fail.
    return session.access_token;
  }
}

/**
 * Returns a usable access token, rotating the refresh token first when it is about to
 * expire. Concurrent callers share one refresh so the rotating token is never replayed.
 */
export async function getValidAccessToken(): Promise<string | null> {
  const session = loadAuthSession();
  if (!session) return null;
  if (isAccessTokenFresh(session)) return session.access_token;
  if (!refreshInFlight) {
    refreshInFlight = refreshAccessToken(session).finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

function errorMessage(payload: unknown, fallback: string): string {
  if (isRecord(payload) && typeof payload.detail === "string" && payload.detail.trim()) {
    return payload.detail;
  }
  return fallback;
}

/** Signs in or creates an account and loads the profile shown in the account menu. */
export async function authenticate(
  mode: AuthMode,
  email: string,
  password: string,
  displayName: string = ""
): Promise<AuthSession> {
  const path = mode === "signup" ? "/auth/signup" : "/auth/login";
  const body =
    mode === "signup"
      ? { email, password, display_name: displayName }
      : { email, password };

  const response = await fetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const fallback =
      response.status === 429
        ? "Too many attempts. Try again shortly."
        : `Could not sign in (HTTP ${response.status}).`;
    throw new Error(errorMessage(payload, fallback));
  }
  const pair = payload as TokenPairResponse;

  const meResponse = await fetch(apiUrl("/auth/me"), {
    headers: { Authorization: `Bearer ${pair.access_token}` },
  });
  const me: unknown = await meResponse.json().catch(() => null);
  if (!meResponse.ok || !isRecord(me) || typeof me.email !== "string") {
    throw new Error("Signed in, but your profile could not be loaded. Try again.");
  }
  return { ...pair, user: me as unknown as AuthUser };
}

/** Adopts the sessions owned by the browser's guest token onto the signed-in account. */
export async function claimGuestSessions(
  accessToken: string,
  guestToken: string
): Promise<number> {
  const response = await fetch(apiUrl("/auth/claim-guest"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ guest_token: guestToken }),
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(
      errorMessage(payload, `Could not save this interview (HTTP ${response.status}).`)
    );
  }
  if (isRecord(payload) && typeof payload.claimed === "number") {
    return payload.claimed;
  }
  return 0;
}

/** Revokes the refresh token server-side; local state is cleared by the caller. */
export async function revokeAuthSession(refreshToken: string): Promise<void> {
  try {
    await fetch(apiUrl("/auth/logout"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
  } catch {
    // Best effort: the local session is cleared regardless.
  }
}