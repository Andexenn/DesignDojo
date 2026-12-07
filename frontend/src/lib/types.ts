export type AgentId = "moderator" | "analyst" | "architect" | "skeptic" | "hiring_manager";
export type MessageSender = AgentId | "candidate" | "system";
export type StageKey = "CLARIFYING" | "HIGH_LEVEL" | "DEEP_DIVE" | "WRAP_UP";
export type TurnAction = "chat" | "request_wrap_up" | "confirm_provisional" | "advance_stage";

export interface ProblemMeta {
  id: string;
  title: string;
  belt: string;
  floor_belt?: string;
  ceiling_belt?: string;
  belt_range?: { floor: string; ceiling: string };
  difficulty: string;
  prompt: string;
}

export interface OutputGuardSummary {
  passed: boolean;
  repaired: boolean;
  violations: string[];
  initial_violations: string[];
  question_count: number;
  word_count: number;
  retries_used: number;
}

export interface LlmErrorSummary {
  kind: string;
  message: string;
  provider?: string;
  model?: string;
}

export interface TurnMetricsSummary {
  duration_ms: number;
  llm_latency_ms?: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  context_tokens: number;
  context_estimated?: boolean;
  tokens_per_sec: number;
  session_tokens_used: number;
  max_session_tokens: number;
  context_messages: number;
  total_messages: number;
  compaction_count: number;
  model?: string;
  jev_invoked?: boolean;
  jev_latency_ms?: number;
}

export interface ImageAttachment {
  name: string;
  media_type: string;
  data_url: string;
  file?: File;
  size_bytes?: number;
}

export interface AttachmentRef {
  name: string;
  media_type: string;
  attachment_id?: string | null;
  object_key?: string | null;
  size_bytes?: number | null;
}

/** Any diagram that the full-resolution preview modal can open. */
export interface PreviewableImage {
  src: string;
  name: string;
  media_type: string;
  size_bytes?: number | null;
}

export interface ChatMessageItem {
  id: string;
  sender: MessageSender;
  text: string;
  timestamp: string;
  stage?: StageKey;
  outputGuard?: OutputGuardSummary;
  llmError?: LlmErrorSummary;
  turnMetrics?: TurnMetricsSummary;
  turnNumber?: number;
  attachments?: AttachmentRef[];
}

export interface RequirementsSnapshot {
  functional: string[];
  nonFunctional: string[];
  scaleEstimates: string[];
}

export interface DesignDocItem {
  text: string;
  turn: number;
}

export interface DesignDocApi {
  method: string;
  path: string;
  purpose: string;
  turn: number;
}

export interface DesignDocEntity {
  name: string;
  fields: string[];
  relationships: string[];
  turn: number;
}

export interface DesignDocTradeoff {
  topic: string;
  decision: string;
  turn: number;
}

export interface DesignDoc {
  functional: DesignDocItem[];
  non_functional: DesignDocItem[];
  capacity: DesignDocItem[];
  apis: DesignDocApi[];
  data_model: DesignDocEntity[];
  tradeoffs: DesignDocTradeoff[];
  updated_at_turn: number;
}

export interface GraphNode {
  id: string;
  label: string;
  category: string;
}

export interface GraphEdge {
  source: string;
  target: string;
  label?: string;
}

export interface WhiteboardGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface CoverageTopic {
  topic: string;
  covered: boolean;
  turn_covered?: number | null;
  evidence_quote?: string;
}

export interface EvidenceItem {
  rubric: string;
  quote: string;
  turn: number;
}

export interface ScorecardDimension {
  score: number;
  weight: number;
  feedback: string;
}

export interface ScorecardResult {
  total_score: number;
  belt: string;
  status: string;
  app_version?: string;
  problem_hash?: string;
  dimensions: Record<string, ScorecardDimension>;
  evidence: EvidenceItem[];
  strengths: string[];
  weaknesses: string[];
}

export interface SharedScorecardDimension {
  score: number;
  weight: number;
  feedback: string;
}

export interface SharedScorecardEvidence {
  rubric: string;
  turn: number;
  quote: string;
}

export interface SharedScorecard {
  kata: string;
  title: string;
  belt: string;
  total_score: number;
  status: string;
  dimensions: Record<string, SharedScorecardDimension>;
  strengths: string[];
  weaknesses: string[];
  evidence: SharedScorecardEvidence[];
}

export interface InterviewStatePayload {
  problem: string;
  stage: StageKey;
  turnCount: number;
  requirements?: RequirementsSnapshot;
  designDoc?: DesignDoc;
  whiteboard?: string;
  whiteboardGraph?: WhiteboardGraph;
  componentsMentioned?: string[];
  activeScenario?: string | null;
  coverage?: Record<string, CoverageTopic>;
  coverage_topics?: string[];
  speakingTurns?: Record<string, number>;
  finalScorecard?: ScorecardResult | null;
  lastSpeaker?: AgentId;
  route?: Record<string, unknown>;
  target_belt?: string | null;
  session_belt_floor?: string;
  session_belt_ceiling?: string | null;
  demo_stage?: string | null;
  exitCriteria?: Record<string, boolean>;
  sessionTokensUsed?: number;
  budgetDegraded?: boolean;
  messages?: Array<{
    role?: string;
    sender?: string;
    content?: string;
    original_content?: string | null;
    timestamp?: string;
    attachments?: AttachmentRef[];
  }>;
  memory?: {
    summary?: string;
    compacted_up_to_index?: number;
    compaction_count?: number;
  };
}

export interface TurnResponsePayload {
  session_id: string;
  speaker: AgentId;
  response: string;
  state: InterviewStatePayload;
}

export interface SessionCheckpoint {
  turn_count: number;
  stage: StageKey;
  created_at: string;
}

export interface InterviewSessionPayload {
  session_id: string;
  state: InterviewStatePayload;
  checkpoints?: SessionCheckpoint[];
}

export interface SessionSummaryItem {
  session_id: string;
  problem_id: string;
  kata?: string;
  title?: string;
  stage: string;
  turn_count: number;
  updated_at: string;
  completed: boolean;
  score?: number | null;
  belt?: string | null;
  preview: string;
  message_count: number;
  pinned?: boolean;
}

export interface UsageSnapshot {
  free_tier: boolean;
  exempt: boolean;
  reset_at: number;
  turns_limit: number;
  turns_used: number;
  turns_remaining: number;
  sessions_limit: number;
  sessions_used: number;
  sessions_remaining: number;
  tokens_limit: number;
  tokens_used: number;
  tokens_remaining: number | null;
}

export interface TraceSummary {
  trace_id: string;
  session_id: string;
  turn_number: number;
  problem_id: string;
  stage: string;
  created_at: string;
  duration_ms: number;
  status: string;
  active_speaker: string;
  model: string;
  provider: string;
  total_tokens: number;
  prompt_tokens: number;
  completion_tokens: number;
  user_message: string;
  response_preview: string;
}

export interface SpanEvent {
  timestamp: string;
  name: string;
  attributes: Record<string, unknown>;
}

export interface SpanDetail {
  span_id: string;
  trace_id: string;
  parent_span_id?: string | null;
  name: string;
  start_time: string;
  end_time?: string;
  duration_ms: number;
  status: string;
  error_message?: string;
  attributes: Record<string, unknown>;
  events: SpanEvent[];
}

export interface TraceDetail extends TraceSummary {
  spans: SpanDetail[];
  error_message?: string;
}

export interface TraceStats {
  total_traces: number;
  error_count: number;
  success_rate: number;
  avg_duration_ms: number;
  total_tokens: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  guard_turns?: number;
  guard_rescued_turns?: number;
  guard_rescue_rate?: number;
  guard_violations?: Record<string, number>;
  speakers: Record<string, number>;
  providers: Record<string, number>;
  db_location: string;
}

export interface DeploymentCapabilities {
  mode: "local" | "cloud";
  auth_enabled: boolean;
  config_persistence_allowed: boolean;
  ollama_supported: boolean;
  ssh_tunnel_supported: boolean;
  free_tier_available: boolean;
  openrouter_oauth: boolean;
  free_tier_turns_per_hour: number;
  free_tier_sessions_per_hour: number;
  free_tier_tokens_per_hour: number;
}

export interface SshTunnelStatus {
  connected: boolean;
  pid?: number | null;
  host: string;
  user?: string;
  port?: number | null;
  identity_file?: string;
  local_port: number;
  remote_host: string;
  remote_port: number;
  local_base_url: string;
  local_origin_url: string;
  error?: string | null;
  ssh_available: boolean;
  config_hosts: string[];
}

export interface SshTunnelConnectPayload {
  host: string;
  local_port: number;
  remote_host: string;
  remote_port: number;
  identity_file?: string;
}

export type TaskModelRole = "analyzer" | "interviewer" | "vision";

export interface TaskModelOverrideState {
  provider: string;
  model: string;
  baseUrl: string;
  apiKey: string;
  hasKey: boolean;
  maskedKey: string;
  clearApiKey?: boolean;
}

export interface ProviderConfigState {
  credentialMode: "free_tier" | "byok";
  provider: string;
  model: string;
  baseUrl: string;
  apiKey: string;
  hasKey: boolean;
  maskedKey: string;
  llmDisableThinking: boolean;
  taskModels: Record<TaskModelRole, TaskModelOverrideState>;
  jevEnabled: boolean;
  jevMode: "off" | "active" | "shadow";
  jevStrategy: "selective" | "always";
  jevBaseUrl: string;
  jevApiKey: string;
  jevHasKey: boolean;
  jevMaskedKey: string;
}

export interface ProviderModelItem {
  id: string;
  owned_by: string;
  status: string;
  context_length?: number | null;
}

export interface ProviderModelsResult {
  ok: boolean;
  provider: string;
  base_url: string;
  models: ProviderModelItem[];
  source: string;
  error?: string | null;
}

export interface JevHealthResult {
  ok: boolean;
  status: string;
  device?: string;
  rss_gib?: number | null;
  duration_ms?: number;
  error?: string | null;
}
