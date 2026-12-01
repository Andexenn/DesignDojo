const KNOWN_SESSIONS_KEY = "designdojo_known_sessions_v1";
const MAX_STORED_SESSIONS = 50;

export function loadKnownSessionIds(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(KNOWN_SESSIONS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((id): id is string => typeof id === "string" && id.trim().length > 0)
      .slice(0, MAX_STORED_SESSIONS);
  } catch {
    return [];
  }
}

function writeKnownSessionIds(ids: string[]): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(
      KNOWN_SESSIONS_KEY,
      JSON.stringify(ids.slice(0, MAX_STORED_SESSIONS))
    );
  } catch {
    // Ignore storage quota / privacy restrictions
  }
}

export function rememberSessionId(sessionId: string): string[] {
  const clean = sessionId.trim();
  if (!clean) return loadKnownSessionIds();
  const existing = loadKnownSessionIds().filter((id) => id !== clean);
  const next = [clean, ...existing].slice(0, MAX_STORED_SESSIONS);
  writeKnownSessionIds(next);
  return next;
}

export function forgetSessionId(sessionId: string): string[] {
  const next = loadKnownSessionIds().filter((id) => id !== sessionId);
  writeKnownSessionIds(next);
  return next;
}
