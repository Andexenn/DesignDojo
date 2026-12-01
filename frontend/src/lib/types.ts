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

export interface ChatMessageItem {
  id: string;
  sender: MessageSender;
  text: string;
  timestamp: string;
  stage?: StageKey;
  outputGuard?: OutputGuardSummary;
  turnMetrics?: TurnMetricsSummary;
}

export interface RequirementsSnapshot {
  functional: string[];
  nonFunctional: string[];
  scaleEstimates: string[];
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

export interface InterviewStatePayload {
  problem: string;
  stage: StageKey;
  turnCount: number;
  requirements?: RequirementsSnapshot;
  whiteboard?: string;
  whiteboardGraph?: WhiteboardGraph;
  componentsMentioned?: string[];
  activeScenario?: string | null;
  coverage?: Record<string, CoverageTopic>;
  speakingTurns?: Record<string, number>;
  finalScorecard?: ScorecardResult | null;
  lastSpeaker?: AgentId;
  route?: Record<string, unknown>;
  target_belt?: string | null;
  session_belt_floor?: string;
  session_belt_ceiling?: string | null;
  exitCriteria?: Record<string, boolean>;
  sessionTokensUsed?: number;
  budgetDegraded?: boolean;
  memory?: {
    summary?: string;
    compacted_up_to_index?: number;
    compaction_count?: number;
  };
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
  config_persistence_allowed: boolean;
  ollama_supported: boolean;
  ssh_tunnel_supported: boolean;
  free_tier_available: boolean;
  openrouter_oauth: boolean;
  free_tier_turns_per_hour: number;
  free_tier_sessions_per_hour: number;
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

export interface ProviderConfigState {
  credentialMode: "free_tier" | "byok";
  provider: string;
  model: string;
  baseUrl: string;
  apiKey: string;
  hasKey: boolean;
  maskedKey: string;
  llmDisableThinking: boolean;
  jevEnabled: boolean;
  jevMode: "off" | "active" | "shadow";
  jevStrategy: "selective" | "always";
  jevBaseUrl: string;
  jevApiKey: string;
  jevHasKey: boolean;
  jevMaskedKey: string;
}

export interface BenchmarkMetric {
  passed: number;
  total: number;
  pct: number;
}

export interface BenchmarkModelRow {
  id: string;
  model: string;
  family: string;
  size_label: string;
  ram_gb: number | null;
  runtime: "cloud_gpu" | "local_cpu";
  jev_mode: string;
  frozen: BenchmarkMetric | null;
  held_out: BenchmarkMetric | null;
  mq: BenchmarkMetric | null;
  safety_floor: BenchmarkMetric | null;
  guard_rescue: {
    frozen: number | null;
    held_out: number | null;
    mq: number | null;
  };
  latency_p50_s: {
    frozen: number | null;
    held_out: number | null;
    mq: number | null;
  };
  tier: string;
  note: string;
}

export interface BenchmarkPreset {
  id: string;
  label: string;
  badge: string;
  provider: string;
  model: string;
  ram_label: string;
  summary: string;
  thinking_default_disabled: boolean;
}

export interface ThinkingProofItem {
  model: string;
  before: string;
  after: string;
  speedup: string;
}

export interface DecisionEngineRow {
  model: string;
  endpoint: string;
  runtime: string;
  passed: number;
  total: number;
  production_gates_passed: number;
  production_gates_total: number;
  mean_conf: number;
  p50_s: number;
  avg_s: number;
  speedup: string;
}

export interface BenchmarkReportData {
  metadata: {
    date: string;
    hardware: string;
  };
  models: BenchmarkModelRow[];
  presets: BenchmarkPreset[];
  thinking_optimization: ThinkingProofItem[];
  decision_engines?: DecisionEngineRow[];
  openjev_ab: {
    frozen_lift_qwen4b: { before: number; after: number; delta: string };
    frozen_lift_phi4?: { before: number; after: number; delta: string };
    mq_lift_gemma4_e4b?: { before: number; after: number; delta: string };
    mq_lift_granite3b?: { before: number; after: number; delta: string };
    frozen_lift_gemma26b: { before: number; after: number; delta: string };
    rescue_drop_qwen4b_frozen: { before: number; after: number; delta: string };
    stability_workflow_fix_mq: { before: number; after: number; delta: string };
    circuit_breaker: { threshold: number; behavior: string };
  };
}

export interface ModelAdvisory {
  level: "info" | "warning" | "neutral";
  title: string;
  message: string;
}

export interface JevHealthResult {
  ok: boolean;
  status: string;
  device?: string;
  rss_gib?: number | null;
  duration_ms?: number;
  error?: string | null;
}
