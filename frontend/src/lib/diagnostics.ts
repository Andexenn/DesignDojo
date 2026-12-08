/**
 * Local-only Diagnostics preference.
 *
 * Execution traces expose routing metadata, prompts and guard details, so they
 * are opt-in per browser. This is a UI preference only; the API still enforces
 * that guests cannot read history or traces at all.
 */
const DIAGNOSTICS_STORAGE_KEY = "designdojo_diagnostics_v1";

export function loadDiagnosticsEnabled(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(DIAGNOSTICS_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

export function saveDiagnosticsEnabled(enabled: boolean): void {
  if (typeof window === "undefined") return;
  try {
    if (enabled) {
      window.localStorage.setItem(DIAGNOSTICS_STORAGE_KEY, "1");
    } else {
      window.localStorage.removeItem(DIAGNOSTICS_STORAGE_KEY);
    }
  } catch {
    // Ignore quota / privacy restrictions.
  }
}
