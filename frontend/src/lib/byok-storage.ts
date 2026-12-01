"use client";

import type {
  DeploymentCapabilities,
  ProviderConfigState,
  TaskModelOverrideState,
  TaskModelRole,
} from "@/lib/types";

const BYOK_STORAGE_KEY = "designdojo_byok_session_v1";
const PKCE_VERIFIER_KEY = "designdojo_openrouter_pkce_verifier";

export const TASK_MODEL_ROLES: readonly TaskModelRole[] = ["analyzer", "interviewer", "vision"];

export function createEmptyTaskModelOverride(): TaskModelOverrideState {
  return {
    provider: "",
    model: "",
    baseUrl: "",
    apiKey: "",
    hasKey: false,
    maskedKey: "",
    clearApiKey: false,
  };
}

export function createEmptyTaskModels(): Record<TaskModelRole, TaskModelOverrideState> {
  return {
    analyzer: createEmptyTaskModelOverride(),
    interviewer: createEmptyTaskModelOverride(),
    vision: createEmptyTaskModelOverride(),
  };
}

function normalizeTaskModels(raw: unknown): Record<TaskModelRole, TaskModelOverrideState> {
  const out = createEmptyTaskModels();
  if (!raw || typeof raw !== "object") return out;
  const rec = raw as Record<string, unknown>;
  for (const role of TASK_MODEL_ROLES) {
    const item = rec[role];
    if (!item || typeof item !== "object") continue;
    const t = item as Partial<TaskModelOverrideState>;
    const apiKey = typeof t.apiKey === "string" ? t.apiKey : "";
    out[role] = {
      provider: typeof t.provider === "string" ? t.provider : "",
      model: typeof t.model === "string" ? t.model : "",
      baseUrl: typeof t.baseUrl === "string" ? t.baseUrl : "",
      apiKey,
      hasKey: Boolean(apiKey),
      maskedKey: "",
      clearApiKey: false,
    };
  }
  return out;
}

export interface StoredByokSession {
  credentialMode: "free_tier" | "byok";
  provider: string;
  model: string;
  baseUrl: string;
  apiKey: string;
  llmDisableThinking: boolean;
  taskModels: Record<TaskModelRole, TaskModelOverrideState>;
  jevEnabled: boolean;
  jevMode: "off" | "active" | "shadow";
  jevStrategy: "selective" | "always";
  jevBaseUrl: string;
  jevApiKey: string;
}

function getSessionStorageSafe(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function loadByokSession(): StoredByokSession | null {
  const store = getSessionStorageSafe();
  if (!store) return null;
  try {
    const raw = store.getItem(BYOK_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredByokSession>;
    return {
      credentialMode: parsed.credentialMode === "byok" ? "byok" : "free_tier",
      provider: typeof parsed.provider === "string" ? parsed.provider : "openrouter",
      model: typeof parsed.model === "string" ? parsed.model : "",
      baseUrl: typeof parsed.baseUrl === "string" ? parsed.baseUrl : "",
      apiKey: typeof parsed.apiKey === "string" ? parsed.apiKey : "",
      llmDisableThinking:
        typeof parsed.llmDisableThinking === "boolean" ? parsed.llmDisableThinking : true,
      taskModels: normalizeTaskModels(parsed.taskModels),
      jevEnabled: Boolean(parsed.jevEnabled),
      jevMode:
        parsed.jevMode === "active" || parsed.jevMode === "shadow" ? parsed.jevMode : "off",
      jevStrategy: parsed.jevStrategy === "always" ? "always" : "selective",
      jevBaseUrl: typeof parsed.jevBaseUrl === "string" ? parsed.jevBaseUrl : "",
      jevApiKey: typeof parsed.jevApiKey === "string" ? parsed.jevApiKey : "",
    };
  } catch {
    return null;
  }
}

export function saveByokSession(config: ProviderConfigState): void {
  const store = getSessionStorageSafe();
  if (!store) return;
  const payload: StoredByokSession = {
    credentialMode: config.credentialMode,
    provider: config.provider,
    model: config.model,
    baseUrl: config.baseUrl,
    apiKey: config.apiKey,
    llmDisableThinking: config.llmDisableThinking,
    taskModels: normalizeTaskModels(config.taskModels),
    jevEnabled: config.jevEnabled,
    jevMode: config.jevEnabled ? (config.jevMode === "shadow" ? "shadow" : "active") : "off",
    jevStrategy: config.jevStrategy,
    jevBaseUrl: config.jevBaseUrl,
    jevApiKey: config.jevApiKey,
  };
  try {
    store.setItem(BYOK_STORAGE_KEY, JSON.stringify(payload));
  } catch {
    // Ignore storage quota errors
  }
}

export function clearByokSession(): void {
  const store = getSessionStorageSafe();
  if (!store) return;
  try {
    store.removeItem(BYOK_STORAGE_KEY);
    store.removeItem(PKCE_VERIFIER_KEY);
  } catch {
    // Ignore storage errors
  }
}

/**
 * Builds ephemeral per-request HTTPS headers for stateless cloud BYOK pass-through.
 * In `local` mode returns an empty map so backend uses `~/.designdojo/config.json`.
 */
export function buildRequestAuthHeaders(
  config: ProviderConfigState,
  capabilities: DeploymentCapabilities
): Record<string, string> {
  if (capabilities.mode !== "cloud") {
    return {};
  }

  const headers: Record<string, string> = {};

  if (config.credentialMode === "byok" && config.apiKey.trim()) {
    headers["X-LLM-Provider"] = config.provider;
    headers["X-LLM-API-Key"] = config.apiKey.trim();
    if (config.model.trim()) {
      headers["X-LLM-Model"] = config.model.trim();
    }
    if (config.baseUrl.trim()) {
      headers["X-LLM-Base-URL"] = config.baseUrl.trim();
    }

    const headerPrefixByRole: Record<TaskModelRole, string> = {
      analyzer: "X-Analyzer",
      interviewer: "X-Interviewer",
      vision: "X-Vision",
    };
    for (const role of TASK_MODEL_ROLES) {
      const ovr = config.taskModels?.[role];
      if (!ovr) continue;
      const prefix = headerPrefixByRole[role];
      if (ovr.provider.trim()) headers[`${prefix}-Provider`] = ovr.provider.trim();
      if (ovr.model.trim()) headers[`${prefix}-Model`] = ovr.model.trim();
      if (ovr.baseUrl.trim()) headers[`${prefix}-Base-URL`] = ovr.baseUrl.trim();
      if (ovr.apiKey.trim()) headers[`${prefix}-API-Key`] = ovr.apiKey.trim();
    }
  }
  headers["X-LLM-Disable-Thinking"] = config.llmDisableThinking ? "true" : "false";

  if (config.jevEnabled && config.jevBaseUrl.trim() && config.jevApiKey.trim()) {
    headers["X-Jev-Enabled"] = "true";
    headers["X-Jev-Mode"] = config.jevMode === "shadow" ? "shadow" : "active";
    headers["X-Jev-Strategy"] = config.jevStrategy;
    headers["X-Jev-Base-URL"] = config.jevBaseUrl.trim();
    headers["X-Jev-API-Key"] = config.jevApiKey.trim();
  } else {
    headers["X-Jev-Enabled"] = "false";
  }

  return headers;
}

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

/**
 * Initiates OpenRouter OAuth PKCE flow directly from the browser so users can
 * issue a budget-capped, 1-click revocable key without pasting their master key.
 */
export async function startOpenRouterPkce(): Promise<void> {
  if (typeof window === "undefined" || !window.crypto?.subtle) {
    throw new Error("Browser Web Crypto API is required for OpenRouter OAuth PKCE.");
  }
  const randomBytes = new Uint8Array(32);
  window.crypto.getRandomValues(randomBytes);
  const codeVerifier = toBase64Url(randomBytes);

  const digest = await window.crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(codeVerifier)
  );
  const codeChallenge = toBase64Url(new Uint8Array(digest));

  const store = getSessionStorageSafe();
  store?.setItem(PKCE_VERIFIER_KEY, codeVerifier);

  const callbackUrl = `${window.location.origin}${window.location.pathname}`;
  const authUrl = new URL("https://openrouter.ai/auth");
  authUrl.searchParams.set("callback_url", callbackUrl);
  authUrl.searchParams.set("code_challenge", codeChallenge);
  authUrl.searchParams.set("code_challenge_method", "S256");

  window.location.assign(authUrl.toString());
}

/**
 * Exchanges `?code=...` directly with OpenRouter in the browser and returns
 * the scoped API key (never touches DesignDojo backend for OAuth exchange).
 */
export async function exchangeOpenRouterPkceCode(code: string): Promise<string> {
  const store = getSessionStorageSafe();
  const codeVerifier = store?.getItem(PKCE_VERIFIER_KEY) || "";
  if (!codeVerifier) {
    throw new Error("OpenRouter PKCE session expired. Please click Connect with OpenRouter again.");
  }

  const res = await fetch("https://openrouter.ai/api/v1/auth/keys", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      code,
      code_verifier: codeVerifier,
      code_challenge_method: "S256",
    }),
  });
  store?.removeItem(PKCE_VERIFIER_KEY);

  if (!res.ok) {
    throw new Error(`OpenRouter key exchange failed (HTTP ${res.status}).`);
  }
  const data = (await res.json()) as { key?: string };
  if (!data.key || typeof data.key !== "string") {
    throw new Error("OpenRouter did not return a scoped API key.");
  }
  return data.key;
}
