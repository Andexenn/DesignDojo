"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  Key,
  Loader2,
  Lock,
  Network,
  Plus,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Terminal,
  Trash2,
  X,
  Zap,
} from "lucide-react";
import { createEmptyTaskModelOverride } from "@/lib/byok-storage";
import type {
  DeploymentCapabilities,
  JevHealthResult,
  ProviderConfigState,
  ProviderModelItem,
  ProviderModelsResult,
  SshTunnelConnectPayload,
  SshTunnelStatus,
  TaskModelOverrideState,
} from "@/lib/types";

type EditableTaskRole = "analyzer" | "interviewer";

const TASK_ROLE_META: ReadonlyArray<{
  role: EditableTaskRole;
  title: string;
  description: string;
  placeholder: string;
}> = [
  {
    role: "analyzer",
    title: "Turn Analyzer",
    description:
      "Classifies intent, maps clarifying questions, and spots contradictions (JSON). Stronger models improve accuracy.",
    placeholder: "Same as main model (e.g. qwen3.5:4B or gemma-4-26b)",
  },
  {
    role: "interviewer",
    title: "Interviewer Replies",
    description:
      "Writes spoken responses from the Analyst, Architect, Skeptic, and Hiring Manager. Smaller models keep replies fast.",
    placeholder: "Same as main model (e.g. qwen3-1.7b or granite-4.2-3b)",
  },
];

function urlOriginOf(raw: string): string {
  try {
    return new URL(raw.trim()).origin.toLowerCase();
  } catch {
    return "";
  }
}

const SAAS_LLM_HOSTS = new Set([
  "openrouter.ai",
  "api.openai.com",
  "api.anthropic.com",
  "generativelanguage.googleapis.com",
  "api.groq.com",
]);

function inferDefaultJevUrl(candidateUrls: string[], isCloud: boolean): string {
  if (!isCloud) {
    for (const raw of candidateUrls) {
      const trimmed = raw.trim();
      if (!trimmed) continue;
      try {
        const parsed = new URL(trimmed);
        const host = parsed.hostname.toLowerCase();
        if (
          (parsed.protocol === "http:" || parsed.protocol === "https:") &&
          host &&
          !SAAS_LLM_HOSTS.has(host)
        ) {
          const formattedHost = parsed.hostname.includes(":")
            ? `[${parsed.hostname}]`
            : parsed.hostname;
          return `${parsed.protocol}//${formattedHost}:8081`;
        }
      } catch {
        // Ignore malformed partial input while typing
      }
    }
    return "http://127.0.0.1:8081";
  }
  return "";
}

const CUSTOM_MODELS_STORAGE_KEY = "designdojo_custom_models_v1";

function loadCustomModels(): Record<string, string[]> {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(CUSTOM_MODELS_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object") return {};
    const out: Record<string, string[]> = {};
    for (const [k, v] of Object.entries(parsed as Record<string, unknown>)) {
      if (Array.isArray(v)) {
        out[k] = v.filter((x): x is string => typeof x === "string" && x.trim().length > 0);
      }
    }
    return out;
  } catch {
    return {};
  }
}

function saveCustomModels(next: Record<string, string[]>): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(CUSTOM_MODELS_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Ignore quota or storage restriction errors
  }
}

const PRIVATE_OR_LOCAL_URL_RE =
  /^https?:\/\/(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.|[^/:]+\.(local|internal|lan|ts\.net))(?::\d+)?(?:\/|$)/i;

interface ConfigModalProps {
  isOpen: boolean;
  onClose: () => void;
  capabilities: DeploymentCapabilities;
  configData: ProviderConfigState;
  providerDefaults: Record<string, { model: string; base_url: string }>;
  onChange: (next: ProviderConfigState) => void;
  onSave: () => Promise<void>;
  onFetchModels: (
    provider: string,
    baseUrl: string,
    apiKey: string
  ) => Promise<ProviderModelsResult>;
  onClearKeys: () => void;
  onConnectOpenRouter: () => Promise<void>;
  onTestJev: () => Promise<JevHealthResult>;
  sshStatus: SshTunnelStatus | null;
  onRefreshSsh: () => Promise<void>;
  onConnectSsh: (payload: SshTunnelConnectPayload) => Promise<SshTunnelStatus>;
  onDisconnectSsh: () => Promise<SshTunnelStatus>;
  saved: boolean;
  errorMessage: string | null;
  pkceNotice: string | null;
}

export function ConfigModal({
  isOpen,
  onClose,
  capabilities,
  configData,
  providerDefaults,
  onChange,
  onSave,
  onFetchModels,
  onClearKeys,
  onConnectOpenRouter,
  onTestJev,
  sshStatus,
  onRefreshSsh,
  onConnectSsh,
  onDisconnectSsh,
  saved,
  errorMessage,
  pkceNotice,
}: ConfigModalProps) {
  const [testingJev, setTestingJev] = useState(false);
  const [jevHealth, setJevHealth] = useState<JevHealthResult | null>(null);
  const [saving, setSaving] = useState(false);
  const [connectingPkce, setConnectingPkce] = useState(false);

  // Dynamic server models & user-saved custom model IDs
  const [serverModels, setServerModels] = useState<ProviderModelItem[]>([]);
  const [modelsLoading, setModelsLoading] = useState(false);
  const [modelsHint, setModelsHint] = useState<string | null>(null);
  const [modelFilter, setModelFilter] = useState("");
  const [customModelsByProvider, setCustomModelsByProvider] = useState<Record<string, string[]>>(
    () => loadCustomModels()
  );

  // Per-task model routing UI state (open by default so task model split is discoverable)
  const [taskModelsExpanded, setTaskModelsExpanded] = useState(true);
  const [taskEndpointExpanded, setTaskEndpointExpanded] = useState<
    Record<EditableTaskRole, boolean>
  >({ analyzer: false, interviewer: false });
  const [taskServerModels, setTaskServerModels] = useState<
    Partial<Record<EditableTaskRole, ProviderModelItem[]>>
  >({});
  const [taskModelsLoading, setTaskModelsLoading] = useState<
    Partial<Record<EditableTaskRole, boolean>>
  >({});
  const [taskModelsHint, setTaskModelsHint] = useState<
    Partial<Record<EditableTaskRole, string | null>>
  >({});

  // Local / VPN SSH tunnel UI state
  const [sshExpanded, setSshExpanded] = useState(false);
  const [sshHost, setSshHost] = useState("");
  const [sshIdentityFile, setSshIdentityFile] = useState("");
  const [sshLocalPort, setSshLocalPort] = useState("8080");
  const [sshRemoteHost, setSshRemoteHost] = useState("127.0.0.1");
  const [sshRemotePort, setSshRemotePort] = useState("8080");
  const [sshBusy, setSshBusy] = useState(false);
  const [sshError, setSshError] = useState<string | null>(null);

  // Latest-callback/credential refs prevent unstable parent closures or typing from looping effects
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const onRefreshSshRef = useRef(onRefreshSsh);
  onRefreshSshRef.current = onRefreshSsh;
  const onFetchModelsRef = useRef(onFetchModels);
  onFetchModelsRef.current = onFetchModels;
  const latestConfigRef = useRef(configData);
  latestConfigRef.current = configData;
  const syncSeqRef = useRef(0);

  const syncModels = useCallback(async () => {
    const cur = latestConfigRef.current;
    if (capabilities.mode === "cloud" && cur.credentialMode === "free_tier") return;
    const seq = ++syncSeqRef.current;
    setModelsLoading(true);
    setModelsHint(null);
    try {
      const res = await onFetchModelsRef.current(cur.provider, cur.baseUrl, cur.apiKey);
      if (seq !== syncSeqRef.current) return;
      if (res.ok) {
        setServerModels(res.models || []);
        setModelsHint(
          res.models.length === 0 ? "No models returned by this endpoint." : null
        );
      } else {
        setServerModels([]);
        setModelsHint(res.error || "Unable to list server models.");
      }
    } catch {
      if (seq !== syncSeqRef.current) return;
      setServerModels([]);
      setModelsHint("Could not query server models.");
    } finally {
      if (seq === syncSeqRef.current) {
        setModelsLoading(false);
      }
    }
  }, [capabilities.mode]);

  const syncTaskModels = useCallback(
    async (role: EditableTaskRole) => {
      const cur = latestConfigRef.current;
      if (capabilities.mode === "cloud" && cur.credentialMode === "free_tier") return;
      const ovr = cur.taskModels?.[role] || createEmptyTaskModelOverride();
      const effProv = ovr.provider.trim() || cur.provider;
      const effUrl = ovr.baseUrl.trim() || cur.baseUrl;
      const effKey = ovr.apiKey.trim() || cur.apiKey;
      setTaskModelsLoading((prev) => ({ ...prev, [role]: true }));
      setTaskModelsHint((prev) => ({ ...prev, [role]: null }));
      try {
        const res = await onFetchModelsRef.current(effProv, effUrl, effKey);
        if (res.ok) {
          setTaskServerModels((prev) => ({ ...prev, [role]: res.models || [] }));
          setTaskModelsHint((prev) => ({
            ...prev,
            [role]: res.models.length === 0 ? "No models returned by this endpoint." : null,
          }));
        } else {
          setTaskServerModels((prev) => ({ ...prev, [role]: [] }));
          setTaskModelsHint((prev) => ({
            ...prev,
            [role]: res.error || "Unable to list models.",
          }));
        }
      } catch {
        setTaskServerModels((prev) => ({ ...prev, [role]: [] }));
        setTaskModelsHint((prev) => ({ ...prev, [role]: "Could not query server models." }));
      } finally {
        setTaskModelsLoading((prev) => ({ ...prev, [role]: false }));
      }
    },
    [capabilities.mode]
  );

  // Refresh SSH tunnel status ONCE per modal open & bind Escape cleanly
  useEffect(() => {
    if (!isOpen) {
      syncSeqRef.current += 1;
      setJevHealth(null);
      setSshError(null);
      setModelsHint(null);
      setModelFilter("");
      setTaskModelsHint({});
      return;
    }
    if (capabilities.ssh_tunnel_supported) {
      void onRefreshSshRef.current();
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCloseRef.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, capabilities.ssh_tunnel_supported]);

  // Auto-sync server model catalog ONLY on open / provider change / credential-mode toggle
  // (never on apiKey or baseUrl keystrokes, which previously hammered the server on every key)
  useEffect(() => {
    if (!isOpen) return;
    if (capabilities.mode === "cloud" && configData.credentialMode === "free_tier") return;
    const timer = window.setTimeout(() => {
      void syncModels();
    }, 150);
    return () => window.clearTimeout(timer);
  }, [isOpen, capabilities.mode, configData.credentialMode, configData.provider, syncModels]);

  useEffect(() => {
    if (!sshStatus) return;
    if (sshStatus.host && !sshHost) setSshHost(sshStatus.host);
    else if (!sshHost && sshStatus.config_hosts.length > 0) setSshHost(sshStatus.config_hosts[0]);
    if (sshStatus.connected) setSshExpanded(true);
  }, [sshStatus, sshHost]);

  if (!isOpen) return null;

  const isCloud = capabilities.mode === "cloud";
  const isCloudByok = isCloud && configData.credentialMode === "byok";
  const inferredJevUrl = inferDefaultJevUrl(
    [
      configData.baseUrl,
      configData.taskModels?.analyzer?.baseUrl || "",
      configData.taskModels?.interviewer?.baseUrl || "",
    ],
    isCloud
  );
  const isLocalOrVpnUrl = !isCloud && PRIVATE_OR_LOCAL_URL_RE.test(configData.baseUrl.trim());
  const isLocalOrVpnJevUrl = !isCloud && PRIVATE_OR_LOCAL_URL_RE.test(configData.jevBaseUrl.trim());
  const urlPattern = isCloud ? /^https:\/\/\S+/i : /^https?:\/\/\S+/i;

  const missingCloudLlmKey = isCloudByok && !configData.apiKey.trim();
  const invalidCloudLlmUrl =
    isCloudByok && Boolean(configData.baseUrl.trim()) && !urlPattern.test(configData.baseUrl.trim());
  const missingJevUrl = configData.jevEnabled && !urlPattern.test(configData.jevBaseUrl.trim());
  const missingJevKey =
    configData.jevEnabled &&
    !configData.jevApiKey.trim() &&
    !isLocalOrVpnJevUrl &&
    (isCloud || !configData.jevHasKey);
  const taskValidationErrors: Partial<Record<EditableTaskRole, string>> = {};
  const primaryOrigin = urlOriginOf(configData.baseUrl);
  for (const { role } of TASK_ROLE_META) {
    const ovr = configData.taskModels?.[role] || createEmptyTaskModelOverride();
    const tUrl = ovr.baseUrl.trim();
    const tProv = ovr.provider.trim();
    const tKey = ovr.apiKey.trim();
    if (isCloudByok && tUrl && !urlPattern.test(tUrl)) {
      taskValidationErrors[role] = "Cloud mode requires a valid https:// URL for custom endpoints.";
      continue;
    }
    if (isCloudByok && tUrl) {
      const taskOrigin = urlOriginOf(tUrl);
      if ((!primaryOrigin || taskOrigin !== primaryOrigin) && !tKey && tProv !== "ollama") {
        taskValidationErrors[role] = "Provide a task API key when targeting a different host.";
        continue;
      }
    }
    if (isCloudByok && tProv && tProv !== configData.provider && !tKey && tProv !== "ollama") {
      taskValidationErrors[role] = "Provide a task API key when switching to a different provider.";
    }
  }
  const hasTaskValidationError = Object.keys(taskValidationErrors).length > 0;
  const activeTaskOverrideCount = TASK_ROLE_META.filter(({ role }) => {
    const ovr = configData.taskModels?.[role];
    return Boolean(
      ovr && (ovr.model.trim() || ovr.baseUrl.trim() || ovr.provider.trim() || ovr.apiKey.trim() || ovr.hasKey)
    );
  }).length;

  const canSave =
    !saving &&
    !missingCloudLlmKey &&
    !invalidCloudLlmUrl &&
    !hasTaskValidationError &&
    !missingJevUrl &&
    !missingJevKey;

  const hasStoredTabKey =
    isCloud &&
    Boolean(
      configData.apiKey.trim() ||
        configData.jevApiKey.trim() ||
        TASK_ROLE_META.some(({ role }) => configData.taskModels?.[role]?.apiKey.trim())
    );
  const showNonThinkingControl = !isCloud || configData.credentialMode === "byok";

  const activeProviderKey = configData.provider || "openai";
  const savedCustomModels = customModelsByProvider[activeProviderKey] || [];
  const trimmedModel = configData.model.trim();
  const canSaveCurrentModel =
    Boolean(trimmedModel) &&
    !savedCustomModels.some((m) => m.toLowerCase() === trimmedModel.toLowerCase());

  const handleAddCustomModel = () => {
    if (!trimmedModel || !canSaveCurrentModel) return;
    const nextList = [trimmedModel, ...savedCustomModels];
    const nextMap = { ...customModelsByProvider, [activeProviderKey]: nextList };
    setCustomModelsByProvider(nextMap);
    saveCustomModels(nextMap);
  };

  const handleRemoveCustomModel = (modelId: string) => {
    const nextList = savedCustomModels.filter((m) => m !== modelId);
    const nextMap = { ...customModelsByProvider, [activeProviderKey]: nextList };
    setCustomModelsByProvider(nextMap);
    saveCustomModels(nextMap);
  };

  const filteredServerModels = modelFilter.trim()
    ? serverModels.filter((m) =>
        m.id.toLowerCase().includes(modelFilter.trim().toLowerCase())
      )
    : serverModels;

  const handleToggleJev = () => {
    const nextEnabled = !configData.jevEnabled;
    setJevHealth(null);
    const curJev = configData.jevBaseUrl.trim();
    const shouldAutoFillJev =
      nextEnabled &&
      (!curJev ||
        /^https?:\/\/(?:ryan-a1|(?:127\.0\.0\.1|localhost):8010)\b/i.test(curJev));
    onChange({
      ...configData,
      jevEnabled: nextEnabled,
      jevBaseUrl: shouldAutoFillJev && inferredJevUrl ? inferredJevUrl : configData.jevBaseUrl,
      jevMode: nextEnabled
        ? configData.jevMode === "shadow"
          ? "shadow"
          : "active"
        : "off",
    });
  };

  const handleTest = async () => {
    setTestingJev(true);
    setJevHealth(null);
    try {
      const res = await onTestJev();
      setJevHealth(res);
    } finally {
      setTestingJev(false);
    }
  };

  const handleSaveClick = async () => {
    if (!canSave) return;
    setSaving(true);
    try {
      await onSave();
    } finally {
      setSaving(false);
    }
  };

  const handlePkceClick = async () => {
    setConnectingPkce(true);
    try {
      await onConnectOpenRouter();
    } finally {
      setConnectingPkce(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="config-modal-title"
      className="fixed inset-0 z-50 bg-black/75 flex justify-end animate-dojo-fade-in"
      onClick={onClose}
    >
      <div
        className="w-full max-w-[540px] h-full bg-[#0b0f18] border-l border-white/[0.08] shadow-2xl flex flex-col animate-dojo-slide-right"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Pinned Drawer Header (matches TraceDrawer) */}
        <div className="h-14 px-5 border-b border-white/[0.07] flex items-center justify-between gap-4 shrink-0">
          <div className="flex items-center gap-2.5">
            <Settings className="w-4 h-4 text-katana" />
            <h3 id="config-modal-title" className="text-sm font-semibold text-slate-100">
              Provider Settings
            </h3>
            {isCloud && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-katana/15 text-katana border border-katana/30">
                Cloud
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-100 flex items-center justify-center transition-colors"
            title="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Scrollable Drawer Body */}
        <div className="flex-1 overflow-y-auto px-5 py-5 space-y-5">

        {/* Cloud Mode Segmented Toggle: Included Free Tier vs Bring Your Own Key */}
        {isCloud && (
          <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-obsidian border border-white/[0.08] text-xs">
            <button
              type="button"
              onClick={() => onChange({ ...configData, credentialMode: "free_tier" })}
              className={`py-2 px-3 rounded-lg font-medium flex items-center justify-center gap-1.5 transition-colors ${
                configData.credentialMode === "free_tier"
                  ? "bg-white/[0.1] text-white shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Sparkles className="w-3.5 h-3.5 text-torii" />
              <span>Free Tier (Included)</span>
            </button>
            <button
              type="button"
              onClick={() => onChange({ ...configData, credentialMode: "byok" })}
              className={`py-2 px-3 rounded-lg font-medium flex items-center justify-center gap-1.5 transition-colors ${
                configData.credentialMode === "byok"
                  ? "bg-white/[0.1] text-white shadow-sm"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Key className="w-3.5 h-3.5 text-katana" />
              <span>Bring Your Own Key</span>
            </button>
          </div>
        )}

        {pkceNotice && (
          <div className="px-3 py-2 rounded-xl bg-bamboo/10 border border-bamboo/30 text-xs text-bamboo flex items-center gap-2 animate-dojo-fade-in">
            <Check className="w-3.5 h-3.5 shrink-0" />
            <span>{pkceNotice}</span>
          </div>
        )}

        {/* Primary LLM Provider Section */}
        {isCloud && configData.credentialMode === "free_tier" ? (
          <div className="p-3.5 rounded-xl bg-obsidian/70 border border-white/[0.08] space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-medium text-slate-100">Included Free Tier</span>
              <span className="text-[11px] font-mono text-bamboo">Ready</span>
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Start sparring immediately with no API key required. The included free tier provides{" "}
              <span className="font-mono text-slate-200">
                {capabilities.free_tier_turns_per_hour} turns/hr
              </span>{" "}
              and{" "}
              <span className="font-mono text-slate-200">
                {capabilities.free_tier_sessions_per_hour} sessions/hr
              </span>{" "}
              per IP.
            </p>
            <p className="text-[11px] text-slate-500 flex items-center gap-1.5 pt-1">
              <Terminal className="w-3 h-3 shrink-0" />
              <span>
                Want local Ollama or offline keys? Run{" "}
                <code className="font-mono text-slate-300">uvx designdojo serve</code> locally.
              </span>
            </p>
          </div>
        ) : (
          <div className="space-y-3.5 text-xs">
            {isCloudByok && capabilities.openrouter_oauth && (
              <button
                type="button"
                disabled={connectingPkce}
                onClick={handlePkceClick}
                className="w-full py-2.5 px-3.5 rounded-xl bg-katana/10 hover:bg-katana/15 border border-katana/30 text-katana font-medium flex items-center justify-center gap-2 transition-colors"
              >
                {connectingPkce ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <ExternalLink className="w-3.5 h-3.5" />
                )}
                <span>Connect with OpenRouter (Budget-Capped)</span>
              </button>
            )}

            <div>
              <label className="block text-slate-400 mb-1.5">LLM Provider</label>
              <div className="relative">
                <select
                  value={
                    !capabilities.ollama_supported && configData.provider === "ollama"
                      ? "openrouter"
                      : configData.provider
                  }
                  onChange={(e) => {
                    const prov = e.target.value;
                    const def = providerDefaults[prov];
                    onChange({
                      ...configData,
                      provider: prov,
                      baseUrl: def?.base_url ?? configData.baseUrl,
                      model: def?.model ?? configData.model,
                    });
                  }}
                  className="w-full appearance-none bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl pl-3 pr-9 py-2.5 text-slate-100 focus:outline-none transition-colors"
                >
                  <option value="openrouter">OpenRouter</option>
                  <option value="openai">
                    {isCloud ? "OpenAI / Compatible" : "OpenAI / Self-Hosted (VPN · llama.cpp · vLLM)"}
                  </option>
                  <option value="anthropic">Anthropic</option>
                  <option value="gemini">Google Gemini</option>
                  <option value="groq">Groq</option>
                  {capabilities.ollama_supported && <option value="ollama">Ollama (Local)</option>}
                </select>
                <ChevronDown className="w-4 h-4 text-slate-400 pointer-events-none absolute right-3 top-1/2 -translate-y-1/2" />
              </div>
              {isLocalOrVpnUrl && (
                <p className="text-[11px] text-bamboo/90 mt-1.5 flex items-center gap-1.5">
                  <Network className="w-3 h-3 shrink-0" />
                  <span>
                    Private / VPN self-hosted endpoint detected — treated as local (API key optional).
                  </span>
                </p>
              )}
              {!capabilities.ollama_supported && (
                <p className="text-[11px] text-slate-500 mt-1.5 flex items-center gap-1.5">
                  <Terminal className="w-3 h-3 shrink-0" />
                  <span>
                    Want to use local Ollama or keep keys offline? Run{" "}
                    <code className="font-mono text-slate-300">uvx designdojo serve</code> locally.
                  </span>
                </p>
              )}
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-slate-400">
                  API Key{" "}
                  {!isCloud &&
                    (configData.provider === "ollama" || isLocalOrVpnUrl) &&
                    "(Optional — Local / VPN)"}
                  {isCloudByok && " *"}
                </label>
                {hasStoredTabKey && (
                  <button
                    type="button"
                    onClick={onClearKeys}
                    className="text-[11px] text-rose-300 hover:text-rose-200 flex items-center gap-1 transition-colors"
                  >
                    <Trash2 className="w-3 h-3" />
                    <span>Clear Key</span>
                  </button>
                )}
              </div>
              <div className="relative">
                <input
                  type="password"
                  value={configData.apiKey}
                  onChange={(e) => onChange({ ...configData, apiKey: e.target.value })}
                  placeholder={
                    !isCloud && configData.maskedKey
                      ? `Saved: ${configData.maskedKey}`
                      : "sk-..."
                  }
                  className={`w-full bg-obsidian border rounded-xl pl-3 pr-9 py-2.5 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors ${
                    missingCloudLlmKey
                      ? "border-kumite/60 focus:border-kumite"
                      : "border-white/[0.1] focus:border-katana/60"
                  }`}
                />
                <Key className="w-3.5 h-3.5 text-slate-500 absolute right-3 top-1/2 -translate-y-1/2" />
              </div>
            </div>

            <div className="space-y-3">
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-slate-400">Model</label>
                  <button
                    type="button"
                    disabled={modelsLoading}
                    onClick={() => void syncModels()}
                    className="text-[11px] text-katana hover:text-sky-300 disabled:text-slate-500 flex items-center gap-1 transition-colors"
                    title="Fetch available model IDs from server"
                  >
                    <RefreshCw className={`w-3 h-3 ${modelsLoading ? "animate-spin" : ""}`} />
                    <span>{modelsLoading ? "Syncing..." : "Sync models"}</span>
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={configData.model}
                    onChange={(e) => onChange({ ...configData, model: e.target.value })}
                    placeholder="openai/gpt-4o-mini"
                    className="flex-1 min-w-0 bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl px-3 py-2.5 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors"
                  />
                  <button
                    type="button"
                    disabled={!canSaveCurrentModel}
                    onClick={handleAddCustomModel}
                    title={
                      canSaveCurrentModel
                        ? `Save "${trimmedModel}" to quick model list`
                        : "Already in saved models"
                    }
                    className="h-[42px] px-3 rounded-xl bg-white/[0.04] hover:bg-white/[0.09] disabled:opacity-35 border border-white/[0.1] text-slate-200 flex items-center gap-1 shrink-0 transition-colors"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Add</span>
                  </button>
                </div>

                {/* Saved Custom Models */}
                {savedCustomModels.length > 0 && (
                  <div className="mt-2.5 space-y-1.5">
                    <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 block">
                      Saved Models
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {savedCustomModels.map((mid) => {
                        const active =
                          trimmedModel.toLowerCase() === mid.toLowerCase();
                        return (
                          <div
                            key={mid}
                            className={`inline-flex items-center rounded-lg border text-[11px] font-mono transition-colors ${
                              active
                                ? "bg-torii/15 border-torii/45 text-white"
                                : "bg-obsidian/80 border-white/[0.08] text-slate-300 hover:border-white/[0.18]"
                            }`}
                          >
                            <button
                              type="button"
                              onClick={() => onChange({ ...configData, model: mid })}
                              className="px-2.5 py-1 text-left"
                            >
                              {mid}
                            </button>
                            <button
                              type="button"
                              onClick={() => handleRemoveCustomModel(mid)}
                              aria-label={`Remove ${mid}`}
                              className="pr-1.5 pl-0.5 py-1 text-slate-500 hover:text-rose-300 transition-colors"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Server-Discovered Models */}
                {serverModels.length > 0 && (
                  <div className="mt-2.5 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500">
                        Available on Server ({serverModels.length})
                      </span>
                    </div>

                    {serverModels.length <= 16 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {serverModels.map((m) => {
                          const active =
                            trimmedModel.toLowerCase() === m.id.toLowerCase();
                          const isLoaded = m.status.toLowerCase() === "loaded";
                          return (
                            <button
                              key={m.id}
                              type="button"
                              onClick={() => onChange({ ...configData, model: m.id })}
                              title={
                                [
                                  m.id,
                                  m.status ? `status: ${m.status}` : "",
                                  m.context_length
                                    ? `ctx: ${Math.round(m.context_length / 1024)}k`
                                    : "",
                                ]
                                  .filter(Boolean)
                                  .join(" · ")
                              }
                              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] font-mono transition-colors ${
                                active
                                  ? "bg-torii/15 border-torii/45 text-white"
                                  : "bg-obsidian/80 border-white/[0.08] text-slate-300 hover:border-white/[0.18]"
                              }`}
                            >
                              {m.status && (
                                <span
                                  className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                                    isLoaded ? "bg-bamboo" : "bg-slate-600"
                                  }`}
                                />
                              )}
                              <span>{m.id}</span>
                            </button>
                          );
                        })}
                      </div>
                    ) : (
                      <div className="space-y-1.5">
                        <div className="relative">
                          <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                          <input
                            type="text"
                            value={modelFilter}
                            onChange={(e) => setModelFilter(e.target.value)}
                            placeholder={`Filter ${serverModels.length} server models...`}
                            className="w-full bg-obsidian border border-white/[0.08] focus:border-katana/50 rounded-xl pl-8 pr-3 py-1.5 text-[11px] text-slate-200 placeholder-slate-500 font-mono focus:outline-none"
                          />
                        </div>
                        <div className="relative">
                          <select
                            value={
                              filteredServerModels.some(
                                (m) => m.id.toLowerCase() === trimmedModel.toLowerCase()
                              )
                                ? serverModels.find(
                                    (m) => m.id.toLowerCase() === trimmedModel.toLowerCase()
                                  )?.id || ""
                                : ""
                            }
                            onChange={(e) => {
                              if (e.target.value) {
                                onChange({ ...configData, model: e.target.value });
                              }
                            }}
                            className="w-full appearance-none bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-xl pl-3 pr-9 py-2 text-slate-100 font-mono text-[11px] focus:outline-none"
                          >
                            <option value="">
                              Choose a model ID ({filteredServerModels.length})...
                            </option>
                            {filteredServerModels.slice(0, 120).map((m) => (
                              <option key={m.id} value={m.id}>
                                {m.id}
                              </option>
                            ))}
                          </select>
                          <ChevronDown className="w-3.5 h-3.5 text-slate-400 pointer-events-none absolute right-3 top-1/2 -translate-y-1/2" />
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {!modelsLoading && modelsHint && serverModels.length === 0 && (
                  <p className="mt-1.5 text-[11px] text-slate-500">{modelsHint}</p>
                )}
              </div>

              <div>
                <label className="block text-slate-400 mb-1.5">Base URL</label>
                <input
                  type="text"
                  value={configData.baseUrl}
                  onChange={(e) => onChange({ ...configData, baseUrl: e.target.value })}
                  placeholder="https://openrouter.ai/api/v1"
                  className={`w-full bg-obsidian border rounded-xl px-3 py-2.5 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors ${
                    invalidCloudLlmUrl
                      ? "border-kumite/60 focus:border-kumite"
                      : "border-white/[0.1] focus:border-katana/60"
                  }`}
                />
              </div>
            </div>

            {/* Collapsible Per-Task Model Routing */}
            <div className="p-3.5 rounded-xl bg-obsidian/70 border border-white/[0.08] space-y-3">
              <button
                type="button"
                onClick={() => setTaskModelsExpanded((prev) => !prev)}
                className="w-full flex items-center justify-between gap-2 text-left"
              >
                <div className="flex items-center gap-1.5 min-w-0">
                  {taskModelsExpanded ? (
                    <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                  ) : (
                    <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                  )}
                  <Sparkles className="w-3.5 h-3.5 text-katana shrink-0" />
                  <span className="font-medium text-slate-200 truncate">
                    Advanced: Per-Task Models
                  </span>
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-mono border shrink-0 ${
                    activeTaskOverrideCount > 0
                      ? "bg-katana/15 text-katana border-katana/30"
                      : "bg-white/[0.04] text-slate-400 border-white/[0.08]"
                  }`}
                >
                  {activeTaskOverrideCount > 0
                    ? `${activeTaskOverrideCount} custom`
                    : "Using main model"}
                </span>
              </button>

              {taskModelsExpanded && (
                <div className="space-y-3 pt-1 animate-dojo-fade-up">
                  <p className="text-[11px] text-slate-400 leading-relaxed">
                    Optional. Pair a stronger reasoning model for analysis with a faster model for
                    spoken replies. Leave blank to use your main model above.
                  </p>

                  {TASK_ROLE_META.map(({ role, title, description, placeholder }) => {
                    const ovr: TaskModelOverrideState =
                      configData.taskModels?.[role] || createEmptyTaskModelOverride();
                    const isCustom = Boolean(
                      ovr.model.trim() ||
                        ovr.baseUrl.trim() ||
                        ovr.provider.trim() ||
                        ovr.apiKey.trim() ||
                        ovr.hasKey
                    );
                    const hasDedicatedEndpoint = Boolean(
                      ovr.baseUrl.trim() && ovr.baseUrl.trim() !== configData.baseUrl.trim()
                    ) || Boolean(ovr.provider.trim() && ovr.provider.trim() !== configData.provider);
                    const endpointOpen =
                      taskEndpointExpanded[role] ||
                      Boolean(ovr.provider.trim() || ovr.baseUrl.trim() || ovr.apiKey.trim() || ovr.hasKey);

                    const taskDiscovered = taskServerModels[role];
                    const effectiveServerModels =
                      taskDiscovered !== undefined
                        ? taskDiscovered
                        : hasDedicatedEndpoint
                          ? []
                          : serverModels;
                    const taskProvKey = ovr.provider.trim() || activeProviderKey;
                    const taskCustomSaved = customModelsByProvider[taskProvKey] || [];
                    const quickModelOptions = Array.from(
                      new Set([
                        ...taskCustomSaved,
                        ...effectiveServerModels.map((m) => m.id),
                      ])
                    );
                    const tLoading = Boolean(taskModelsLoading[role]);
                    const tHint = taskModelsHint[role];
                    const selectedTaskModel =
                      quickModelOptions.find(
                        (mid) => mid.toLowerCase() === ovr.model.trim().toLowerCase()
                      ) || "";

                    const patchTask = (patch: Partial<TaskModelOverrideState>) => {
                      onChange({
                        ...configData,
                        taskModels: {
                          ...configData.taskModels,
                          [role]: { ...ovr, ...patch },
                        },
                      });
                    };

                    return (
                      <div
                        key={role}
                        className="p-3 rounded-xl bg-tatami/70 border border-white/[0.07] space-y-2"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="font-medium text-slate-100 text-xs">{title}</div>
                            <p className="text-[11px] text-slate-400 mt-0.5 leading-snug">
                              {description}
                            </p>
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <button
                              type="button"
                              disabled={tLoading}
                              onClick={() => void syncTaskModels(role)}
                              title="Fetch available models for this task endpoint"
                              className="text-[10px] text-katana hover:text-sky-300 disabled:text-slate-500 flex items-center gap-1 transition-colors"
                            >
                              <RefreshCw className={`w-3 h-3 ${tLoading ? "animate-spin" : ""}`} />
                              <span>{tLoading ? "Syncing..." : "Sync"}</span>
                            </button>
                            {isCustom && (
                              <button
                                type="button"
                                onClick={() =>
                                  patchTask({
                                    provider: "",
                                    model: "",
                                    baseUrl: "",
                                    apiKey: "",
                                    hasKey: false,
                                    maskedKey: "",
                                    clearApiKey: true,
                                  })
                                }
                                className="text-[10px] font-mono text-slate-400 hover:text-rose-300 transition-colors"
                              >
                                Reset
                              </button>
                            )}
                          </div>
                        </div>

                        <div className="space-y-1.5">
                          <input
                            type="text"
                            value={ovr.model}
                            onChange={(e) => patchTask({ model: e.target.value })}
                            placeholder={placeholder}
                            className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-lg px-2.5 py-2 text-[11px] text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors"
                          />

                          {quickModelOptions.length > 0 && quickModelOptions.length <= 12 ? (
                            <div className="flex flex-wrap gap-1.5">
                              {quickModelOptions.map((mid) => {
                                const active =
                                  ovr.model.trim().toLowerCase() === mid.toLowerCase();
                                return (
                                  <button
                                    key={mid}
                                    type="button"
                                    onClick={() => patchTask({ model: active ? "" : mid })}
                                    className={`px-2 py-1 rounded-md border text-[10px] font-mono transition-colors ${
                                      active
                                        ? "bg-torii/15 border-torii/45 text-white"
                                        : "bg-obsidian/80 border-white/[0.08] text-slate-300 hover:border-white/[0.2]"
                                    }`}
                                  >
                                    {mid}
                                  </button>
                                );
                              })}
                            </div>
                          ) : quickModelOptions.length > 12 ? (
                            <div className="relative">
                              <select
                                value={selectedTaskModel}
                                onChange={(e) => patchTask({ model: e.target.value })}
                                aria-label={`Pick ${title} model from server or saved list`}
                                className="w-full appearance-none bg-obsidian/70 border border-white/[0.08] focus:border-katana/50 rounded-lg pl-2.5 pr-8 py-1.5 text-[11px] text-slate-200 font-mono focus:outline-none"
                              >
                                <option value="">
                                  Same as main model ({quickModelOptions.length} available)...
                                </option>
                                {quickModelOptions.slice(0, 120).map((mid) => (
                                  <option key={mid} value={mid}>
                                    {mid}
                                  </option>
                                ))}
                              </select>
                              <ChevronDown className="w-3 h-3 text-slate-400 pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2" />
                            </div>
                          ) : null}

                          {!tLoading && tHint && (
                            <p className="text-[10px] text-slate-500">{tHint}</p>
                          )}
                        </div>

                        <div className="flex items-center justify-between pt-0.5">
                          <button
                            type="button"
                            onClick={() =>
                              setTaskEndpointExpanded((prev) => ({
                                ...prev,
                                [role]: !prev[role],
                              }))
                            }
                            className="text-[11px] text-katana hover:text-sky-300 transition-colors"
                          >
                            {endpointOpen
                              ? "Hide custom server / key"
                              : "Use a different server or API key?"}
                          </button>
                        </div>

                        {endpointOpen && (
                          <div className="grid grid-cols-1 gap-2 pt-1.5 border-t border-white/[0.06]">
                            <div className="grid grid-cols-2 gap-2">
                              <div>
                                <label className="block text-[10px] text-slate-400 mb-1">
                                  Provider (Optional)
                                </label>
                                <div className="relative">
                                  <select
                                    value={ovr.provider}
                                    onChange={(e) => {
                                      const prov = e.target.value;
                                      const defUrl = prov ? providerDefaults[prov]?.base_url || "" : "";
                                      patchTask({
                                        provider: prov,
                                        baseUrl: prov ? ovr.baseUrl || defUrl : ovr.baseUrl,
                                      });
                                    }}
                                    className="w-full appearance-none bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-lg pl-2.5 pr-7 py-1.5 text-[11px] text-slate-100 focus:outline-none"
                                  >
                                    <option value="">Same as main</option>
                                    <option value="openrouter">OpenRouter</option>
                                    <option value="openai">OpenAI / Compatible</option>
                                    <option value="anthropic">Anthropic</option>
                                    <option value="gemini">Google Gemini</option>
                                    <option value="groq">Groq</option>
                                    {capabilities.ollama_supported && (
                                      <option value="ollama">Ollama (Local)</option>
                                    )}
                                  </select>
                                  <ChevronDown className="w-3 h-3 text-slate-400 pointer-events-none absolute right-2 top-1/2 -translate-y-1/2" />
                                </div>
                              </div>

                              <div>
                                <label className="block text-[10px] text-slate-400 mb-1">
                                  API Key (Optional)
                                </label>
                                <input
                                  type="password"
                                  value={ovr.apiKey}
                                  onChange={(e) =>
                                    patchTask({ apiKey: e.target.value, clearApiKey: false })
                                  }
                                  placeholder={
                                    !isCloud && ovr.maskedKey
                                      ? `Saved: ${ovr.maskedKey}`
                                      : "Same as main key"
                                  }
                                  className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-lg px-2.5 py-1.5 text-[11px] text-slate-100 placeholder-slate-500 font-mono focus:outline-none"
                                />
                              </div>
                            </div>

                            <div>
                              <label className="block text-[10px] text-slate-400 mb-1">
                                Base URL (Optional)
                              </label>
                              <input
                                type="text"
                                value={ovr.baseUrl}
                                onChange={(e) => patchTask({ baseUrl: e.target.value })}
                                placeholder="Same as main Base URL"
                                className="w-full bg-obsidian border border-white/[0.1] focus:border-katana/60 rounded-lg px-2.5 py-1.5 text-[11px] text-slate-100 placeholder-slate-500 font-mono focus:outline-none"
                              />
                            </div>
                          </div>
                        )}

                        {taskValidationErrors[role] && (
                          <p className="text-[11px] text-rose-300/90 flex items-center gap-1.5">
                            <AlertCircle className="w-3 h-3 shrink-0" />
                            <span>{taskValidationErrors[role]}</span>
                          </p>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {isCloudByok && (
              <div className="px-3 py-2 rounded-xl bg-white/[0.03] border border-white/[0.07] text-[11px] text-slate-400 flex items-start gap-2">
                <Lock className="w-3.5 h-3.5 text-bamboo shrink-0 mt-0.5" />
                <span>
                  Stored only in this browser tab (<code className="font-mono">sessionStorage</code>
                  ). Sent over HTTPS per turn; never saved on our server or logs.
                </span>
              </div>
            )}

            {/* Self-Hosted Non-Thinking Toggle */}
            {showNonThinkingControl && (
              <div className="p-3.5 rounded-xl bg-obsidian/70 border border-white/[0.08] flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <Zap
                      className={`w-3.5 h-3.5 ${
                        configData.llmDisableThinking ? "text-bamboo" : "text-slate-500"
                      }`}
                    />
                    <span className="font-medium text-slate-200">
                      Non-Thinking Mode (Self-Hosted)
                    </span>
                  </div>
                  <p className="text-[10px] text-slate-400 mt-0.5">
                    Sends <code className="font-mono">enable_thinking=False</code> for Qwen3,
                    Granite &amp; Gemma-4.
                  </p>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={configData.llmDisableThinking}
                  aria-label="Toggle Non-Thinking optimization"
                  onClick={() =>
                    onChange({
                      ...configData,
                      llmDisableThinking: !configData.llmDisableThinking,
                    })
                  }
                  className={`relative w-10 h-6 rounded-full transition-colors duration-200 shrink-0 focus:outline-none ${
                    configData.llmDisableThinking ? "bg-bamboo" : "bg-white/[0.12]"
                  }`}
                >
                  <span
                    className={`block w-4 h-4 rounded-full bg-white shadow transition-transform duration-200 ${
                      configData.llmDisableThinking ? "translate-x-5" : "translate-x-1"
                    }`}
                  />
                </button>
              </div>
            )}
          </div>
        )}

        {/* Local / VPN Managed SSH Tunnel Section (Hidden in Cloud Mode) */}
        {capabilities.ssh_tunnel_supported && (
          <div className="pt-4 border-t border-white/[0.08] space-y-3 text-xs">
            <button
              type="button"
              onClick={() => setSshExpanded((prev) => !prev)}
              className="w-full flex items-center justify-between text-left group"
            >
              <div className="flex items-center gap-1.5 min-w-0">
                {sshExpanded ? (
                  <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
                ) : (
                  <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
                )}
                <Terminal className="w-3.5 h-3.5 text-katana" />
                <span className="font-medium text-slate-100">Remote VM SSH Tunnel</span>
                <span className="text-[10px] font-mono text-slate-500">Local / VPN</span>
              </div>
              {sshStatus?.connected && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-bamboo/15 text-bamboo border border-bamboo/30">
                  :{sshStatus.local_port} live
                </span>
              )}
            </button>

            {sshExpanded && (
              <div className="space-y-3 p-3.5 rounded-xl bg-obsidian/70 border border-white/[0.08] animate-dojo-fade-up">
                <p className="text-[11px] text-slate-400 leading-relaxed">
                  Forward a remote VM&apos;s LLM or OpenJev port to{" "}
                  <code className="font-mono text-slate-200">127.0.0.1</code> over SSH. Reads{" "}
                  <code className="font-mono text-slate-300">~/.ssh/config</code> aliases (e.g.{" "}
                  <code className="font-mono text-slate-300">counting-server</code>).
                </p>

                <div>
                  <label className="block text-slate-400 mb-1.5">SSH Host or Alias *</label>
                  <input
                    type="text"
                    list="ssh-config-hosts"
                    value={sshHost}
                    onChange={(e) => {
                      setSshError(null);
                      setSshHost(e.target.value);
                    }}
                    placeholder="counting-server or counting@192.168.20.166"
                    className="w-full bg-tatami border border-white/[0.1] focus:border-katana/60 rounded-xl px-3 py-2 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors"
                  />
                  {sshStatus && sshStatus.config_hosts.length > 0 && (
                    <datalist id="ssh-config-hosts">
                      {sshStatus.config_hosts.map((h) => (
                        <option key={h} value={h} />
                      ))}
                    </datalist>
                  )}
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <label className="block text-slate-400 text-[11px] mb-1">Local Port</label>
                    <input
                      type="number"
                      min={1}
                      max={65535}
                      value={sshLocalPort}
                      onChange={(e) => setSshLocalPort(e.target.value)}
                      className="w-full bg-tatami border border-white/[0.1] focus:border-katana/60 rounded-lg px-2.5 py-1.5 text-slate-100 font-mono focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-slate-400 text-[11px] mb-1">Remote Host</label>
                    <input
                      type="text"
                      value={sshRemoteHost}
                      onChange={(e) => setSshRemoteHost(e.target.value)}
                      className="w-full bg-tatami border border-white/[0.1] focus:border-katana/60 rounded-lg px-2.5 py-1.5 text-slate-100 font-mono focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-slate-400 text-[11px] mb-1">Remote Port</label>
                    <input
                      type="number"
                      min={1}
                      max={65535}
                      value={sshRemotePort}
                      onChange={(e) => setSshRemotePort(e.target.value)}
                      className="w-full bg-tatami border border-white/[0.1] focus:border-katana/60 rounded-lg px-2.5 py-1.5 text-slate-100 font-mono focus:outline-none"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-slate-400 text-[11px] mb-1">
                    Identity File (Optional if set in ~/.ssh/config)
                  </label>
                  <input
                    type="text"
                    value={sshIdentityFile}
                    onChange={(e) => setSshIdentityFile(e.target.value)}
                    placeholder="~/.ssh/id_ed25519_cus"
                    className="w-full bg-tatami border border-white/[0.1] focus:border-katana/60 rounded-xl px-3 py-1.5 text-slate-100 placeholder-slate-500 font-mono focus:outline-none"
                  />
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={sshBusy || !sshHost.trim() || sshStatus?.ssh_available === false}
                    onClick={async () => {
                      setSshBusy(true);
                      setSshError(null);
                      try {
                        const res = await onConnectSsh({
                          host: sshHost.trim(),
                          local_port: Number(sshLocalPort) || 8080,
                          remote_host: sshRemoteHost.trim() || "127.0.0.1",
                          remote_port: Number(sshRemotePort) || 8080,
                          identity_file: sshIdentityFile.trim() || undefined,
                        });
                        if (!res.connected && res.error) {
                          setSshError(res.error);
                        }
                      } catch (err) {
                        setSshError(err instanceof Error ? err.message : "SSH tunnel failed.");
                      } finally {
                        setSshBusy(false);
                      }
                    }}
                    className="h-8 px-3 rounded-lg bg-katana/15 hover:bg-katana/25 border border-katana/30 text-katana disabled:opacity-40 font-medium flex items-center gap-1.5 transition-colors"
                  >
                    {sshBusy && <Loader2 className="w-3 h-3 animate-spin" />}
                    <span>{sshStatus?.connected ? "Reconnect" : "Connect Tunnel"}</span>
                  </button>

                  {sshStatus?.connected && (
                    <button
                      type="button"
                      disabled={sshBusy}
                      onClick={async () => {
                        setSshBusy(true);
                        setSshError(null);
                        try {
                          await onDisconnectSsh();
                        } finally {
                          setSshBusy(false);
                        }
                      }}
                      className="h-8 px-3 rounded-lg bg-white/[0.05] hover:bg-white/[0.1] border border-white/[0.08] text-slate-300 transition-colors"
                    >
                      Disconnect
                    </button>
                  )}
                </div>

                {sshStatus?.connected && sshStatus.local_base_url && (
                  <div className="p-2.5 rounded-lg bg-bamboo/10 border border-bamboo/30 space-y-2 text-[11px]">
                    <div className="font-mono text-bamboo">
                      127.0.0.1:{sshStatus.local_port} → {sshStatus.host} ({sshStatus.remote_host}:
                      {sshStatus.remote_port})
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        onClick={() =>
                          onChange({
                            ...configData,
                            provider: "openai",
                            baseUrl: sshStatus.local_base_url,
                          })
                        }
                        className="px-2 py-1 rounded-md bg-white/10 hover:bg-white/15 text-slate-100 font-mono transition-colors"
                      >
                        Use for LLM ({sshStatus.local_base_url})
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          onChange({
                            ...configData,
                            jevEnabled: true,
                            jevMode: configData.jevMode === "shadow" ? "shadow" : "active",
                            jevBaseUrl: sshStatus.local_origin_url,
                          })
                        }
                        className="px-2 py-1 rounded-md bg-white/10 hover:bg-white/15 text-slate-100 font-mono transition-colors"
                      >
                        Use for OpenJev ({sshStatus.local_origin_url})
                      </button>
                    </div>
                  </div>
                )}

                {sshError && (
                  <p className="text-[11px] text-rose-300/90 flex items-center gap-1.5">
                    <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                    <span>{sshError}</span>
                  </p>
                )}
              </div>
            )}
          </div>
        )}

        {/* Dynamic OpenJev NLI Verifier Section */}
        <div className="pt-4 border-t border-white/[0.08] space-y-3.5 text-xs">
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <ShieldCheck
                  className={`w-3.5 h-3.5 ${
                    configData.jevEnabled ? "text-bamboo" : "text-slate-500"
                  }`}
                />
                <span className="font-medium text-slate-100">OpenJev Decision Verifier</span>
              </div>
              <p className="text-[11px] text-slate-400 mt-0.5">
                {configData.jevEnabled
                  ? "OpenJev joins routing and high-stakes stage gates."
                  : "Off — using primary LLM for routing and stage decisions."}
              </p>
            </div>

            <button
              type="button"
              role="switch"
              aria-checked={configData.jevEnabled}
              aria-label="Toggle OpenJev mode"
              onClick={handleToggleJev}
              className={`relative w-10 h-6 rounded-full transition-colors duration-200 shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-katana/60 ${
                configData.jevEnabled ? "bg-bamboo" : "bg-white/[0.12]"
              }`}
            >
              <span
                className={`block w-4 h-4 rounded-full bg-white shadow transition-transform duration-200 ${
                  configData.jevEnabled ? "translate-x-5" : "translate-x-1"
                }`}
              />
            </button>
          </div>

          {configData.jevEnabled && (
            <div className="space-y-3 p-3.5 rounded-xl bg-obsidian/70 border border-white/[0.08] animate-dojo-fade-up">
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-slate-400">
                    OpenJev Endpoint URL {isCloud ? "(HTTPS) *" : "*"}
                  </label>
                  <button
                    type="button"
                    disabled={testingJev || missingJevUrl}
                    onClick={handleTest}
                    className="text-[11px] text-katana hover:text-sky-300 disabled:text-slate-600 flex items-center gap-1 transition-colors"
                  >
                    {testingJev && <Loader2 className="w-3 h-3 animate-spin" />}
                    <span>{testingJev ? "Checking..." : "Test"}</span>
                  </button>
                </div>
                <input
                  type="text"
                  value={configData.jevBaseUrl}
                  onChange={(e) => {
                    setJevHealth(null);
                    onChange({ ...configData, jevBaseUrl: e.target.value });
                  }}
                  placeholder={isCloud ? "https://openjev.yourdomain.com" : inferredJevUrl}
                  className={`w-full bg-tatami border rounded-xl px-3 py-2 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors ${
                    missingJevUrl
                      ? "border-kumite/60 focus:border-kumite"
                      : "border-white/[0.1] focus:border-katana/60"
                  }`}
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1.5">
                  OpenJev API Key / Token{" "}
                  {isLocalOrVpnJevUrl ? "(Optional — Local / VPN)" : "*"}
                </label>
                <div className="relative">
                  <input
                    type="password"
                    value={configData.jevApiKey}
                    onChange={(e) => onChange({ ...configData, jevApiKey: e.target.value })}
                    placeholder={
                      !isCloud && configData.jevMaskedKey
                        ? `Saved: ${configData.jevMaskedKey}`
                        : "Enter OpenJev access token"
                    }
                    className={`w-full bg-tatami border rounded-xl pl-3 pr-9 py-2 text-slate-100 placeholder-slate-500 font-mono focus:outline-none transition-colors ${
                      missingJevKey
                        ? "border-kumite/60 focus:border-kumite"
                        : "border-white/[0.1] focus:border-katana/60"
                    }`}
                  />
                  <Key className="w-3.5 h-3.5 text-slate-500 absolute right-3 top-1/2 -translate-y-1/2" />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2.5 pt-0.5">
                <div>
                  <label className="block text-slate-500 text-[11px] mb-1">Mode</label>
                  <div className="grid grid-cols-2 gap-1 p-0.5 rounded-lg bg-tatami border border-white/[0.07]">
                    {(["active", "shadow"] as const).map((m) => (
                      <button
                        key={m}
                        type="button"
                        onClick={() => onChange({ ...configData, jevMode: m })}
                        className={`py-1 rounded-md text-[11px] capitalize transition-colors ${
                          configData.jevMode === m
                            ? "bg-white/10 text-white font-medium"
                            : "text-slate-400 hover:text-slate-200"
                        }`}
                      >
                        {m}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-slate-500 text-[11px] mb-1">Strategy</label>
                  <div className="grid grid-cols-2 gap-1 p-0.5 rounded-lg bg-tatami border border-white/[0.07]">
                    {(["selective", "always"] as const).map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => onChange({ ...configData, jevStrategy: s })}
                        className={`py-1 rounded-md text-[11px] capitalize transition-colors ${
                          configData.jevStrategy === s
                            ? "bg-white/10 text-white font-medium"
                            : "text-slate-400 hover:text-slate-200"
                        }`}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {jevHealth && (
                <div
                  className={`px-3 py-2 rounded-lg text-[11px] font-mono border animate-dojo-fade-in ${
                    jevHealth.ok
                      ? "bg-bamboo/10 border-bamboo/30 text-bamboo"
                      : "bg-kumite/10 border-kumite/30 text-rose-300"
                  }`}
                >
                  {jevHealth.ok
                    ? `Connected · ${jevHealth.device || "cpu"}${
                        jevHealth.rss_gib ? ` · ${jevHealth.rss_gib.toFixed(2)} GiB` : ""
                      } (${Math.round(jevHealth.duration_ms || 0)}ms)`
                    : jevHealth.error || "Unable to reach OpenJev host."}
                </div>
              )}

              {(missingJevUrl || missingJevKey) && (
                <p className="text-[11px] text-rose-300/90 flex items-center gap-1.5">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>
                    {missingJevUrl
                      ? isCloud
                        ? "Cloud mode requires a valid https:// OpenJev Endpoint URL."
                        : "Provide a valid http(s):// OpenJev Endpoint URL."
                      : "Provide an OpenJev API Key / Token to allow OpenJev to join."}
                  </span>
                </p>
              )}
            </div>
          )}
        </div>

          {errorMessage && (
            <div className="px-3 py-2 rounded-xl bg-kumite/10 border border-kumite/30 text-xs text-rose-200 flex items-center gap-2">
              <AlertCircle className="w-3.5 h-3.5 text-kumite shrink-0" />
              <span>{errorMessage}</span>
            </div>
          )}
        </div>

        {/* Pinned Drawer Footer */}
        <div className="px-5 py-3.5 border-t border-white/[0.07] bg-obsidian/90 flex items-center justify-between gap-3 shrink-0">
          <span className="text-[11px] font-mono text-slate-500 truncate">
            {isCloud ? "sessionStorage (tab only)" : "~/.designdojo/config.json"}
          </span>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onClose}
              className="h-9 px-3.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-slate-300 hover:text-white text-xs font-medium transition-colors"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={!canSave}
              onClick={handleSaveClick}
              className="h-9 px-4 rounded-xl bg-torii hover:bg-orange-500 disabled:bg-white/[0.06] disabled:text-slate-500 text-white text-xs font-semibold flex items-center gap-1.5 transition-colors"
            >
              {saved && <Check className="w-3.5 h-3.5" />}
              <span>
                {saving
                  ? "Saving..."
                  : saved
                    ? isCloud
                      ? "Applied"
                      : "Saved"
                    : isCloud
                      ? "Apply"
                      : "Save"}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
