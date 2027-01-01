"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  Award,
  Check,
  HelpCircle,
  PanelLeft,
  PanelRight,
  RotateCcw,
  Settings,
  ShieldAlert,
  Undo2,
} from "lucide-react";
import { AccountMenu } from "@/components/AccountMenu";
import { AttachmentLightbox } from "@/components/AttachmentLightbox";
import { AuthModal } from "@/components/AuthModal";
import { ChatAttachmentPreview } from "@/components/ChatAttachmentPreview";
import { ChatComposer } from "@/components/ChatComposer";
import { ConfigModal } from "@/components/ConfigModal";
import { ConversationSidebar } from "@/components/ConversationSidebar";
import { DojoLobby } from "@/components/DojoLobby";
import { MessageText } from "@/components/MessageText";
import { MessageActions } from "@/components/MessageActions";
import { QuotaExhaustedCard } from "@/components/QuotaExhaustedCard";
import { UsageMeter } from "@/components/UsageMeter";
import { ScorecardModal } from "@/components/ScorecardModal";
import { StageGuideStrip } from "@/components/StageGuideStrip";
import { TraceDrawer } from "@/components/TraceDrawer";
import { WaitingAnswerCard } from "@/components/WaitingAnswerCard";
import { WelcomeGuideModal } from "@/components/WelcomeGuideModal";
import { WorkspaceDrawer, type WorkspaceTab } from "@/components/WorkspaceDrawer";
import {
  AUTH_CHANGED_EVENT,
  clearAuthSession,
  claimGuestSessions,
  loadAuthSession,
  revokeAuthSession,
  saveAuthSession,
  type AuthMode,
  type AuthSession,
} from "@/lib/auth-session";
import {
  buildRequestAuthHeaders,
  clearByokSession,
  createEmptyTaskModelOverride,
  createEmptyTaskModels,
  exchangeOpenRouterPkceCode,
  loadByokSession,
  saveByokSession,
  startOpenRouterPkce,
  TASK_MODEL_ROLES,
} from "@/lib/byok-storage";
import {
  AGENTS,
  apiUrl,
  BELTS,
  FALLBACK_PROBLEMS,
  formatTimeNow,
  PANEL_AGENT_IDS,
  STAGES,
} from "@/lib/dojo-constants";
import {
  buildSessionAuthHeaders,
  loadGuestToken,
  rememberGuestToken,
} from "@/lib/session-auth";
import { canRequestAccountHistory } from "@/lib/history-access";
import {
  loadOnboardingSeen,
  loadStageGuideDismissed,
  saveOnboardingSeen,
  saveStageGuideDismissed,
} from "@/lib/onboarding";
import {
  forgetSessionId,
  loadKnownSessionIds,
  rememberSessionId,
} from "@/lib/session-storage";
import { readSseFrames, SSE_EVENTS } from "@/lib/sse";
import type {
  AgentId,
  AttachmentRef,
  ChatMessageItem,
  CoverageTopic,
  DeploymentCapabilities,
  ImageAttachment,
  InterviewSessionPayload,
  InterviewStatePayload,
  JevHealthResult,
  MessageSender,
  OutputGuardSummary,
  LlmErrorSummary,
  ProblemMeta,
  PreviewableImage,
  ProviderConfigState,
  ProviderModelsResult,
  DesignDoc,
  RequirementsSnapshot,
  ScorecardResult,
  SessionSummaryItem,
  SshTunnelConnectPayload,
  SshTunnelStatus,
  StageKey,
  TraceDetail,
  TraceStats,
  TraceSummary,
  TurnAction,
  TurnMetricsSummary,
  TurnResponsePayload,
  UsageSnapshot,
  WhiteboardGraph,
} from "@/lib/types";
import { readSuggestedReplies } from "@/lib/suggestions";
import { loadDiagnosticsEnabled, saveDiagnosticsEnabled } from "@/lib/diagnostics";

function estimateTokensFromText(text: string): number {
  const trimmed = text.trim();
  if (!trimmed) return 0;
  return Math.max(1, Math.round(trimmed.length / 4));
}

/**
 * Turns a composer preview data URL back into raw bytes for the upload route.
 * Used when the picked `File` is gone (e.g. restored or synthesized attachments).
 */
function dataUrlToBlob(dataUrl: string): Blob {
  const comma = dataUrl.indexOf(",");
  if (comma < 0) throw new Error("Unsupported image data URL.");
  const header = dataUrl.slice(0, comma);
  const payload = dataUrl.slice(comma + 1);
  const mediaType = /^data:([^;]+)/i.exec(header)?.[1] || "application/octet-stream";
  const isBase64 = /;base64$/i.test(header);
  if (!isBase64) {
    return new Blob([decodeURIComponent(payload)], { type: mediaType });
  }
  const binary = atob(payload);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new Blob([bytes], { type: mediaType });
}

const DEFAULT_CAPABILITIES: DeploymentCapabilities = {
  mode: "local",
  auth_enabled: false,
  config_persistence_allowed: true,
  ollama_supported: true,
  ssh_tunnel_supported: true,
  free_tier_available: true,
  openrouter_oauth: true,
  free_tier_turns_per_hour: 20,
  free_tier_sessions_per_hour: 5,
  free_tier_tokens_per_hour: 200000,
};

const EMPTY_REQUIREMENTS: RequirementsSnapshot = {
  functional: [],
  nonFunctional: [],
  scaleEstimates: [],
};

const EMPTY_GRAPH: WhiteboardGraph = { nodes: [], edges: [] };

const EMPTY_DESIGN_DOC: DesignDoc = {
  functional: [],
  non_functional: [],
  capacity: [],
  apis: [],
  data_model: [],
  tradeoffs: [],
  updated_at_turn: 0,
};

export default function DesignDojoApp() {
  const pathname = usePathname();
  const router = useRouter();
  const [view, setView] = useState<"lobby" | "arena">(
    pathname?.startsWith("/arena") ? "arena" : "lobby"
  );
  const [problems, setProblems] = useState<ProblemMeta[]>(FALLBACK_PROBLEMS);
  const [selectedProblem, setSelectedProblem] = useState<string>("url-shortener");
  const [selectedBelt, setSelectedBelt] = useState<string>("");

  // Active interview session state (strictly hydrated from backend — zero hardcoded spoilers)
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [stage, setStage] = useState<StageKey>("CLARIFYING");
  const [turnCount, setTurnCount] = useState<number>(0);
  const [activeSpeaker, setActiveSpeaker] = useState<AgentId>("analyst");
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [inputMessage, setInputMessage] = useState<string>("");
  const [pendingAttachment, setPendingAttachment] = useState<ImageAttachment | null>(null);
  const [lightboxImage, setLightboxImage] = useState<PreviewableImage | null>(null);
  const [queuedQuestions, setQueuedQuestions] = useState<string[]>([]);
  const [whiteboard, setWhiteboard] = useState<string>("");
  const [whiteboardGraph, setWhiteboardGraph] = useState<WhiteboardGraph>(EMPTY_GRAPH);
  const [componentsMentioned, setComponentsMentioned] = useState<string[]>([]);
  const [requirements, setRequirements] =
    useState<RequirementsSnapshot>(EMPTY_REQUIREMENTS);
  const [designDoc, setDesignDoc] = useState<DesignDoc>(EMPTY_DESIGN_DOC);
  const [coverage, setCoverage] = useState<Record<string, CoverageTopic>>({});
  const [coverageTopics, setCoverageTopics] = useState<string[]>([]);
  const [activeScenario, setActiveScenario] = useState<string | null>(null);
  const [demoStage, setDemoStage] = useState<string | null>(null);
  const [finalScorecard, setFinalScorecard] = useState<ScorecardResult | null>(null);
  const [needsProvisionalConfirm, setNeedsProvisionalConfirm] = useState<boolean>(false);
  const [latestMetrics, setLatestMetrics] = useState<TurnMetricsSummary | null>(null);
  const [suggestedReplies, setSuggestedReplies] = useState<string[]>([]);

  // UI chrome states
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [elapsedSeconds, setElapsedSeconds] = useState<number>(0);
  const [turnError, setTurnError] = useState<string | null>(null);
  const [agentStatusDetail, setAgentStatusDetail] = useState<string>("");
  const [isWorkspaceOpen, setIsWorkspaceOpen] = useState<boolean>(false);
  const [workspaceTab, setWorkspaceTab] = useState<WorkspaceTab>("doc");
  const [hasUnreadNotes, setHasUnreadNotes] = useState<boolean>(false);
  const [isScorecardOpen, setIsScorecardOpen] = useState<boolean>(false);
  const [isConfigOpen, setIsConfigOpen] = useState<boolean>(false);
  const [isTraceOpen, setIsTraceOpen] = useState<boolean>(false);
  const [isConversationsOpen, setIsConversationsOpen] = useState<boolean>(false);
  const [rewindTarget, setRewindTarget] = useState<ChatMessageItem | null>(null);
  const [isRewinding, setIsRewinding] = useState<boolean>(false);

  // Conversations history state
  const [conversations, setConversations] = useState<SessionSummaryItem[]>([]);
  const [usage, setUsage] = useState<UsageSnapshot | null>(null);
  const [isConversationsRefreshing, setIsConversationsRefreshing] = useState<boolean>(false);
  const [resumingSessionId, setResumingSessionId] = useState<string | null>(null);

  // Observability state
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [traceStats, setTraceStats] = useState<TraceStats | null>(null);
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const [selectedTraceDetail, setSelectedTraceDetail] = useState<TraceDetail | null>(null);
  const [isTraceLoading, setIsTraceLoading] = useState<boolean>(false);

  // BYOK config & deployment capabilities state
  const [capabilities, setCapabilities] = useState<DeploymentCapabilities>(DEFAULT_CAPABILITIES);
  // False until `/api/config/capabilities` answers: history must not be requested before then
  // because the default capabilities still claim `local`, which would make a cloud guest call
  // the account-only session list and eat a 403 (see #131).
  const capabilitiesResolvedRef = useRef(false);
  const [capabilitiesResolved, setCapabilitiesResolved] = useState(false);
  const [providerDefaults, setProviderDefaults] = useState<
    Record<string, { model: string; base_url: string }>
  >({});
  const [configData, setConfigData] = useState<ProviderConfigState>({
    credentialMode: "free_tier",
    provider: "openrouter",
    model: "openai/gpt-4o-mini",
    baseUrl: "https://openrouter.ai/api/v1",
    apiKey: "",
    hasKey: false,
    maskedKey: "",
    llmDisableThinking: true,
    taskModels: createEmptyTaskModels(),
    jevEnabled: false,
    jevMode: "off",
    jevStrategy: "selective",
    jevBaseUrl: "",
    jevApiKey: "",
    jevHasKey: false,
    jevMaskedKey: "",
  });
  const [configSaved, setConfigSaved] = useState<boolean>(false);
  const [configError, setConfigError] = useState<string | null>(null);
  const [pkceNotice, setPkceNotice] = useState<string | null>(null);
  const [sshStatus, setSshStatus] = useState<SshTunnelStatus | null>(null);

  // Account state (cloud / AUTH_ENABLED deployments only)
  const [authSession, setAuthSession] = useState<AuthSession | null>(null);
  // History surfaces (session list + traces) are account-only in cloud deployments.
  const canViewHistory = canRequestAccountHistory({
    mode: capabilities.mode,
    authEnabled: capabilities.auth_enabled,
    hasAuthSession: Boolean(authSession),
    capabilitiesResolved,
  });
  const [diagnosticsEnabled, setDiagnosticsEnabled] = useState(false);
  const canViewTraces = canViewHistory && diagnosticsEnabled;
  const [isAuthOpen, setIsAuthOpen] = useState<boolean>(false);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [isGuideOpen, setIsGuideOpen] = useState<boolean>(false);
  const [isStageGuideDismissed, setIsStageGuideDismissed] = useState<boolean>(true);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  // The URL is the source of truth for which screen is mounted: `/` is the lobby
  // and `/arena/` is the live interview. Keeping both screens in this one shell
  // (rendered by the `(dojo)` layout) preserves the in-progress session across
  // navigation, and this effect keeps back/forward and deep links in sync.
  useEffect(() => {
    setView(pathname?.startsWith("/arena") ? "arena" : "lobby");
  }, [pathname]);

  const navigate = useCallback(
    (next: "lobby" | "arena") => {
      setView(next);
      const target = next === "arena" ? "/arena/" : "/";
      if (pathname !== target) router.push(target);
    },
    [pathname, router]
  );

  const configDataRef = useRef(configData);
  useEffect(() => {
    configDataRef.current = configData;
  }, [configData]);
  const lastTurnPayloadRef = useRef<{
    text: string;
    action: TurnAction;
    clientTurnId: string;
    regenerateTurn?: number;
    attachments?: AttachmentRef[];
  } | null>(null);
  const activeAbortRef = useRef<AbortController | null>(null);
  const stopRequestedRef = useRef<boolean>(false);
  const selectedTraceIdRef = useRef<string | null>(null);

  // Abort any in-flight request cleanly on unmount
  useEffect(() => {
    return () => {
      activeAbortRef.current?.abort();
    };
  }, []);

  // Hydrate the stored account, onboarding flags, and stay in sync if a background token refresh fails.
  useEffect(() => {
    setAuthSession(loadAuthSession());
    setDiagnosticsEnabled(loadDiagnosticsEnabled());
    setIsStageGuideDismissed(loadStageGuideDismissed());
    const hasSessionParam = new URLSearchParams(window.location.search).has("session");
    if (!hasSessionParam && !window.location.pathname.startsWith("/arena") && !loadOnboardingSeen()) {
      setIsGuideOpen(true);
    }
    const syncAuth = () => setAuthSession(loadAuthSession());
    window.addEventListener(AUTH_CHANGED_EVENT, syncAuth);
    return () => window.removeEventListener(AUTH_CHANGED_EVENT, syncAuth);
  }, []);

  const handleCloseGuide = useCallback(() => {
    saveOnboardingSeen(true);
    setIsGuideOpen(false);
  }, []);

  const handleDismissStageGuide = useCallback(() => {
    saveStageGuideDismissed(true);
    setIsStageGuideDismissed(true);
  }, []);

  useEffect(() => {
    if (!authNotice) return;
    const timer = window.setTimeout(() => setAuthNotice(null), 4500);
    return () => window.clearTimeout(timer);
  }, [authNotice]);

  // Every view change starts at the top (the arena keeps its own internal scroll).
  useEffect(() => {
    if (typeof window === "undefined") return;
    const frame = window.requestAnimationFrame(() => window.scrollTo(0, 0));
    return () => window.cancelAnimationFrame(frame);
  }, [view]);

  // Smooth elapsed-time ticker while awaiting LLM / selective OpenJev response
  useEffect(() => {
    if (!isLoading) {
      setElapsedSeconds(0);
      return;
    }
    const started = Date.now();
    const timer = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - started) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [isLoading]);

  // Smooth auto-scroll on new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, isLoading]);

  // Show the Live Design Doc split pane when a desktop session enters the arena.
  useEffect(() => {
    if (view !== "arena" || !sessionId) return;
    if (typeof window !== "undefined" && window.innerWidth >= 1024) {
      setIsWorkspaceOpen(true);
    }
  }, [view, sessionId]);

  const fetchTraceDetail = useCallback(async (traceId: string) => {
    selectedTraceIdRef.current = traceId;
    setSelectedTraceId(traceId);
    setIsTraceLoading(true);
    try {
      const headers = await buildSessionAuthHeaders();
      const res = await fetch(apiUrl(`/api/traces/${traceId}`), { headers });
      if (res.ok) {
        setSelectedTraceDetail(await res.json());
      }
    } catch {
      // Ignore transient observability errors
    } finally {
      setIsTraceLoading(false);
    }
  }, []);

  const fetchTraces = useCallback(
    async (
      loadFirstDetail: boolean = false,
      modeOverride?: "local" | "cloud",
      authEnabledOverride?: boolean
    ) => {
      try {
        const resolved = capabilitiesResolvedRef.current;
        const mode = modeOverride ?? capabilities.mode;
        const authEnabled = authEnabledOverride ?? capabilities.auth_enabled;
        if (
          !diagnosticsEnabled ||
          !canRequestAccountHistory({
            mode: resolved ? mode : "cloud",
            authEnabled,
            hasAuthSession: Boolean(loadAuthSession()),
            capabilitiesResolved: resolved,
          })
        ) {
          setTraces([]);
          setTraceStats(null);
          return;
        }
        const headers = await buildSessionAuthHeaders();
        const [res, statsRes] = await Promise.all([
          fetch(apiUrl("/api/traces?limit=100"), { headers }),
          fetch(apiUrl("/api/traces/stats"), { headers }),
        ]);
        if (res.ok) {
          const data = await res.json();
          const list: TraceSummary[] = data.traces || [];
          setTraces(list);
          if (loadFirstDetail && list.length > 0 && !selectedTraceIdRef.current) {
            fetchTraceDetail(list[0].trace_id);
          }
        }
        if (statsRes.ok) {
          setTraceStats(await statsRes.json());
        }
      } catch {
        // Non-fatal
      }
    },
    [fetchTraceDetail, capabilities.mode, capabilities.auth_enabled, diagnosticsEnabled]
  );

  const handleDiagnosticsChange = useCallback((next: boolean) => {
    setDiagnosticsEnabled(next);
    saveDiagnosticsEnabled(next);
    if (!next) {
      setIsTraceOpen(false);
      setTraces([]);
      setTraceStats(null);
    }
  }, []);

  const fetchConversations = useCallback(
    async (modeOverride?: "local" | "cloud", authEnabledOverride?: boolean) => {
      const authEnabled = authEnabledOverride ?? capabilities.auth_enabled;
      // The caller may pass freshly resolved capabilities before React has committed them,
      // so prefer the override over the stale state value.
      const mode = modeOverride ?? capabilities.mode;
      setIsConversationsRefreshing(true);
      try {
        // History is account-only in cloud mode: guests may run an interview but cannot
        // browse past sessions (a lost guest token must not expose old runs). Local mode
        // stays unscoped, and nothing is requested before capabilities are known (#131).
        const resolved = capabilitiesResolvedRef.current;
        if (!canRequestAccountHistory({
          mode: resolved ? mode : "cloud",
          authEnabled,
          hasAuthSession: Boolean(loadAuthSession()),
          capabilitiesResolved: resolved,
        })) {
          setConversations([]);
          return;
        }
        const authHeaders = await buildSessionAuthHeaders();
        const res = await fetch(apiUrl("/interview/sessions?limit=50"), {
          headers: authHeaders,
        });
        if (res.ok) {
          const data = await res.json();
          const list: SessionSummaryItem[] = data.sessions || [];
          setConversations(list);
          list.forEach((item) => rememberSessionId(item.session_id));
        } else if (res.status === 403 || res.status === 401) {
          setConversations([]);
        }
      } catch {
        // Non-fatal
      } finally {
        setIsConversationsRefreshing(false);
      }
    },
    [capabilities.auth_enabled, capabilities.mode]
  );

  const fetchUsage = useCallback(async () => {
    try {
      const sessionHeaders = await buildSessionAuthHeaders();
      const res = await fetch(apiUrl("/interview/usage"), {
        headers: {
          ...buildRequestAuthHeaders(configDataRef.current, capabilities),
          ...sessionHeaders,
        },
      });
      if (res.ok) {
        setUsage(await res.json());
      }
    } catch {
      // Non-fatal: the composer still works if the meter cannot load.
    }
  }, [capabilities]);

  useEffect(() => {
    if (view === "arena" && sessionId) {
      void fetchUsage();
    }
  }, [
    view,
    sessionId,
    configData.credentialMode,
    configData.hasKey,
    fetchUsage,
  ]);

  const openAuth = useCallback((mode: AuthMode = "login") => {
    setAuthMode(mode);
    setIsAuthOpen(true);
  }, []);

  const handleAuthenticated = useCallback(
    async (session: AuthSession) => {
      const guestToken = loadGuestToken();
      let claimed = 0;
      if (guestToken) {
        // Throwing here keeps the modal open instead of half-saving the account.
        claimed = await claimGuestSessions(session.access_token, guestToken);
      }
      saveAuthSession(session);
      setAuthSession(session);
      if (guestToken) rememberGuestToken(null);
      setIsAuthOpen(false);
      setAuthNotice(claimed > 0 ? "Progress saved to your account." : "Signed in.");
      void fetchConversations();
      // Claimed traces belong to the account now; refresh so they appear at once.
      void fetchTraces(false);
    },
    [fetchConversations, fetchTraces]
  );

  const handleSignOut = useCallback(async () => {
    const session = loadAuthSession();
    if (session?.refresh_token) {
      await revokeAuthSession(session.refresh_token);
    }
    clearAuthSession();
    setAuthSession(null);
    activeAbortRef.current?.abort();
    setIsLoading(false);
    setSessionId(null);
    setMessages([]);
    setQueuedQuestions([]);
    setFinalScorecard(null);
    setLightboxImage(null);
    setSuggestedReplies([]);
    setConversations([]);
    setTraces([]);
    setTraceStats(null);
    setIsConversationsOpen(false);
    setIsTraceOpen(false);
    navigate("lobby");
    setAuthNotice("Signed out.");
    void fetchConversations();
  }, [fetchConversations, navigate]);

  const fetchProblems = useCallback(async () => {
    try {
      const res = await fetch(apiUrl("/interview/problems"));
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.details) && data.details.length > 0) {
          setProblems(data.details);
        }
      }
    } catch {
      // Keep built-in catalog fallback
    }
  }, []);

  const fetchConfig = useCallback(async () => {
    try {
      const [cfgRes, capRes] = await Promise.all([
        fetch(apiUrl("/api/config")),
        fetch(apiUrl("/api/config/capabilities")),
      ]);

      let nextCaps: DeploymentCapabilities = DEFAULT_CAPABILITIES;
      if (capRes.ok) {
        nextCaps = (await capRes.json()) as DeploymentCapabilities;
        setCapabilities(nextCaps);
        capabilitiesResolvedRef.current = true;
        setCapabilitiesResolved(true);
      }
      void fetchConversations(nextCaps.mode, nextCaps.auth_enabled);
      void fetchTraces(false, nextCaps.mode, nextCaps.auth_enabled);

      if (cfgRes.ok) {
        const data = await cfgRes.json();
        if (data.provider_defaults && typeof data.provider_defaults === "object") {
          setProviderDefaults(data.provider_defaults);
        }

        if (nextCaps.mode === "cloud") {
          const tabByok = loadByokSession();
          setConfigData((prev) => ({
            ...prev,
            credentialMode: tabByok?.credentialMode ?? "free_tier",
            provider: tabByok?.provider || data.provider || "openrouter",
            model: tabByok?.model || data.model || prev.model,
            baseUrl: tabByok?.baseUrl || data.base_url || prev.baseUrl,
            apiKey: tabByok?.apiKey || "",
            hasKey: Boolean(tabByok?.apiKey || data.has_key),
            maskedKey: "",
            llmDisableThinking: tabByok?.llmDisableThinking ?? true,
            taskModels: tabByok?.taskModels || createEmptyTaskModels(),
            jevEnabled: Boolean(tabByok?.jevEnabled),
            jevMode: tabByok?.jevMode ?? "off",
            jevStrategy: tabByok?.jevStrategy ?? "selective",
            jevBaseUrl: tabByok?.jevBaseUrl || "",
            jevApiKey: tabByok?.jevApiKey || "",
            jevHasKey: Boolean(tabByok?.jevApiKey),
            jevMaskedKey: "",
          }));
        } else {
          setConfigData((prev) => ({
            ...prev,
            credentialMode: "byok",
            provider: data.provider || prev.provider,
            model: data.model || prev.model,
            baseUrl: data.base_url || prev.baseUrl,
            hasKey: Boolean(data.has_key),
            maskedKey: data.masked_key || "",
            llmDisableThinking:
              typeof data.llm_disable_thinking === "boolean"
                ? data.llm_disable_thinking
                : true,
            taskModels: (() => {
              const nextTasks = createEmptyTaskModels();
              const rawMap =
                data.task_models && typeof data.task_models === "object" ? data.task_models : {};
              for (const role of TASK_MODEL_ROLES) {
                const srv = rawMap[role];
                if (!srv || typeof srv !== "object") continue;
                nextTasks[role] = {
                  provider: typeof srv.provider === "string" ? srv.provider : "",
                  model: typeof srv.model === "string" ? srv.model : "",
                  baseUrl: typeof srv.base_url === "string" ? srv.base_url : "",
                  apiKey: "",
                  hasKey: Boolean(srv.has_key),
                  maskedKey: typeof srv.masked_key === "string" ? srv.masked_key : "",
                  clearApiKey: false,
                };
              }
              return nextTasks;
            })(),
            jevEnabled: Boolean(data.jev_enabled),
            jevMode:
              data.jev_mode === "active" || data.jev_mode === "shadow" ? data.jev_mode : "off",
            jevStrategy: data.jev_strategy === "always" ? "always" : "selective",
            jevBaseUrl: data.jev_base_url || prev.jevBaseUrl,
            jevHasKey: Boolean(data.jev_has_key),
            jevMaskedKey: data.jev_masked_key || "",
          }));
        }
      }
    } catch {
      // Non-fatal
    }
  }, []);

  // Run initial hydration strictly once on mount + handle OpenRouter PKCE callback
  useEffect(() => {
    void fetchProblems();
    void fetchConfig();

    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const code = params.get("code");
      if (code) {
        params.delete("code");
        const cleanQuery = params.toString();
        const cleanUrl = `${window.location.pathname}${cleanQuery ? `?${cleanQuery}` : ""}${window.location.hash}`;
        window.history.replaceState({}, "", cleanUrl);

        exchangeOpenRouterPkceCode(code)
          .then((scopedKey) => {
            setConfigData((prev) => {
              const next: ProviderConfigState = {
                ...prev,
                credentialMode: "byok",
                provider: "openrouter",
                baseUrl: "https://openrouter.ai/api/v1",
                apiKey: scopedKey,
                hasKey: true,
              };
              saveByokSession(next);
              return next;
            });
            setPkceNotice("Connected with OpenRouter (budget-capped key stored in tab memory).");
            setIsConfigOpen(true);
          })
          .catch((err) => {
            setConfigError(
              err instanceof Error ? err.message : "OpenRouter OAuth exchange failed."
            );
            setIsConfigOpen(true);
          });
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const syncFromState = useCallback(
    (st: InterviewStatePayload, prevStage: StageKey) => {
      const nextStage = st.stage || prevStage;
      setStage(nextStage);
      setTurnCount(st.turnCount ?? 1);
      if (st.lastSpeaker) setActiveSpeaker(st.lastSpeaker);
      if (st.target_belt) setSelectedBelt(st.target_belt);

      if (st.requirements) {
        const prevTotal =
          requirements.functional.length +
          requirements.nonFunctional.length +
          requirements.scaleEstimates.length;
        const nextTotal =
          (st.requirements.functional?.length || 0) +
          (st.requirements.nonFunctional?.length || 0) +
          (st.requirements.scaleEstimates?.length || 0);
        if (nextTotal > prevTotal && !isWorkspaceOpen) {
          setHasUnreadNotes(true);
        }
        setRequirements({
          functional: st.requirements.functional || [],
          nonFunctional: st.requirements.nonFunctional || [],
          scaleEstimates: st.requirements.scaleEstimates || [],
        });
      }
      if (st.designDoc) {
        setDesignDoc(st.designDoc);
      }

      if (st.whiteboardGraph) {
        setWhiteboardGraph(st.whiteboardGraph);
      }
      if (Array.isArray(st.componentsMentioned)) {
        setComponentsMentioned(st.componentsMentioned);
      }
      if (st.coverage) {
        setCoverage(st.coverage);
      }
      if (Array.isArray(st.coverage_topics)) {
        setCoverageTopics(st.coverage_topics);
      }
      setActiveScenario(st.activeScenario ?? null);
      setDemoStage(st.demo_stage ?? null);

      const metaIntent = st.route?.meta_intent;
      setNeedsProvisionalConfirm(metaIntent === "skip_to_scorecard");

      const syncedMetrics = st.route?.turn_metrics;
      if (syncedMetrics && typeof syncedMetrics === "object") {
        setLatestMetrics(syncedMetrics as TurnMetricsSummary);
      }

      if (st.finalScorecard) {
        setFinalScorecard(st.finalScorecard);
      }

      return nextStage !== prevStage ? nextStage : null;
    },
    [isWorkspaceOpen, requirements]
  );

  const startInterview = async (
    probId: string = selectedProblem,
    targetBelt: string = selectedBelt
  ) => {
    setIsLoading(true);
    setTurnError(null);
    setSelectedProblem(probId);
    setSelectedBelt(targetBelt);
    setWhiteboard("");
    setWhiteboardGraph(EMPTY_GRAPH);
    setComponentsMentioned([]);
    setRequirements(EMPTY_REQUIREMENTS);
    setDesignDoc(EMPTY_DESIGN_DOC);
    setCoverage({});
    setCoverageTopics([]);
    setActiveScenario(null);
    setFinalScorecard(null);
    setQueuedQuestions([]);
    setPendingAttachment(null);
    setLightboxImage(null);
    setNeedsProvisionalConfirm(false);
    setLatestMetrics(null);
    setHasUnreadNotes(false);
    setIsWorkspaceOpen(false);
    setIsScorecardOpen(false);

    activeAbortRef.current?.abort();
    const controller = new AbortController();
    activeAbortRef.current = controller;

    try {
      const timeout = window.setTimeout(() => controller.abort(), 90_000);
      const startRequest = async () => {
        const sessionHeaders = await buildSessionAuthHeaders();
        return fetch(apiUrl("/interview/start"), {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...buildRequestAuthHeaders(configData, capabilities),
            ...sessionHeaders,
          },
          signal: controller.signal,
          body: JSON.stringify({
            problem: probId,
            target_belt: targetBelt || undefined,
          }),
        });
      };
      let res = await startRequest();
      if (res.status === 401 && loadGuestToken()) {
        // The stored guest token expired or the signing secret rotated; start fresh.
        rememberGuestToken(null);
        res = await startRequest();
      }
      window.clearTimeout(timeout);

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        const detail = typeof errData.detail === "string" ? errData.detail : null;
        throw new Error(detail || `Could not start session (HTTP ${res.status})`);
      }

      const data = await res.json();
      if (typeof data.guest_token === "string" && data.guest_token) {
        rememberGuestToken(data.guest_token);
      }
      const st: InterviewStatePayload = data.state || {};
      setSessionId(data.session_id);
      rememberSessionId(data.session_id);
      setStage(st.stage || "CLARIFYING");
      setTurnCount(st.turnCount || 1);
      setActiveSpeaker(st.lastSpeaker || "analyst");
      setDemoStage(st.demo_stage ?? null);
      if (st.target_belt) setSelectedBelt(st.target_belt);
      setDesignDoc(st.designDoc || EMPTY_DESIGN_DOC);
      setCoverage(st.coverage || {});
      setCoverageTopics(Array.isArray(st.coverage_topics) ? st.coverage_topics : []);
      setSuggestedReplies(readSuggestedReplies(st));

      const initialMetricsRaw = st.route?.turn_metrics;
      if (initialMetricsRaw && typeof initialMetricsRaw === "object") {
        setLatestMetrics(initialMetricsRaw as TurnMetricsSummary);
      } else {
        setLatestMetrics({
          duration_ms: 0,
          prompt_tokens: 0,
          completion_tokens: 0,
          total_tokens: 0,
          context_tokens: estimateTokensFromText(String(data.message || "")),
          context_estimated: true,
          tokens_per_sec: 0,
          session_tokens_used: st.sessionTokensUsed ?? 0,
          max_session_tokens: 100_000,
          context_messages: 1,
          total_messages: 1,
          compaction_count: 0,
          model: configData.model || undefined,
        });
      }

      setMessages([
        {
          id: `open-${Date.now()}`,
          sender: (st.lastSpeaker as MessageSender) || "analyst",
          text: data.message,
          timestamp: formatTimeNow(),
          stage: st.stage || "CLARIFYING",
          turnNumber: 1,
        },
      ]);
      navigate("arena");
      void fetchTraces(false);
      void fetchConversations();
    } catch (err) {
      if (controller.signal.aborted && activeAbortRef.current !== controller) {
        return;
      }
      const msg = err instanceof Error ? err.message : "Failed to connect to backend.";
      setTurnError(msg);
      if (view === "lobby") {
        setMessages([]);
        navigate("arena");
      }
    } finally {
      if (activeAbortRef.current === controller) {
        setIsLoading(false);
      }
    }
  };

  const resetAgentStatus = useCallback(() => {
    setAgentStatusDetail("");
  }, []);

  const sendTurn = async (
    customMessage?: string,
    action: TurnAction = "chat",
    retryClientTurnId?: string,
    regenerateTurn?: number,
    retryAttachments?: AttachmentRef[]
  ) => {
    const textToSend = (customMessage ?? inputMessage).trim();
    if (action === "chat" && !textToSend && regenerateTurn === undefined) return;
    if (!sessionId) return;
    const attachmentToSend =
      action === "chat" &&
      regenerateTurn === undefined &&
      retryAttachments === undefined
        ? pendingAttachment
        : null;
    if (isLoading) {
      // Queue follow-ups instead of dropping them; the effect below drains the
      // queue one turn at a time so the panel never receives overlapping turns.
      if (action === "chat") {
        setQueuedQuestions((prev) => [...prev, textToSend]);
        if (!customMessage) setInputMessage("");
      }
      return;
    }

    // Upload the diagram first: a stored ref lets Retry replay the turn without
    // re-sending bytes, and lets past bubbles stream the image back later.
    let persistedRef: AttachmentRef | undefined;
    if (attachmentToSend) {
      setTurnError(null);
      try {
        const blob =
          attachmentToSend.file ?? dataUrlToBlob(attachmentToSend.data_url);
        const sessionHeaders = await buildSessionAuthHeaders();
        const uploadRes = await fetch(apiUrl(`/interview/${sessionId}/attachments`), {
          method: "POST",
          headers: {
            "Content-Type": attachmentToSend.media_type,
            "X-Attachment-Name": encodeURIComponent(attachmentToSend.name),
            ...sessionHeaders,
          },
          body: blob,
        });
        if (!uploadRes.ok) {
          const errData = await uploadRes.json().catch(() => ({}));
          const detail = typeof errData.detail === "string" ? errData.detail : null;
          setTurnError(
            detail || `Could not upload the diagram (HTTP ${uploadRes.status}).`
          );
          return;
        }
        persistedRef = (await uploadRes.json()) as AttachmentRef;
      } catch (err) {
        setTurnError(
          err instanceof Error
            ? `Could not upload the diagram: ${err.message}`
            : "Could not upload the diagram."
        );
        return;
      }
    }

    const attachmentsForTurn =
      retryAttachments ?? (persistedRef ? [persistedRef] : undefined);

    const clientTurnId = retryClientTurnId || `web-${Date.now()}`;
    setTurnError(null);
    lastTurnPayloadRef.current = {
      text: textToSend,
      action,
      clientTurnId,
      regenerateTurn,
      attachments: attachmentsForTurn,
    };

    if (textToSend && !retryClientTurnId) {
      setMessages((prev) => [
        ...prev,
        {
          id: `user-${Date.now()}`,
          sender: "candidate",
          text: textToSend,
          timestamp: formatTimeNow(),
          turnNumber: turnCount + 1,
          attachments: attachmentsForTurn,
        },
      ]);
      if (!customMessage) setInputMessage("");
    }
    if (attachmentToSend) {
      setPendingAttachment((prev) => (prev === attachmentToSend ? null : prev));
    }

    activeAbortRef.current?.abort();
    stopRequestedRef.current = false;
    const controller = new AbortController();
    activeAbortRef.current = controller;

    setIsLoading(true);
    resetAgentStatus();
    const turnStartedAt = performance.now();
    const streamMessageId = `agent-stream-${clientTurnId}`;
    let turnTimeout: number | undefined;
    try {
      // 90s ceiling accommodates selective OpenJev verification on ARM CPU
      turnTimeout = window.setTimeout(() => controller.abort(), 90_000);
      const sessionHeaders = await buildSessionAuthHeaders();
      const res = await fetch(apiUrl(`/interview/${sessionId}/turns/stream`), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
          ...buildRequestAuthHeaders(configData, capabilities),
          ...sessionHeaders,
        },
        signal: controller.signal,
        body: JSON.stringify({
          session_id: sessionId,
          user_message: textToSend,
          whiteboard: whiteboard.trim() ? whiteboard : undefined,
          client_turn_id: clientTurnId,
          action,
          ...(attachmentsForTurn ? { attachments: attachmentsForTurn } : {}),
          ...(regenerateTurn !== undefined ? { regenerate_turn: regenerateTurn } : {}),
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        const detail = typeof errData.detail === "string" ? errData.detail : null;
        throw new Error(detail || `Turn failed (HTTP ${res.status})`);
      }
      if (!res.body) {
        throw new Error("Streaming is not supported by this browser.");
      }

      let data: TurnResponsePayload | null = null;
      let streamSpeaker: AgentId = "analyst";

      // Buffer token deltas and flush at most once per animation frame.
      // Updating React for every token caused a re-render storm and visible jitter.
      let pendingDelta = "";
      let flushFrame: number | null = null;
      const flushTokens = () => {
        flushFrame = null;
        if (!pendingDelta) return;
        const chunk = pendingDelta;
        pendingDelta = "";
        setMessages((prev) => {
          const idx = prev.findIndex((m) => m.id === streamMessageId);
          if (idx === -1) {
            return [
              ...prev,
              {
                id: streamMessageId,
                sender: streamSpeaker,
                text: chunk,
                timestamp: formatTimeNow(),
                turnNumber: turnCount + 1,
              },
            ];
          }
          const next = [...prev];
          next[idx] = { ...next[idx], text: next[idx].text + chunk };
          return next;
        });
      };
      const queueDelta = (delta: string) => {
        pendingDelta += delta;
        if (flushFrame === null) {
          flushFrame = window.requestAnimationFrame(flushTokens);
        }
      };
      const cancelPendingDelta = () => {
        if (flushFrame !== null) {
          window.cancelAnimationFrame(flushFrame);
          flushFrame = null;
        }
        pendingDelta = "";
      };

      try {
        for await (const frame of readSseFrames(res.body)) {
        let payload: Record<string, unknown>;
        try {
          payload = JSON.parse(frame.data);
        } catch {
          continue;
        }

        if (frame.event === SSE_EVENTS.AGENT_STATUS) {
          if (typeof payload.detail === "string" && payload.detail) {
            setAgentStatusDetail(payload.detail);
          }
          if (payload.step === "speaking" && typeof payload.speaker === "string") {
            streamSpeaker = payload.speaker as AgentId;
            setActiveSpeaker(streamSpeaker);
          } else if (
            (payload.step === "routing" || payload.step === "rendering") &&
            typeof payload.speaker === "string"
          ) {
            setActiveSpeaker(payload.speaker as AgentId);
          }
        } else if (frame.event === SSE_EVENTS.TOKEN) {
          const delta = typeof payload.delta === "string" ? payload.delta : "";
          if (!delta) continue;
          queueDelta(delta);
        } else if (frame.event === SSE_EVENTS.DONE) {
          if (typeof payload.response !== "string" || typeof payload.speaker !== "string") {
            throw new Error("Malformed done event.");
          }
          data = payload as unknown as TurnResponsePayload;
        } else if (frame.event === SSE_EVENTS.ERROR) {
          throw new Error(
            typeof payload.message === "string" ? payload.message : "The turn stream failed."
          );
        }
      }
      } finally {
        cancelPendingDelta();
      }

      if (!data) {
        if (controller.signal.aborted) {
          throw new DOMException("Aborted", "AbortError");
        }
        throw new Error("The response stream ended before the turn completed.");
      }

      // `done` is authoritative: drop the provisional token bubble, then let the
      // existing renderer append the guarded final messages/state below.
      setMessages((prev) => prev.filter((m) => m.id !== streamMessageId));
      resetAgentStatus();

      const clientDurationMs = Math.max(1, Math.round(performance.now() - turnStartedAt));
      const speaker = (data.speaker as AgentId) || "analyst";
      setActiveSpeaker(speaker);

      const nextMessages: ChatMessageItem[] = [];
      if (data.state) {
        setSuggestedReplies(readSuggestedReplies(data.state));
        const transitionedTo = syncFromState(data.state, stage);
        if (transitionedTo) {
          const stageMeta = STAGES.find((s) => s.key === transitionedTo);
          nextMessages.push({
            id: `stage-${Date.now()}`,
            sender: "system",
            text: stageMeta ? stageMeta.label : transitionedTo,
            timestamp: formatTimeNow(),
            stage: transitionedTo,
          });
        }
      }

      const outputGuardRaw = data.state?.route?.output_guard;
      const outputGuard =
        outputGuardRaw && typeof outputGuardRaw === "object"
          ? (outputGuardRaw as OutputGuardSummary)
          : undefined;

      const llmErrorRaw = data.state?.route?.llm_error;
      const llmError =
        llmErrorRaw && typeof llmErrorRaw === "object"
          ? (llmErrorRaw as LlmErrorSummary)
          : undefined;

      const estimatedHistoryTokens =
        messages.reduce((acc, m) => acc + estimateTokensFromText(m.text), 0) +
        estimateTokensFromText(textToSend) +
        estimateTokensFromText(whiteboard);
      const estimatedReplyTokens = estimateTokensFromText(String(data.response || ""));

      const turnMetricsRaw = data.state?.route?.turn_metrics;
      let turnMetrics: TurnMetricsSummary;
      if (turnMetricsRaw && typeof turnMetricsRaw === "object") {
        const raw = turnMetricsRaw as TurnMetricsSummary;
        const durationMs = raw.duration_ms > 0 ? raw.duration_ms : clientDurationMs;
        const contextTokens =
          raw.context_tokens > 0 ? raw.context_tokens : estimatedHistoryTokens;
        const contextEstimated =
          raw.context_tokens > 0 ? Boolean(raw.context_estimated) : true;
        const tokensPerSec =
          raw.tokens_per_sec > 0
            ? raw.tokens_per_sec
            : estimatedReplyTokens > 0 && durationMs > 0
              ? Number((estimatedReplyTokens / (durationMs / 1000)).toFixed(1))
              : 0;
        turnMetrics = {
          ...raw,
          duration_ms: durationMs,
          context_tokens: contextTokens,
          context_estimated: contextEstimated,
          tokens_per_sec: tokensPerSec,
        };
      } else {
        // Fallback if backend process hasn't reloaded turn_metrics yet
        const fallbackTps =
          estimatedReplyTokens > 0
            ? Number((estimatedReplyTokens / (clientDurationMs / 1000)).toFixed(1))
            : 0;
        turnMetrics = {
          duration_ms: clientDurationMs,
          prompt_tokens: estimatedHistoryTokens,
          completion_tokens: estimatedReplyTokens,
          total_tokens: estimatedHistoryTokens + estimatedReplyTokens,
          context_tokens: estimatedHistoryTokens,
          context_estimated: true,
          tokens_per_sec: fallbackTps,
          session_tokens_used:
            typeof data.state?.sessionTokensUsed === "number"
              ? data.state.sessionTokensUsed
              : (latestMetrics?.session_tokens_used ?? 0) +
                estimatedHistoryTokens +
                estimatedReplyTokens,
          max_session_tokens: latestMetrics?.max_session_tokens ?? 100_000,
          context_messages: messages.length + (textToSend ? 2 : 1),
          total_messages: messages.length + (textToSend ? 2 : 1),
          compaction_count: data.state?.memory?.compaction_count ?? 0,
          model: configData.model || undefined,
        };
      }
      setLatestMetrics(turnMetrics);

      const turnMessagesRaw = data.state?.route?.turn_messages;
      const validTurnMessages = Array.isArray(turnMessagesRaw)
        ? turnMessagesRaw.filter(
            (m: unknown): m is { sender: string; content: string } =>
              Boolean(
                m &&
                  typeof m === "object" &&
                  typeof (m as { sender?: unknown }).sender === "string" &&
                  typeof (m as { content?: unknown }).content === "string" &&
                  (m as { content: string }).content.trim().length > 0
              )
          )
        : [];

      const tsNow = formatTimeNow();
      const baseId = Date.now();
      if (validTurnMessages.length > 1) {
        validTurnMessages.forEach((tm, idx) => {
          const isFinal = idx === validTurnMessages.length - 1;
          nextMessages.push({
            id: `agent-${baseId}-${idx}`,
            sender: (tm.sender as MessageSender) || speaker,
            text: tm.content,
            timestamp: tsNow,
            outputGuard: isFinal ? outputGuard : undefined,
            llmError: isFinal ? llmError : undefined,
            turnMetrics: isFinal ? turnMetrics : undefined,
            turnNumber: data.state?.turnCount,
          });
        });
      } else {
        nextMessages.push({
          id: `agent-${baseId}`,
          sender: speaker,
          text: data.response,
          timestamp: tsNow,
          outputGuard,
          llmError,
          turnMetrics,
          turnNumber: data.state?.turnCount,
        });
      }

      setMessages((prev) => [...prev, ...nextMessages]);
      rememberSessionId(sessionId);
      void fetchTraces(false);
      void fetchConversations();
      void fetchUsage();
    } catch (err) {
      if (controller.signal.aborted && activeAbortRef.current !== controller) {
        return;
      }
      const isAbort = err instanceof DOMException && err.name === "AbortError";
      if (attachmentToSend && !stopRequestedRef.current) {
        // The diagram is safely stored but no turn consumed it yet: keep it in the
        // composer so it is never silently dropped from the next attempt.
        setPendingAttachment((prev) => prev ?? attachmentToSend);
      }
      if (stopRequestedRef.current) {
        // User pressed Stop: the server still completes the turn and persists its
        // checkpoint, so drop the truncated provisional bubble and stay quiet. The
        // authoritative reply appears on the next sync/reload.
        setMessages((prev) => prev.filter((m) => m.id !== streamMessageId));
        resetAgentStatus();
        setTurnError(null);
      } else {
        setMessages((prev) => prev.filter((m) => m.id !== streamMessageId));
        resetAgentStatus();
        setTurnError(
          isAbort
            ? "Request timed out after 90s. Check your LLM or OpenJev host and retry."
            : err instanceof Error
              ? err.message
              : "Could not reach the DesignDojo server."
        );
        void fetchUsage();
      }
    } finally {
      if (turnTimeout !== undefined) window.clearTimeout(turnTimeout);
      if (activeAbortRef.current === controller) {
        setIsLoading(false);
        stopRequestedRef.current = false;
      }
    }
  };

  const stopGenerating = () => {
    stopRequestedRef.current = true;
    activeAbortRef.current?.abort();
  };

  const sendTurnRef = useRef(sendTurn);
  useEffect(() => {
    sendTurnRef.current = sendTurn;
  }, [sendTurn]);

  // Drain queued follow-ups once the current turn settles, one at a time.
  useEffect(() => {
    if (isLoading || !sessionId || finalScorecard || queuedQuestions.length === 0) {
      return;
    }
    const [next, ...rest] = queuedQuestions;
    setQueuedQuestions(rest);
    void sendTurnRef.current(next);
  }, [isLoading, sessionId, finalScorecard, queuedQuestions]);

  useEffect(() => {
    if (finalScorecard) setQueuedQuestions([]);
  }, [finalScorecard]);

  const saveConfig = async () => {
    setConfigError(null);
    setPkceNotice(null);

    // In cloud mode, persist strictly to browser tab sessionStorage (zero server persistence)
    if (capabilities.mode === "cloud") {
      saveByokSession(configData);
      setConfigSaved(true);
      setTimeout(() => setConfigSaved(false), 2000);
      void fetchUsage();
      return;
    }

    try {
      const taskModelsPayload: Record<string, Record<string, string | boolean>> = {};
      for (const role of TASK_MODEL_ROLES) {
        const ovr = configData.taskModels?.[role] || createEmptyTaskModelOverride();
        taskModelsPayload[role] = {
          provider: ovr.provider.trim(),
          model: ovr.model.trim(),
          base_url: ovr.baseUrl.trim(),
          ...(ovr.apiKey.trim() ? { api_key: ovr.apiKey.trim() } : {}),
          ...(ovr.clearApiKey ? { clear_api_key: true } : {}),
        };
      }

      const res = await fetch(apiUrl("/api/config"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          provider: configData.provider,
          api_key: configData.apiKey || undefined,
          model: configData.model,
          base_url: configData.baseUrl,
          llm_disable_thinking: configData.llmDisableThinking,
          task_models: taskModelsPayload,
          jev_enabled: configData.jevEnabled,
          jev_mode: configData.jevEnabled ? configData.jevMode : "off",
          jev_strategy: configData.jevStrategy,
          jev_base_url: configData.jevBaseUrl.trim() || undefined,
          jev_api_key: configData.jevApiKey.trim() || undefined,
        }),
      });
      if (res.ok) {
        setConfigSaved(true);
        setConfigData((prev) => {
          const clearedTasks = { ...prev.taskModels };
          for (const role of TASK_MODEL_ROLES) {
            const cur = clearedTasks[role] || createEmptyTaskModelOverride();
            clearedTasks[role] = { ...cur, apiKey: "", clearApiKey: false };
          }
          return { ...prev, apiKey: "", jevApiKey: "", taskModels: clearedTasks };
        });
        setTimeout(() => setConfigSaved(false), 2000);
        fetchConfig();
      } else {
        const errData = await res.json().catch(() => ({}));
        setConfigError(
          typeof errData.detail === "string"
            ? errData.detail
            : `Failed to save settings (HTTP ${res.status})`
        );
      }
    } catch {
      setConfigError("Could not reach the backend to save settings.");
    }
  };

  const clearCloudKeys = () => {
    clearByokSession();
    setPkceNotice(null);
    setConfigError(null);
    setConfigData((prev) => ({
      ...prev,
      credentialMode: "free_tier",
      apiKey: "",
      hasKey: false,
      taskModels: createEmptyTaskModels(),
      jevEnabled: false,
      jevMode: "off",
      jevApiKey: "",
      jevHasKey: false,
    }));
  };

  const handleCloseConfig = useCallback(() => {
    setIsConfigOpen(false);
    setConfigError(null);
    setPkceNotice(null);
  }, []);

  const handleConfigChange = useCallback((next: ProviderConfigState) => {
    setConfigError(null);
    setConfigData(next);
  }, []);

  const handleConnectOpenRouter = async () => {
    setConfigError(null);
    try {
      await startOpenRouterPkce();
    } catch (err) {
      setConfigError(
        err instanceof Error ? err.message : "Could not initiate OpenRouter OAuth PKCE."
      );
    }
  };

  const fetchSshStatus = useCallback(async () => {
    try {
      const res = await fetch(apiUrl("/api/config/ssh/status"));
      if (res.ok) {
        setSshStatus((await res.json()) as SshTunnelStatus);
      }
    } catch {
      // Non-fatal
    }
  }, []);

  const connectSshTunnel = async (
    payload: SshTunnelConnectPayload
  ): Promise<SshTunnelStatus> => {
    const res = await fetch(apiUrl("/api/config/ssh/connect"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(
        typeof errData.detail === "string"
          ? errData.detail
          : `SSH tunnel failed (HTTP ${res.status})`
      );
    }
    const next = (await res.json()) as SshTunnelStatus;
    setSshStatus(next);
    return next;
  };

  const disconnectSshTunnel = async (): Promise<SshTunnelStatus> => {
    const res = await fetch(apiUrl("/api/config/ssh/disconnect"), { method: "POST" });
    if (res.ok) {
      const next = (await res.json()) as SshTunnelStatus;
      setSshStatus(next);
      return next;
    }
    throw new Error(`Failed to disconnect SSH tunnel (HTTP ${res.status})`);
  };

  const testJevConnection = async (): Promise<JevHealthResult> => {
    try {
      const res = await fetch(apiUrl("/api/config/jev/health"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jev_base_url: configData.jevBaseUrl.trim() || undefined,
          jev_api_key: configData.jevApiKey.trim() || undefined,
        }),
      });
      if (res.ok) {
        return (await res.json()) as JevHealthResult;
      }
      const errData = await res.json().catch(() => ({}));
      const detail = typeof errData.detail === "string" ? errData.detail : null;
      return {
        ok: false,
        status: "error",
        error: detail || `Health check failed (HTTP ${res.status})`,
      };
    } catch {
      return { ok: false, status: "unreachable", error: "Could not contact backend health proxy." };
    }
  };

  const fetchProviderModels = useCallback(
    async (
      provider: string,
      baseUrl: string,
      apiKey: string
    ): Promise<ProviderModelsResult> => {
      try {
        const res = await fetch(apiUrl("/api/config/models"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            provider: provider.trim() || undefined,
            base_url: baseUrl.trim() || undefined,
            api_key: apiKey.trim() || undefined,
          }),
        });
        if (res.ok) {
          return (await res.json()) as ProviderModelsResult;
        }
        const errData = await res.json().catch(() => ({}));
        const detail = typeof errData.detail === "string" ? errData.detail : null;
        return {
          ok: false,
          provider,
          base_url: baseUrl,
          models: [],
          source: "error",
          error: detail || `Failed to list models (HTTP ${res.status})`,
        };
      } catch {
        return {
          ok: false,
          provider,
          base_url: baseUrl,
          models: [],
          source: "error",
          error: "Could not contact backend model discovery endpoint.",
        };
      }
    },
    []
  );

  const clearAllTraces = async () => {
    try {
      const headers = await buildSessionAuthHeaders();
      await fetch(apiUrl("/api/traces"), {
        method: "DELETE",
        headers,
      });
      setTraces([]);
      setSelectedTraceId(null);
      setSelectedTraceDetail(null);
      fetchTraces();
    } catch {
      // Non-fatal
    }
  };

  const applyInterviewSession = (
    loadedId: string,
    payload: InterviewSessionPayload
  ) => {
    const st: InterviewStatePayload = payload.state || {};
    setSessionId(loadedId);
    rememberSessionId(loadedId);
    setSelectedProblem(st.problem || "url-shortener");
    setSelectedBelt(st.target_belt || "");
    setStage(st.stage || "CLARIFYING");
    setTurnCount(st.turnCount ?? 1);
    setActiveSpeaker(st.lastSpeaker || "analyst");
    setWhiteboard(st.whiteboard || "");
    setWhiteboardGraph(st.whiteboardGraph || EMPTY_GRAPH);
    setComponentsMentioned(st.componentsMentioned || []);
    setRequirements(st.requirements || EMPTY_REQUIREMENTS);
    setDesignDoc(st.designDoc || EMPTY_DESIGN_DOC);
    setCoverage(st.coverage || {});
    setCoverageTopics(st.coverage_topics || []);
    setSuggestedReplies(readSuggestedReplies(st));
    setActiveScenario(st.activeScenario ?? null);
    setDemoStage(st.demo_stage ?? null);
    setFinalScorecard(st.finalScorecard ?? null);
    setNeedsProvisionalConfirm(st.route?.meta_intent === "skip_to_scorecard");
    const metricsRaw = st.route?.turn_metrics;
    setLatestMetrics(
      metricsRaw && typeof metricsRaw === "object"
        ? (metricsRaw as TurnMetricsSummary)
        : null
    );

    let candidateTurns = 0;
    const mappedMessages: ChatMessageItem[] = (st.messages || []).map((m, idx) => {
      const sender = (m.sender ||
        (m.role === "user" ? "candidate" : "analyst")) as MessageSender;
      if (sender === "candidate") candidateTurns += 1;
      const text =
        sender === "candidate"
          ? String(m.original_content || m.content || "")
          : String(m.content || "");
      return {
        id: `resumed-${loadedId}-${idx}`,
        sender,
        text,
        timestamp: m.timestamp || "",
        turnNumber: 1 + candidateTurns,
        attachments: m.attachments?.length ? m.attachments : undefined,
      };
    });
    setMessages(mappedMessages);
  };

  const resumeConversation = async (targetSessionId: string) => {
    activeAbortRef.current?.abort();
    setIsLoading(false);
    setTurnError(null);
    setPendingAttachment(null);
    setLightboxImage(null);
    setQueuedQuestions([]);
    setResumingSessionId(targetSessionId);

    try {
      const headers = await buildSessionAuthHeaders();
      const res = await fetch(apiUrl(`/interview/${targetSessionId}`), {
        headers,
      });
      if (res.status === 404 || res.status === 403) {
        forgetSessionId(targetSessionId);
        setConversations((prev) => prev.filter((s) => s.session_id !== targetSessionId));
        return;
      }
      if (!res.ok) {
        throw new Error(`Could not load session (HTTP ${res.status})`);
      }

      const data = await res.json();
      const loadedId = String(data.session_id || targetSessionId);

      applyInterviewSession(loadedId, data);
      setHasUnreadNotes(false);
      setIsWorkspaceOpen(false);
      setIsScorecardOpen(false);

      if (typeof window !== "undefined" && window.innerWidth < 768) {
        setIsConversationsOpen(false);
      }
      navigate("arena");
      void fetchConversations();
    } catch (err) {
      setTurnError(err instanceof Error ? err.message : "Could not load conversation.");
    } finally {
      setResumingSessionId(null);
    }
  };

  // Arena deep links: `/arena/?session=<id>` reopens that interview, a bare
  // `/arena/` reopens the most recent local session, and a visitor with no saved
  // session is sent back to the lobby instead of an empty arena.
  const deepLinkCheckedRef = useRef(false);
  useEffect(() => {
    if (view !== "arena" || sessionId || isLoading || resumingSessionId || turnError) return;
    if (!deepLinkCheckedRef.current) {
      deepLinkCheckedRef.current = true;
      let candidate: string | null = null;
      if (typeof window !== "undefined") {
        candidate = new URLSearchParams(window.location.search).get("session");
        if (candidate) {
          window.history.replaceState({}, "", "/arena/");
        }
      }
      candidate = candidate || loadKnownSessionIds()[0] || null;
      if (candidate) {
        void resumeConversation(candidate);
        return;
      }
    }
    navigate("lobby");
  }, [view, sessionId, isLoading, resumingSessionId, turnError, navigate, resumeConversation]);

  const confirmRewind = async () => {
    if (!sessionId || !rewindTarget?.turnNumber) return;
    const targetTurn = rewindTarget.turnNumber;
    setIsRewinding(true);
    setTurnError(null);
    try {
      const headers = await buildSessionAuthHeaders();
      const res = await fetch(apiUrl(`/interview/${sessionId}/rewind`), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...headers,
        },
        body: JSON.stringify({ turn_count: targetTurn }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : `Could not rewind the conversation (HTTP ${res.status}).`
        );
      }
      const data: InterviewSessionPayload = await res.json();
      applyInterviewSession(sessionId, data);
      const rewoundText = rewindTarget.text || "";
      setRewindTarget(null);
      setInputMessage(rewoundText);
      setPendingAttachment(null);
      setLightboxImage(null);
      setQueuedQuestions([]);
      setHasUnreadNotes(false);
      void fetchTraces();
    } catch (err) {
      setTurnError(
        err instanceof Error ? err.message : "Could not rewind the conversation."
      );
    } finally {
      setIsRewinding(false);
    }
  };

  const createScorecardShare = async (): Promise<string> => {
    if (!sessionId) throw new Error("No completed session to share.");
    const headers = await buildSessionAuthHeaders();
    const res = await fetch(apiUrl(`/interview/${sessionId}/share`), {
      method: "POST",
      headers,
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(
        typeof data.detail === "string"
          ? data.detail
          : `Could not create a share link (HTTP ${res.status}).`
      );
    }
    const data = await res.json();
    const token = String(data.share_token || "");
    if (!token) throw new Error("The server did not return a share token.");
    return `${window.location.origin}/share/?token=${encodeURIComponent(token)}`;
  };

  const revokeScorecardShare = async (): Promise<void> => {
    if (!sessionId) return;
    const headers = await buildSessionAuthHeaders();
    const res = await fetch(apiUrl(`/interview/${sessionId}/share`), {
      method: "DELETE",
      headers,
    });
    if (!res.ok && res.status !== 404) {
      throw new Error(`Could not revoke the link (HTTP ${res.status}).`);
    }
  };

  const deleteConversation = async (targetSessionId: string) => {
    try {
      const headers = await buildSessionAuthHeaders();
      const res = await fetch(apiUrl(`/interview/${targetSessionId}`), {
        method: "DELETE",
        headers,
      });
      if (!res.ok && res.status !== 404 && res.status !== 403) {
        return;
      }
      forgetSessionId(targetSessionId);
      setConversations((prev) => prev.filter((s) => s.session_id !== targetSessionId));
      if (targetSessionId === sessionId) {
        activeAbortRef.current?.abort();
        setIsLoading(false);
        setSessionId(null);
        setMessages([]);
        setQueuedQuestions([]);
        setFinalScorecard(null);
        setLightboxImage(null);
        setSuggestedReplies([]);
        navigate("lobby");
      }
    } catch {
      // Non-fatal
    }
  };

  const updateSessionMetadata = async (
    targetSessionId: string,
    update: { title?: string | null; pinned?: boolean }
  ) => {
    const headers = await buildSessionAuthHeaders();
    const res = await fetch(apiUrl(`/interview/${targetSessionId}`), {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        ...headers,
      },
      body: JSON.stringify(update),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(
        typeof data.detail === "string"
          ? data.detail
          : `Could not update the conversation (HTTP ${res.status}).`
      );
    }
    const data = await res.json();
    setConversations((prev) =>
      [...prev]
        .map((item) =>
          item.session_id === targetSessionId
            ? {
                ...item,
                title: typeof data.title === "string" ? data.title : item.title,
                pinned: Boolean(data.pinned),
              }
            : item
        )
        .sort((a, b) => Number(b.pinned ?? false) - Number(a.pinned ?? false))
    );
  };

  const renameConversation = async (targetSessionId: string, title: string | null) => {
    await updateSessionMetadata(targetSessionId, { title });
  };

  const toggleConversationPin = async (targetSessionId: string, pinned: boolean) => {
    await updateSessionMetadata(targetSessionId, { pinned });
  };

  const activeProblemObj = problems.find((p) => p.id === selectedProblem) || problems[0];
  const displayBelt = BELTS[selectedBelt || activeProblemObj?.belt || "white"] || BELTS.white;
  const activeStageIdx = Math.max(
    0,
    STAGES.findIndex((s) => s.key === stage)
  );
  const ActiveAgentMeta = AGENTS[activeSpeaker] || AGENTS.analyst;

  const lastAssistantId = [...messages]
    .reverse()
    .find((m) => m.sender !== "candidate" && m.sender !== "system")?.id;

  const clientByok =
    capabilities.mode === "cloud" &&
    configData.credentialMode === "byok" &&
    (configData.apiKey.trim().length > 0 || configData.hasKey);
  const usageExempt = Boolean(usage?.exempt || clientByok);
  const quotaExhausted = Boolean(
    usage?.free_tier &&
      !usageExempt &&
      usage.turns_limit > 0 &&
      usage.turns_remaining <= 0
  );

  const traceForTurn = (turnNumber?: number) => {
    if (!sessionId || !turnNumber) return undefined;
    return traces.find(
      (trace) => trace.session_id === sessionId && trace.turn_number === turnNumber
    );
  };

  const openTraceForMessage = (message: ChatMessageItem) => {
    const trace = traceForTurn(message.turnNumber);
    if (!trace) return;
    setIsTraceOpen(true);
    void fetchTraceDetail(trace.trace_id);
  };

  const regenerateMessage = (message: ChatMessageItem) => {
    if (!sessionId || isLoading || message.turnNumber === undefined) return;
    const target = message.turnNumber;
    // Remove this turn's answers now; the regenerated reply is appended when the
    // stream completes. The candidate message and the pre-turn state stay intact.
    setMessages((prev) =>
      prev.filter(
        (item) =>
          !(
            item.turnNumber === target &&
            item.sender !== "candidate" &&
            item.sender !== "system"
          )
      )
    );
    void sendTurn("", "chat", undefined, target);
  };

  const sidebarNode = (fullHeight: boolean) => (
    <ConversationSidebar
      isOpen={isConversationsOpen}
      onClose={() => setIsConversationsOpen(false)}
      sessions={conversations}
      activeSessionId={sessionId}
      problems={problems}
      loadingSessionId={resumingSessionId}
      isRefreshing={isConversationsRefreshing}
      fullHeight={fullHeight}
      onSelectSession={(id) => void resumeConversation(id)}
      onDeleteSession={deleteConversation}
      onRenameSession={renameConversation}
      onTogglePin={toggleConversationPin}
      onNewConversation={() => {
        activeAbortRef.current?.abort();
        setIsLoading(false);
        setQueuedQuestions([]);
        setLightboxImage(null);
        if (view === "lobby" || (typeof window !== "undefined" && window.innerWidth < 768)) {
          setIsConversationsOpen(false);
        }
        navigate("lobby");
      }}
    />
  );

  return (
    <>
      {view === "lobby" ? (
        <div className="min-h-screen bg-obsidian flex overflow-x-hidden">
          {sidebarNode(true)}
          <div className="flex-1 min-w-0">
            <DojoLobby
              problems={problems}
              selectedProblem={selectedProblem}
              selectedBelt={selectedBelt}
              onSelectProblem={setSelectedProblem}
              onSelectBelt={setSelectedBelt}
              onEnterDojo={(probId, belt) => startInterview(probId, belt)}
              isStarting={isLoading}
              isConversationsOpen={isConversationsOpen}
              conversationCount={conversations.length}
              traceCount={traces.length}
              canViewHistory={canViewHistory}
              canViewTraces={canViewTraces}
              onOpenConversations={() => {
                setIsConversationsOpen((prev) => {
                  const next = !prev;
                  if (next) void fetchConversations();
                  return next;
                });
              }}
              onOpenConfig={() => setIsConfigOpen(true)}
              onOpenTraces={() => {
                setIsTraceOpen(true);
                void fetchTraces(true);
              }}
              onOpenGuide={() => setIsGuideOpen(true)}
              accountMenu={
                capabilities.auth_enabled ? (
                  <AccountMenu
                    user={authSession?.user ?? null}
                    size="md"
                    onOpenAuth={openAuth}
                    onSignOut={() => void handleSignOut()}
                  />
                ) : null
              }
            />
          </div>
        </div>
      ) : (
        <div className="h-screen max-h-screen bg-obsidian text-slate-100 flex flex-col overflow-hidden">
          {/* Minimalist Arena Top Bar */}
          <header className="h-14 px-4 sm:px-6 border-b border-white/[0.07] bg-obsidian/90 backdrop-blur-md flex items-center justify-between gap-4 shrink-0 z-20">
            {/* Left: Conversations + Back + Challenge Title + Quiet Belt Pill */}
            <div className="flex items-center gap-2 min-w-0">
              {canViewHistory && (
                <button
                  type="button"
                  onClick={() => {
                    setIsConversationsOpen((prev) => {
                      const next = !prev;
                      if (next) void fetchConversations();
                      return next;
                    });
                  }}
                  aria-label="Toggle Conversations"
                  className={`w-8 h-8 rounded-lg border flex items-center justify-center shrink-0 transition-colors ${
                    isConversationsOpen
                      ? "bg-white/[0.08] border-white/[0.16] text-white"
                      : "bg-transparent border-white/[0.07] text-slate-400 hover:text-slate-200 hover:bg-white/[0.04]"
                  }`}
                  title="Toggle Conversations"
                >
                  <PanelLeft className="w-4 h-4" />
                </button>
              )}

              <button
                type="button"
                onClick={() => {
                  activeAbortRef.current?.abort();
                  setIsLoading(false);
                  navigate("lobby");
                }}
                className="w-8 h-8 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-slate-100 flex items-center justify-center shrink-0 transition-colors"
                title="Back to Lobby"
              >
                <ArrowLeft className="w-4 h-4" />
              </button>

              <span className="text-sm font-semibold text-slate-100 truncate">
                {activeProblemObj?.title}
              </span>

              <span
                className={`hidden sm:inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border shrink-0 ${displayBelt.pill}`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${displayBelt.dot}`} />
                <span>{displayBelt.label}</span>
              </span>

              <span
                title={STAGES[activeStageIdx]?.hint}
                className="lg:hidden inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium bg-white/[0.06] border border-white/[0.1] text-slate-200 shrink-0"
              >
                <span className="w-1.5 h-1.5 rounded-full bg-torii" />
                <span>{STAGES[activeStageIdx]?.label}</span>
                <span className="font-mono text-[10px] text-slate-400">
                  {activeStageIdx + 1}/{STAGES.length}
                </span>
              </span>
            </div>

            {/* Center: Whisper-Clean 4-Stage Pipeline */}
            <nav
              aria-label="Interview stage progression"
              className="hidden lg:flex items-center gap-1.5"
            >
              {STAGES.map((s, idx) => {
                const isDone = idx < activeStageIdx;
                const isCurrent = idx === activeStageIdx;
                return (
                  <React.Fragment key={s.key}>
                    <div
                      title={s.hint}
                      className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs transition-all duration-300 ${
                        isCurrent
                          ? "bg-white/[0.07] text-white font-medium border border-white/[0.12]"
                          : isDone
                            ? "text-bamboo/90"
                            : "text-slate-600"
                      }`}
                    >
                      {isDone ? (
                        <Check className="w-3 h-3 text-bamboo" />
                      ) : isCurrent ? (
                        <span className="w-1.5 h-1.5 rounded-full bg-torii animate-dojo-breathe" />
                      ) : null}
                      <span>{s.label}</span>
                    </div>
                    {idx < STAGES.length - 1 && (
                      <div
                        className={`w-4 h-px transition-colors duration-300 ${
                          idx < activeStageIdx ? "bg-bamboo/40" : "bg-white/[0.08]"
                        }`}
                      />
                    )}
                  </React.Fragment>
                );
              })}
            </nav>

            {/* Right: Quiet On-Demand Tools */}
            <div className="flex items-center gap-1.5 shrink-0">
              {finalScorecard && (
                <button
                  type="button"
                  onClick={() => setIsScorecardOpen(true)}
                  className="h-8 px-3 rounded-lg bg-bamboo/15 hover:bg-bamboo/25 border border-bamboo/35 text-xs font-medium text-bamboo flex items-center gap-1.5 transition-colors animate-dojo-scale-in"
                >
                  <Award className="w-3.5 h-3.5" />
                  <span>Scorecard</span>
                </button>
              )}

              <span
                title="Completed turns in this session"
                className="hidden sm:inline-block font-mono text-[11px] text-slate-500 px-2 tabular-nums"
              >
                Turn {turnCount}
              </span>

              <button
                type="button"
                onClick={() => {
                  setIsWorkspaceOpen((prev) => !prev);
                  setHasUnreadNotes(false);
                }}
                className={`relative h-8 px-2.5 rounded-lg border text-xs flex items-center gap-1.5 transition-colors ${
                  isWorkspaceOpen
                    ? "bg-white/[0.08] border-white/[0.16] text-white"
                    : "bg-transparent border-white/[0.07] text-slate-400 hover:text-slate-200 hover:bg-white/[0.04]"
                }`}
                title="Toggle Whiteboard & Discovered Notes"
              >
                <PanelRight className="w-3.5 h-3.5" />
                <span className="hidden md:inline">Workspace</span>
                {hasUnreadNotes && !isWorkspaceOpen && (
                  <span className="w-1.5 h-1.5 rounded-full bg-bamboo absolute -top-0.5 -right-0.5" />
                )}
              </button>

              {canViewTraces && (
                <button
                  type="button"
                  onClick={() => {
                    setIsTraceOpen(true);
                    void fetchTraces(true);
                  }}
                  className="w-8 h-8 rounded-lg border border-white/[0.07] hover:bg-white/[0.05] text-slate-400 hover:text-slate-200 flex items-center justify-center transition-colors"
                  title="Execution Traces"
                >
                  <Activity className="w-3.5 h-3.5" />
                </button>
              )}

              <button
                type="button"
                onClick={() => setIsGuideOpen(true)}
                aria-label="Guide"
                className="w-8 h-8 rounded-lg border border-white/[0.07] hover:bg-white/[0.05] text-slate-400 hover:text-slate-200 flex items-center justify-center transition-colors"
                title="How DesignDojo works"
              >
                <HelpCircle className="w-3.5 h-3.5" />
              </button>

              <button
                type="button"
                onClick={() => setIsConfigOpen(true)}
                aria-label="Settings"
                className="w-8 h-8 rounded-lg border border-white/[0.07] hover:bg-white/[0.05] text-slate-400 hover:text-slate-200 flex items-center justify-center transition-colors"
                title="Settings"
              >
                <Settings className="w-3.5 h-3.5" />
              </button>

              <button
                type="button"
                onClick={() => startInterview(selectedProblem, selectedBelt)}
                className="hidden sm:flex w-8 h-8 rounded-lg border border-white/[0.07] hover:bg-white/[0.05] text-slate-400 hover:text-slate-200 items-center justify-center transition-colors"
                title="Restart Session"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>

              {capabilities.auth_enabled && (
                <AccountMenu
                  user={authSession?.user ?? null}
                  saveProgress={!authSession && Boolean(sessionId)}
                  onOpenAuth={openAuth}
                  onSignOut={() => void handleSignOut()}
                />
              )}
            </div>
          </header>

          {/* Main Split Container (Non-blocking Left Sidebar + Calm Stream + Right Workspace Drawer) */}
          <div className="flex-1 flex overflow-hidden min-h-0">
            {sidebarNode(false)}
            <main className="flex-1 flex flex-col min-w-0 bg-obsidian">
              {/* Quiet Panel Presence Row (Click any specialist to @mention) */}
              <div className="px-4 sm:px-6 py-2.5 border-b border-white/[0.05] flex items-center justify-center gap-1.5 overflow-x-auto shrink-0">
                <span className="hidden md:inline text-[11px] text-slate-500 mr-1 shrink-0">
                  Direct:
                </span>
                {PANEL_AGENT_IDS.map((id) => {
                  const agent = AGENTS[id];
                  const Icon = agent.icon;
                  const isCurrent = activeSpeaker === id;
                  return (
                    <button
                      key={id}
                      type="button"
                      disabled={isLoading || id === "moderator"}
                      onClick={() => {
                        if (agent.mention && !inputMessage.includes(agent.mention)) {
                          setInputMessage((prev) =>
                            `${agent.mention} ${prev}`.trimStart()
                          );
                        }
                      }}
                      title={
                        id === "moderator"
                          ? `${agent.name} — ${agent.focus}`
                          : `Click to address ${agent.mention}`
                      }
                      className={`h-7 px-2.5 rounded-full text-[11px] border flex items-center gap-1.5 shrink-0 transition-all duration-200 ${
                        isCurrent
                          ? `${agent.activePillClass} font-medium`
                          : "border-transparent text-slate-500 opacity-55 hover:opacity-100 hover:bg-white/[0.04]"
                      }`}
                    >
                      <Icon className="w-3 h-3" />
                      <span className="hidden sm:inline">{agent.shortName}</span>
                    </button>
                  );
                })}
              </div>

              {/* Persistent Demo Banner (seeded session, never a real candidate run) */}
              {demoStage && (
                <div className="px-4 sm:px-6 pt-3 shrink-0">
                  <div className="max-w-3xl mx-auto px-4 py-2 rounded-xl bg-amber-500/[0.08] border border-amber-500/35 flex items-center gap-2.5 text-xs text-amber-200">
                    <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                    <span>
                      DEMO — seeded at the &apos;{demoStage}&apos; fixture; not a real candidate
                      run.
                    </span>
                  </div>
                </div>
              )}

              {/* Active Chaos / Outage Alert Banner (Only visible during Skeptic outage drills) */}
              {activeScenario && (
                <div className="px-4 sm:px-6 pt-3 shrink-0 animate-dojo-fade-up">
                  <div className="max-w-3xl mx-auto px-4 py-2.5 rounded-xl bg-kumite/10 border border-kumite/40 animate-kumite-pulse flex items-center gap-2.5 text-xs text-rose-200">
                    <AlertTriangle className="w-4 h-4 text-kumite shrink-0" />
                    <span className="font-medium">Active Chaos Drill:</span>
                    <span className="text-rose-300/90 truncate">{activeScenario}</span>
                  </div>
                </div>
              )}

              {/* Focused Dialogue Stream */}
              <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-6">
                <div className="max-w-3xl mx-auto space-y-6">
                  {messages.map((m) => {
                    if (m.sender === "system") {
                      return (
                        <div
                          key={m.id}
                          className="flex items-center gap-3 py-2 animate-dojo-fade-in"
                        >
                          <div className="flex-1 h-px bg-white/[0.07]" />
                          <span className="text-[11px] font-mono uppercase tracking-wider text-slate-500">
                            {m.text}
                          </span>
                          <div className="flex-1 h-px bg-white/[0.07]" />
                        </div>
                      );
                    }

                    const isCandidate = m.sender === "candidate";
                    const agent = AGENTS[m.sender] || AGENTS.analyst;
                    const Icon = agent.icon;

                    if (isCandidate) {
                      return (
                        <div
                          key={m.id}
                          className="group flex flex-col items-end gap-1 min-w-0 animate-dojo-fade-up"
                        >
                          <div className="max-w-[82%] sm:max-w-[72%] min-w-0 px-4 py-3 rounded-2xl rounded-br-md bg-elevated/90 border border-white/[0.09] text-sm text-slate-100 leading-relaxed break-words [overflow-wrap:anywhere] overflow-hidden">
                            {m.attachments?.length ? (
                              <div className="mb-2 flex flex-wrap gap-1.5">
                                {m.attachments.map((file) => (
                                  <ChatAttachmentPreview
                                    key={
                                      file.attachment_id ??
                                      `${file.name}-${file.media_type}`
                                    }
                                    sessionId={sessionId}
                                    attachment={file}
                                    onPreview={setLightboxImage}
                                    authKey={authSession?.user?.user_id ?? "guest"}
                                  />
                                ))}
                              </div>
                            ) : null}
                            <MessageText text={m.text} />
                          </div>
                          <div className="h-6 flex items-center opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100">
                            <MessageActions
                              markdown={m.text}
                              canRegenerate={false}
                              canViewTrace={false}
                              canRewind={
                                !isLoading &&
                                !isRewinding &&
                                !finalScorecard &&
                                (m.turnNumber ?? 0) >= 2
                              }
                              onRegenerate={() => undefined}
                              onViewTrace={() => undefined}
                              onRewind={() => {
                                setTurnError(null);
                                setRewindTarget(m);
                              }}
                            />
                          </div>
                        </div>
                      );
                    }

                    const guard = m.outputGuard;
                    const guardViolations = guard
                      ? Array.from(
                          new Set([...(guard.initial_violations || []), ...(guard.violations || [])])
                        )
                      : [];
                    const guardIntervened = Boolean(
                      guard && (guard.repaired || guard.retries_used > 0 || guardViolations.length > 0)
                    );

                    return (
                      <article
                        key={m.id}
                        className="group flex items-start gap-3.5 animate-dojo-fade-up"
                      >
                        <div
                          className={`w-8 h-8 rounded-xl border flex items-center justify-center shrink-0 mt-0.5 ${agent.crestClass}`}
                        >
                          <Icon className="w-4 h-4" />
                        </div>

                        <div className="flex-1 min-w-0">
                          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 mb-1.5">
                            <span className="text-xs font-semibold text-slate-200">
                              {agent.name}
                            </span>
                            {m.turnMetrics && (
                              <span
                                className="inline-flex items-center gap-1.5 text-[10px] font-mono text-slate-500 tabular-nums"
                                title={`Context: ${m.turnMetrics.context_estimated ? "~" : ""}${m.turnMetrics.context_tokens.toLocaleString()} tok · Output: ${m.turnMetrics.completion_tokens.toLocaleString()} tok · Turn: ${(m.turnMetrics.duration_ms / 1000).toFixed(2)}s${m.turnMetrics.model ? ` · ${m.turnMetrics.model}` : ""}`}
                              >
                                {m.turnMetrics.tokens_per_sec > 0 && (
                                  <>
                                    <span className="text-slate-400">
                                      {m.turnMetrics.tokens_per_sec.toFixed(1)} tok/s
                                    </span>
                                    <span>·</span>
                                  </>
                                )}
                                <span>{(m.turnMetrics.duration_ms / 1000).toFixed(1)}s</span>
                                {m.turnMetrics.jev_invoked && (
                                  <span className="text-bamboo/85">
                                    · Jev {Math.round(m.turnMetrics.jev_latency_ms || 0)}ms
                                  </span>
                                )}
                              </span>
                            )}
                            <div className="ml-auto flex items-center gap-1.5">
                              <span className="text-[10px] font-mono text-slate-600">
                                {m.timestamp}
                              </span>
                              <div className="opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100">
                                <MessageActions
                                  markdown={m.text}
                                  canRegenerate={
                                    !isLoading &&
                                    !finalScorecard &&
                                    m.id === lastAssistantId &&
                                    (m.turnNumber ?? 0) > 1
                                  }
                                  canViewTrace={Boolean(traceForTurn(m.turnNumber))}
                                  onRegenerate={() => regenerateMessage(m)}
                                  onViewTrace={() => openTraceForMessage(m)}
                                />
                              </div>
                            </div>
                          </div>

                          <div
                            className={`pl-3.5 border-l-2 ${agent.messageBorder} text-sm text-slate-200 leading-[1.7] break-words [overflow-wrap:anywhere]`}
                          >
                            <MessageText text={m.text} />
                          </div>

                          {m.llmError ? (
                            <div className="mt-2 ml-3.5 inline-flex flex-wrap items-center gap-1.5 px-2.5 py-1 rounded-lg bg-kumite/10 border border-kumite/35 text-[10px] font-mono text-rose-200">
                              <AlertTriangle className="w-3 h-3 text-kumite shrink-0" />
                              <span>Model unreachable — offline fallback used</span>
                              <span className="px-1.5 py-0.2 rounded bg-obsidian/70 border border-white/[0.08] text-slate-300">
                                {m.llmError.kind}
                              </span>
                              <span className="text-slate-400 normal-case">
                                {m.llmError.message}
                              </span>
                            </div>
                          ) : diagnosticsEnabled && guard && guardIntervened ? (
                            <div className="mt-2 ml-3.5 inline-flex flex-wrap items-center gap-1.5 px-2.5 py-1 rounded-lg bg-torii/10 border border-torii/30 text-[10px] font-mono text-amber-200">
                              <ShieldAlert className="w-3 h-3 text-torii shrink-0" />
                              <span>
                                {guard.repaired
                                  ? "OutputGuard Fallback Applied"
                                  : `OutputGuard Rescued (${guard.retries_used} retry)`}
                              </span>
                              {guardViolations.slice(0, 4).map((v) => (
                                <span
                                  key={v}
                                  className="px-1.5 py-0.2 rounded bg-obsidian/70 border border-white/[0.08] text-slate-300"
                                >
                                  {v}
                                </span>
                              ))}
                            </div>
                          ) : null}
                        </div>
                      </article>
                    );
                  })}

                  {/* Subtle Waiting State */}
                  {isLoading && (
                    <WaitingAnswerCard
                      agent={ActiveAgentMeta}
                      elapsedSeconds={elapsedSeconds}
                      detail={agentStatusDetail}
                      onStop={stopGenerating}
                    />
                  )}

                  {/* Honest Error State with 1-Click Retry */}
                  {turnError && !isLoading && (
                    <div className="p-3.5 rounded-xl bg-kumite/10 border border-kumite/30 flex items-center justify-between gap-3 text-xs text-rose-200 animate-dojo-fade-up">
                      <span>{turnError}</span>
                      {lastTurnPayloadRef.current && (
                        <button
                          type="button"
                          onClick={() => {
                            const last = lastTurnPayloadRef.current;
                            if (last) {
                              sendTurn(
                                last.text,
                                last.action,
                                last.clientTurnId,
                                last.regenerateTurn,
                                last.attachments
                              );
                            }
                          }}
                          className="px-3 py-1 rounded-lg bg-white/10 hover:bg-white/15 text-white font-medium shrink-0 transition-colors"
                        >
                          Retry
                        </button>
                      )}
                    </div>
                  )}

                  {/* Subtle Scorecard Reveal Card When Wrap-Up Completes */}
                  {finalScorecard && !isLoading && (
                    <div className="pt-2 animate-dojo-fade-up">
                      <button
                        type="button"
                        onClick={() => setIsScorecardOpen(true)}
                        className="w-full p-4 rounded-2xl bg-tatami hover:bg-elevated border border-bamboo/30 flex items-center justify-between gap-4 transition-all duration-200 group"
                      >
                        <div className="flex items-center gap-3">
                          <div className="w-9 h-9 rounded-xl bg-bamboo/15 border border-bamboo/30 flex items-center justify-center text-bamboo">
                            <Award className="w-4 h-4" />
                          </div>
                          <div className="text-left">
                            <p className="text-sm font-semibold text-white">
                              Belt Evaluation Ready
                            </p>
                            <p className="text-xs text-slate-400">
                              Open your scorecard and verbatim transcript receipts
                            </p>
                          </div>
                        </div>
                        <span className="font-mono text-sm font-bold text-bamboo">
                          {finalScorecard.total_score}/100
                        </span>
                      </button>
                    </div>
                  )}

                  <div ref={messagesEndRef} />
                </div>
              </div>

              {/* Read-Only Completion Footer vs Active Composer */}
              {finalScorecard ? (
                <div className="px-4 sm:px-6 pb-5 pt-2 shrink-0">
                  <div className="max-w-3xl mx-auto px-4 py-3 rounded-2xl bg-tatami/85 border border-white/[0.08] flex flex-wrap items-center justify-between gap-3 text-xs">
                    <div className="flex items-center gap-2 text-slate-300">
                      <Award className="w-4 h-4 text-bamboo shrink-0" />
                      <span>
                        Session completed (
                        <strong className="text-white font-semibold capitalize">
                          {finalScorecard.belt} Belt · {finalScorecard.total_score}/100
                        </strong>
                        ) — read-only review.
                      </span>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => setIsScorecardOpen(true)}
                        className="h-8 px-3 rounded-xl bg-white/[0.06] hover:bg-white/[0.1] border border-white/[0.1] text-slate-100 font-medium transition-colors"
                      >
                        View Scorecard
                      </button>
                      <button
                        type="button"
                        disabled={isLoading}
                        onClick={() => startInterview(selectedProblem, selectedBelt)}
                        className="h-8 px-3.5 rounded-xl bg-torii hover:bg-orange-500 disabled:opacity-50 text-white font-semibold transition-colors"
                      >
                        Practice Again
                      </button>
                    </div>
                  </div>
                </div>
              ) : quotaExhausted && usage ? (
                <QuotaExhaustedCard
                  limit={usage.turns_limit}
                  resetAt={usage.reset_at}
                  onUseByok={() => setIsConfigOpen(true)}
                  onUpgrade={() => {
                    setPkceNotice(
                      "Upgrade plans are coming soon — BYOK keeps you moving today."
                    );
                    setIsConfigOpen(true);
                  }}
                />
              ) : (
                <>
                  {sessionId && !isStageGuideDismissed && (
                    <div className="px-4 sm:px-6 shrink-0">
                      <div className="max-w-3xl mx-auto">
                        <StageGuideStrip
                          stage={stage}
                          onDismiss={handleDismissStageGuide}
                          onOpenGuide={() => setIsGuideOpen(true)}
                        />
                      </div>
                    </div>
                  )}
                  {usage && usage.free_tier && !usageExempt && (
                    <div className="px-4 sm:px-6 shrink-0">
                      <div className="max-w-3xl mx-auto">
                        <UsageMeter
                          remaining={usage.turns_remaining}
                          limit={usage.turns_limit}
                          resetAt={usage.reset_at}
                        />
                      </div>
                    </div>
                  )}
                  <ChatComposer
                    value={inputMessage}
                    onChange={setInputMessage}
                    onSend={sendTurn}
                    disabled={!sessionId}
                    busy={isLoading}
                    queued={queuedQuestions}
                    onRemoveQueued={(index) =>
                      setQueuedQuestions((prev) => prev.filter((_, i) => i !== index))
                    }
                    stage={stage}
                    needsProvisionalConfirm={needsProvisionalConfirm}
                    suggestions={suggestedReplies}
                    attachment={pendingAttachment}
                    onAttachmentChange={setPendingAttachment}
                    onPreviewAttachment={setLightboxImage}
                    contextTokens={latestMetrics?.context_tokens}
                    sessionTokensUsed={latestMetrics?.session_tokens_used}
                    maxSessionTokens={latestMetrics?.max_session_tokens}
                    contextMessages={latestMetrics?.context_messages}
                    compactionCount={latestMetrics?.compaction_count}
                  />
                </>
              )}
            </main>

            {/* Collapsible Right Workspace Drawer (Closed by Default on Clarifying) */}
            <WorkspaceDrawer
              isOpen={isWorkspaceOpen}
              onClose={() => setIsWorkspaceOpen(false)}
              tab={workspaceTab}
              onTabChange={setWorkspaceTab}
              whiteboard={whiteboard}
              onChangeWhiteboard={setWhiteboard}
              whiteboardGraph={whiteboardGraph}
              componentsMentioned={componentsMentioned}
              requirements={requirements}
              designDoc={designDoc}
              coverage={coverage}
              coverageTopics={coverageTopics}
              stage={stage}
              activeScenario={activeScenario}
              onAttachDiagram={(image) => {
                setPendingAttachment(image);
                setInputMessage((prev) =>
                  prev.trim() ? prev : "Here's my architecture diagram — please review it."
                );
              }}
            />
          </div>
        </div>
      )}

      {/* Modals & Drawers */}
      {rewindTarget?.turnNumber !== undefined && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="rewind-title"
        >
          <div className="w-full max-w-md rounded-2xl border border-white/[0.08] bg-[#0b0f18] p-5 shadow-2xl animate-dojo-fade-up">
            <div className="flex items-start gap-3">
              <div className="w-9 h-9 rounded-xl bg-torii/15 border border-torii/30 flex items-center justify-center shrink-0">
                <Undo2 className="w-4 h-4 text-amber-300" />
              </div>
              <div className="min-w-0">
                <h2
                  id="rewind-title"
                  className="text-sm font-semibold text-slate-100"
                >
                  Rewind to turn {rewindTarget.turnNumber}?
                </h2>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                  This restores the requirements, whiteboard and design doc from
                  before your answer, then you can answer that turn differently.
                  {turnCount > rewindTarget.turnNumber
                    ? ` Turns ${rewindTarget.turnNumber}–${turnCount} of this branch will be discarded.`
                    : " Your latest answer will be replaced."}
                </p>
              </div>
            </div>

            {turnError && (
              <p className="mt-3 rounded-lg border border-kumite/35 bg-kumite/10 px-3 py-2 text-xs text-rose-200">
                {turnError}
              </p>
            )}

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRewindTarget(null)}
                disabled={isRewinding}
                className="px-3 py-2 rounded-lg border border-white/[0.08] text-xs font-medium text-slate-300 hover:bg-white/[0.05] disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void confirmRewind()}
                disabled={isRewinding}
                className="px-3 py-2 rounded-lg bg-torii/20 border border-torii/45 text-xs font-semibold text-amber-200 hover:bg-torii/30 disabled:opacity-50"
              >
                {isRewinding ? "Rewinding…" : "Rewind & re-answer"}
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfigModal
        isOpen={isConfigOpen}
        onClose={handleCloseConfig}
        capabilities={capabilities}
        configData={configData}
        providerDefaults={providerDefaults}
        onChange={handleConfigChange}
        onSave={saveConfig}
        onFetchModels={fetchProviderModels}
        onClearKeys={clearCloudKeys}
        onConnectOpenRouter={handleConnectOpenRouter}
        onTestJev={testJevConnection}
        sshStatus={sshStatus}
        onRefreshSsh={fetchSshStatus}
        onConnectSsh={connectSshTunnel}
        onDisconnectSsh={disconnectSshTunnel}
        saved={configSaved}
        errorMessage={configError}
        pkceNotice={pkceNotice}
        diagnosticsEnabled={diagnosticsEnabled}
        onDiagnosticsChange={handleDiagnosticsChange}
      />

      <TraceDrawer
        isOpen={isTraceOpen}
        onClose={() => setIsTraceOpen(false)}
        traces={traces}
        traceStats={traceStats}
        selectedTraceId={selectedTraceId}
        selectedTraceDetail={selectedTraceDetail}
        isLoadingDetail={isTraceLoading}
        onSelectTrace={fetchTraceDetail}
        onRefresh={() => void fetchTraces(true)}
        onClearAll={clearAllTraces}
      />

      <ScorecardModal
        scorecard={finalScorecard}
        problemTitle={activeProblemObj?.title || "System Design Challenge"}
        isOpen={isScorecardOpen}
        onClose={() => setIsScorecardOpen(false)}
        onReturnLobby={() => {
          setIsScorecardOpen(false);
          navigate("lobby");
        }}
        onCreateShareLink={sessionId ? createScorecardShare : undefined}
        onRevokeShareLink={sessionId ? revokeScorecardShare : undefined}
      />

      {capabilities.auth_enabled && (
        <AuthModal
          isOpen={isAuthOpen}
          initialMode={authMode}
          onClose={() => setIsAuthOpen(false)}
          onAuthenticated={handleAuthenticated}
        />
      )}

      {authNotice && (
        <div className="fixed bottom-28 left-1/2 -translate-x-1/2 z-[90] max-w-[calc(100vw-2rem)] px-4 py-2.5 rounded-xl bg-[#0d111a] border border-white/[0.12] text-xs text-slate-200 shadow-[0_18px_50px_rgba(0,0,0,0.55)] flex items-center gap-2 animate-dojo-fade-up">
          <Check className="w-3.5 h-3.5 text-bamboo shrink-0" />
          <span>{authNotice}</span>
        </div>
      )}

      <WelcomeGuideModal
        isOpen={isGuideOpen}
        inSession={view === "arena" && Boolean(sessionId)}
        deploymentMode={capabilities.mode}
        needsLocalSetup={capabilities.mode === "local" && !configData.hasKey}
        starterProblemId="url-shortener"
        starterProblemTitle="URL Shortener"
        isStarting={isLoading}
        onClose={handleCloseGuide}
        onStartStarter={(problemId) => {
          saveOnboardingSeen(true);
          setIsGuideOpen(false);
          setSelectedProblem(problemId);
          setSelectedBelt("");
          void startInterview(problemId, "");
        }}
        onOpenSettings={() => setIsConfigOpen(true)}
      />

      <AttachmentLightbox
        image={lightboxImage}
        onClose={() => setLightboxImage(null)}
      />
    </>
  );
}
