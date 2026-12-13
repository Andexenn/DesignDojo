/**
 * History surfaces (session list, traces) are account-only in cloud mode.
 *
 * `GET /interview/sessions` is guarded by `require_account_identity`, which returns 403 for
 * guests by design — a lost guest token must not expose old runs. The client therefore has to
 * decide *before* calling whether the caller is allowed, and it cannot answer that until
 * `/api/config/capabilities` has resolved. Calling early made every guest deep-link visit emit
 * a 403 and log a failed request.
 */
export interface HistoryAccessInput {
  /** Deployment mode from `/api/config/capabilities`. */
  mode: "local" | "cloud";
  /** Whether accounts exist in this deployment. */
  authEnabled: boolean;
  /** Whether the browser holds a signed-in session. */
  hasAuthSession: boolean;
  /** False until `/api/config/capabilities` has answered once. */
  capabilitiesResolved: boolean;
}

/**
 * Returns true when the client may request account history.
 *
 * Local single-tenant deployments keep the open behaviour. Cloud deployments need a real
 * account, and nothing may be requested before the capabilities answer is known.
 */
export function canRequestAccountHistory({
  mode,
  authEnabled,
  hasAuthSession,
  capabilitiesResolved,
}: HistoryAccessInput): boolean {
  if (!capabilitiesResolved) return false;
  if (mode === "local") return true;
  return authEnabled && hasAuthSession;
}
