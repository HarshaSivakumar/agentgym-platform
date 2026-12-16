export interface HealthStatus {
  status: string;
  server_address: string;
  auth_mode: string;
  postgres?: string;
  redis?: string;
  foundry?: string;
}

export interface PushRequestPayload {
  records: Array<Record<string, any>>;
}

export interface PushResponsePayload {
  cids: string[];
}

export interface PullResponsePayload {
  records: Array<Record<string, any>>;
}

export interface LookupResponsePayload {
  metadatas: Array<Record<string, any>>;
}

export interface RoutingQueryItem {
  type: string;
  value: string;
}

export interface ListRoutingResponsePayload {
  entries: Array<Record<string, any>>;
}

export interface SearchRoutingResponsePayload {
  results: Array<Record<string, any>>;
}

export interface SearchQueryItem {
  type: string;
  value: string;
}

export interface SearchCIDsResponsePayload {
  cids: string[];
}

export interface SearchRecordsResponsePayload {
  records: Array<Record<string, any>>;
}

export interface ResolveResponsePayload {
  cid: string;
}

export interface VerificationInfoResponsePayload {
  info: Record<string, any>;
}

export interface SignResponsePayload {
  success: boolean;
}

export interface VerifyResponsePayload {
  valid: boolean;
}

// Microsoft Azure AI Foundry Sync
export interface FoundryAgent {
  id: string;
  name: string;
  version?: string;
  kind?: string;
  model: string;
  description?: string;
  instructions?: string;
  tools: string[];
  tool_descriptors?: Array<Record<string, any>>;
  foundry_skills?: Array<Record<string, any>>;
  foundry_skill_labels?: string[];
  metadata?: Record<string, any>;
  temperature?: number | null;
  top_p?: number | null;
  tool_choice?: any;
  reasoning?: any;
  harness?: any;
  state?: string;
  configuration_state?: string;
  state_source?: string;
  status?: string;
  draft?: boolean | null;
  agent_guid?: string;
  digital_worker_type?: string;
  agent_endpoint?: Record<string, any> | null;
  agent_card?: Record<string, any> | null;
  cpu?: string;
  memory?: string;
  workflow?: string;
  otel_agent_id?: string;
  created_at?: number;
  created_at_iso?: string;
  raw_details?: Record<string, any> | null;
}

export interface ListFoundryAgentsResponse {
  agents: FoundryAgent[];
  total: number;
}

export interface SyncSummaryResponse {
  total_fetched: number;
  pushed: number;
  created?: number;
  updated?: number;
  deleted?: number;
  skipped_unchanged: number;
  errors: string[];
  cids: string[];
  deleted_cids?: string[];
  deleted_agent_ids?: string[];
  synced_at: string;
}

export interface AutoSyncStatusResponse {
  enabled: boolean;
  status: string;
  next_run?: string;
  job_id?: string;
  job_name?: string;
  interval_seconds?: number;
  last_sync_at?: string;
}

export interface SyncLedgerEntry {
  cid: string;
  hash: string;
  synced_at: string;
  name?: string;
  version?: string;
  kind?: string;
  state?: string;
  configuration_state?: string;
  status?: string;
  draft?: boolean | null;
  agent_guid?: string;
  description?: string;
  instructions?: string;
  model?: string;
  temperature?: number | null;
  top_p?: number | null;
  tool_choice?: any;
  reasoning?: any;
  harness?: any;
  skills?: string[];
  tools?: string[];
  tool_descriptors?: Array<Record<string, any>>;
  foundry_skills?: Array<Record<string, any>>;
  metadata?: Record<string, any>;
  agent_endpoint?: Record<string, any> | null;
  agent_card?: Record<string, any> | null;
  cpu?: string;
  memory?: string;
  workflow?: string;
  otel_agent_id?: string;
  created_at?: string;
  authors?: string[];
  locators?: string[];
  raw_details?: Record<string, any> | null;
  agentgym_latest_run_id?: string;
  agentgym_pack_id?: string;
  agentgym_optimized_cid?: string;
  agentgym_optimized_prompt?: string;
  agentgym_accepted?: boolean;
  agentgym_meets_threshold?: boolean;
}

export interface SyncLedgerResponse {
  ledger: Record<string, SyncLedgerEntry>;
}

export interface FoundryAuditEvent {
  audit_id: string;
  timestamp: string;
  action: string;
  trigger: string;
  status: string;
  agent_id?: string | null;
  agent_name?: string | null;
  cid?: string | null;
  previous_cid?: string | null;
  summary: string;
  changes?: {
    field_changes?: Record<string, { before: any; after: any }>;
    tools_added?: string[];
    tools_removed?: string[];
    skills_added?: string[];
    skills_removed?: string[];
  };
  details?: Record<string, any>;
}

export interface ListFoundryAuditResponse {
  events: FoundryAuditEvent[];
  total: number;
}

// --------------------------------------------------------------------------- //
// Observability & Evaluation Types
// --------------------------------------------------------------------------- //

export interface SessionEvaluation {
  session_id: string;
  grade: string;
  overall_score: number;
  dimensions: {
    efficiency: number;
    relevance: number;
    loop_freedom: number;
    reliability: number;
    cost_economy: number;
  };
  metrics: {
    duration_ms: number;
    total_tokens: number;
    prompt_tokens: number;
    completion_tokens: number;
    estimated_cost_usd: number;
    actual_steps: number;
    optimal_steps: number;
    redundant_steps: number;
    loop_count: number;
    error_count: number;
  };
  loops_detected: Array<{
    type: string;
    agent?: string;
    agents?: string[];
    iterations: number;
    description: string;
    severity: string;
  }>;
  diagnostic_findings: string[];
  recommendations: string[];
}

export interface ObservabilitySessionSummary {
  session_id: string;
  workflow_name: string;
  status: string;
  start_time: string;
  end_time: string | null;
  duration_ms: number;
  agents: string[];
  loop_count: number;
  overall_score: number;
  grade: string;
}

export interface ObservabilityMetrics {
  total_sessions: number;
  average_efficiency: number;
  average_quality_score: number;
  loop_incident_rate_pct: number;
  total_tokens_consumed: number;
  total_cost_usd: number;
  avg_duration_ms: number;
  status: string;
}

export interface TopologyNode {
  name: string;
  role: string;
  type: string;
  status: string;
}

export interface TopologyEdge {
  source: string;
  target: string;
  count: number;
  last_updated: string;
}

export interface MasTopology {
  nodes: TopologyNode[];
  edges: TopologyEdge[];
}

// --------------------------------------------------------------------------- //
// AgentGym Enterprise Integration Types
// --------------------------------------------------------------------------- //

export interface AgentGymConfigStatus {
  enabled: boolean;
  base_url: string;
  timeout_seconds: number;
  pass_threshold: number;
  reachable: boolean;
  pack_count: number;
  error?: string | null;
  llm_config?: {
    provider: string;
    azure_endpoint?: string | null;
    azure_deployment?: string | null;
    azure_api_version?: string | null;
    azure_api_key_masked?: string;
    azure_api_key_configured?: boolean;
    openai_base_url?: string | null;
    openai_model?: string | null;
    openai_api_key_masked?: string;
    openai_api_key_configured?: boolean;
    active_worker_model?: string | null;
    active_worker_key_masked?: string;
    optimizer_model_override?: string | null;
    optimizer_endpoint_override?: string | null;
    optimizer_api_key_masked?: string;
    control_plane_api_lock_enabled?: boolean;
    control_plane_api_key_masked?: string;
  } | null;
  agncy_zeep_keys?: {
    agentgym_base_url: string;
    agentgym_api_key_configured: boolean;
    agentgym_api_key_masked: string;
    directory_api_key_enabled: boolean;
    directory_api_key_masked: string;
    foundry_endpoint: string;
    foundry_auth_mode: string;
    foundry_access_token_configured: boolean;
    foundry_access_token_masked: string;
  } | null;
}

export interface AgentGymPackDetail {
  pack_id: string;
  description: string;
  starter_prompt: string;
  environment_details: {
    domain?: string;
    counts?: Record<string, number>;
    bookings?: Array<Record<string, any>>;
    flights?: Array<Record<string, any>>;
    sample_bookings?: Array<Record<string, any>>;
    sample_flights?: Array<Record<string, any>>;
    policies?: Array<Record<string, any>>;
  };
  tools: Array<{
    name: string;
    description?: string;
    access?: string;
    parameters?: Record<string, any>;
  }>;
  tasks: Array<{
    task_id: string;
    split: string;
    allowed_access: string;
    max_turns: number;
    prompt: string;
  }>;
}

export interface AgentGymPackSummary {
  pack_id: string;
  description: string;
  task_count: number;
  splits: Record<string, number>;
  tool_count: number;
  tools: Array<{ name: string; description?: string; permission?: string }>;
}

export interface AgentGymCompatibility {
  status: string;
  compatible: boolean;
  reason: string;
  matched_tools: string[];
  unmatched_agent_tools: string[];
  matched_keywords: string[];
  auto_detected?: boolean;
}

export interface AgentGymAutoSelectResponse {
  agent: {
    agent_id?: string | null;
    agent_name: string;
    source_cid?: string | null;
    tools: string[];
  };
  selected_pack_id: string | null;
  compatible: boolean;
  status: string;
  reason: string;
  compatibility?: AgentGymCompatibility | null;
  candidates: Array<AgentGymCompatibility & { pack_id: string }>;
}

export interface AgentGymRunSummary {
  passed_tasks: number;
  strict_passed_tasks?: number;
  total_tasks: number;
  pass_rate: number;
  meets_threshold: boolean;
  average_score?: number;
  threshold?: number;
}

export interface AgentGymTaskCheck {
  name: string;
  passed: boolean;
  detail?: string;
}

export interface AgentGymTaskResult {
  task_id: string;
  split?: string;
  score: number;
  passed: boolean;
  final_answer?: string;
  checks?: AgentGymTaskCheck[];
  trace?: Array<Record<string, any>>;
}

export interface AgentGymOptimizedAgent {
  agent_id?: string | null;
  agent_name: string;
  source_cid?: string | null;
  optimized_cid: string;
  pack_id: string;
  run_id: string;
  mode: string;
  accepted: boolean;
  meets_threshold: boolean;
  original_prompt: string;
  optimized_prompt: string;
  summary: AgentGymRunSummary;
  final_assessment?: {
    original_summary?: AgentGymRunSummary;
    selected_summary?: AgentGymRunSummary;
  } | null;
  updated_at: string;
  oasf_record: Record<string, any>;
}

export interface AgentGymRun {
  run_id: string;
  pack_id: string;
  agent_id?: string | null;
  agent_name: string;
  mode: 'evaluate' | 'optimize';
  status: 'queued' | 'running' | 'finished' | 'failed';
  passed_tasks: number;
  total_tasks: number;
  meets_threshold: boolean;
  accepted?: boolean | null;
  original_prompt?: string;
  selected_prompt?: string;
  optimized_cid?: string | null;
  optimized_agent?: AgentGymOptimizedAgent | null;
  compatibility?: AgentGymCompatibility | null;
  summary?: AgentGymRunSummary;
  baseline_summary?: AgentGymRunSummary;
  final_assessment?: {
    original_summary?: AgentGymRunSummary;
    selected_summary?: AgentGymRunSummary;
  } | null;
  task_results?: AgentGymTaskResult[];
  baseline_task_results?: AgentGymTaskResult[];
  history?: Array<{
    iteration: number;
    train_score?: number;
    validation_score?: number;
    accepted?: boolean;
    reason?: string;
  }>;
  error?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface AgentGymStartRunPayload {
  agent_id?: string;
  agent_name?: string;
  pack_id?: string | null;
  mode?: 'evaluate' | 'optimize';
  iterations?: number;
  splits?: Array<'train' | 'validation' | 'final_test'>;
  prompt?: string;
  description?: string;
  tools?: string[];
  allow_general_fallback?: boolean;
  wait?: boolean;
}

export interface AgentGymTargetAgent {
  agentId?: string;
  agentName: string;
  description?: string;
  instructions?: string;
  tools?: string[];
}

