const GUEST_TOKEN_KEY = "designdojo_guest_token_v1";

/**
 * Reads the anonymous session token issued by `POST /interview/start`.
 *
 * Cloud deployments are multi-tenant: the token proves which guest owns a session.
 * Local deployments never issue one, so this stays empty and requests stay anonymous.
 */
export function loadGuestToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(GUEST_TOKEN_KEY);
    return raw && raw.trim() ? raw.trim() : null;
  } catch {
    return null;
  }
}

export function rememberGuestToken(token: string | null | undefined): void {
  if (typeof window === "undefined") return;
  try {
    if (token && token.trim()) {
      window.localStorage.setItem(GUEST_TOKEN_KEY, token.trim());
    } else {
      window.localStorage.removeItem(GUEST_TOKEN_KEY);
    }
  } catch {
    // Ignore storage quota / privacy restrictions
  }
}

/** Adds the guest bearer token to session-scoped requests when one is stored. */
export function buildSessionAuthHeaders(): Record<string, string> {
  const token = loadGuestToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}