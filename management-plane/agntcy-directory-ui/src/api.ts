import axios from 'axios';
import type {
  HealthStatus,
  PushResponsePayload,
  PullResponsePayload,
  LookupResponsePayload,
  ListRoutingResponsePayload,
  SearchRoutingResponsePayload,
  SearchCIDsResponsePayload,
  SearchRecordsResponsePayload,
  ResolveResponsePayload,
  VerificationInfoResponsePayload,
  SignResponsePayload,
  VerifyResponsePayload,
  ListFoundryAgentsResponse,
  SyncSummaryResponse,
  AutoSyncStatusResponse,
  SyncLedgerResponse,
  ListFoundryAuditResponse,
  RoutingQueryItem,
  SearchQueryItem,
  AgentGymConfigStatus,
  AgentGymPackDetail,
  AgentGymPackSummary,
  AgentGymAutoSelectResponse,
  AgentGymRun,
  AgentGymStartRunPayload,
  AgentGymOptimizedAgent,
} from './types';

export const API_BASE =
  (import.meta as any).env?.VITE_API_BASE_URL ||
  (typeof window !== 'undefined' &&
   (window.location.port === '8000' ||
    window.location.pathname.startsWith('/ui') ||
    (window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1'))
    ? ''
    : 'http://localhost:8000');

const client = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Health
export const getHealth = async (): Promise<HealthStatus> => {
  const res = await client.get<HealthStatus>('/health');
  return res.data;
};

// Store
export const pushRecords = async (records: Array<Record<string, any>>): Promise<PushResponsePayload> => {
  const res = await client.post<PushResponsePayload>('/store/push', { records });
  return res.data;
};

export const pullRecords = async (cids: string[]): Promise<PullResponsePayload> => {
  const res = await client.post<PullResponsePayload>('/store/pull', { cids });
  return res.data;
};

export const lookupRecords = async (cids: string[]): Promise<LookupResponsePayload> => {
  const res = await client.post<LookupResponsePayload>('/store/lookup', { cids });
  return res.data;
};

export const deleteRecords = async (cids: string[]): Promise<void> => {
  await client.delete('/store/delete', { data: { cids } });
};

// Routing
export const publishRouting = async (cids: string[]): Promise<void> => {
  await client.post('/routing/publish', { cids });
};

export const unpublishRouting = async (cids: string[]): Promise<void> => {
  await client.post('/routing/unpublish', { cids });
};

export const listRouting = async (queries: RoutingQueryItem[] = []): Promise<ListRoutingResponsePayload> => {
  const res = await client.post<ListRoutingResponsePayload>('/routing/list', { queries });
  return res.data;
};

export const searchRouting = async (
  queries: RoutingQueryItem[],
  limit = 10,
  minMatchScore = 0.0
): Promise<SearchRoutingResponsePayload> => {
  const res = await client.post<SearchRoutingResponsePayload>('/routing/search', {
    queries,
    limit,
    min_match_score: minMatchScore,
  });
  return res.data;
};

// Search
export const searchCids = async (
  queries: SearchQueryItem[] = [],
  query?: string,
  limit = 10
): Promise<SearchCIDsResponsePayload> => {
  const res = await client.post<SearchCIDsResponsePayload>('/search/cids', {
    queries,
    query: query || undefined,
    limit,
  });
  return res.data;
};

export const searchRecords = async (
  queries: SearchQueryItem[] = [],
  query?: string,
  limit = 10
): Promise<SearchRecordsResponsePayload> => {
  const res = await client.post<SearchRecordsResponsePayload>('/search/records', {
    queries,
    query: query || undefined,
    limit,
  });
  return res.data;
};

// Naming
export const resolveName = async (name: string, version?: string): Promise<ResolveResponsePayload> => {
  const res = await client.post<ResolveResponsePayload>('/naming/resolve', { name, version });
  return res.data;
};

export const getVerificationInfo = async (
  name: string,
  version?: string
): Promise<VerificationInfoResponsePayload> => {
  const res = await client.post<VerificationInfoResponsePayload>('/naming/verification-info', {
    name,
    version,
  });
  return res.data;
};

// Signing
export const signRecord = async (cid: string): Promise<SignResponsePayload> => {
  const res = await client.post<SignResponsePayload>('/signing/sign', { cid });
  return res.data;
};

export const verifyRecord = async (cid: string): Promise<VerifyResponsePayload> => {
  const res = await client.post<VerifyResponsePayload>('/signing/verify', { cid });
  return res.data;
};

// Microsoft Azure AI Foundry Sync
export const getFoundryConfig = async (): Promise<{
  configured: boolean;
  project_endpoint: string | null;
  auth_mode: string;
  message?: string;
}> => {
  const res = await client.get('/foundry/config');
  return res.data;
};

export const getFoundryAgents = async (): Promise<ListFoundryAgentsResponse> => {
  const res = await client.get<ListFoundryAgentsResponse>('/foundry/agents');
  return res.data;
};

export const syncFoundry = async (
  publishToRouting = true,
  force = false
): Promise<SyncSummaryResponse> => {
  const res = await client.post<SyncSummaryResponse>('/foundry/sync', {
    publish_to_routing: publishToRouting,
    force,
  });
  return res.data;
};

export const getAutoSyncStatus = async (): Promise<AutoSyncStatusResponse> => {
  const res = await client.get<AutoSyncStatusResponse>('/foundry/sync/status');
  return res.data;
};

export const startAutoSync = async (
  intervalSeconds = 30,
  publishToRouting = true
): Promise<AutoSyncStatusResponse> => {
  const res = await client.post<AutoSyncStatusResponse>('/foundry/sync/start', {
    interval_seconds: intervalSeconds,
    publish_to_routing: publishToRouting,
  });
  return res.data;
};

export const stopAutoSync = async (): Promise<AutoSyncStatusResponse> => {
  const res = await client.post<AutoSyncStatusResponse>('/foundry/sync/stop');
  return res.data;
};

export const pauseAutoSync = async (): Promise<AutoSyncStatusResponse> => {
  const res = await client.post<AutoSyncStatusResponse>('/foundry/sync/pause');
  return res.data;
};

export const resumeAutoSync = async (): Promise<AutoSyncStatusResponse> => {
  const res = await client.post<AutoSyncStatusResponse>('/foundry/sync/resume');
  return res.data;
};

export const getSyncLedger = async (): Promise<SyncLedgerResponse> => {
  const res = await client.get<SyncLedgerResponse>('/foundry/sync/ledger');
  return res.data;
};

export const clearSyncLedger = async (): Promise<void> => {
  await client.delete('/foundry/sync/ledger');
};

export const triggerWebhook = async (): Promise<any> => {
  const res = await client.post('/foundry/webhook', {});
  return res.data;
};

export const getFoundryAudit = async (params?: {
  action?: string;
  agent_id?: string;
  trigger?: string;
  status?: string;
  limit?: number;
}): Promise<ListFoundryAuditResponse> => {
  const res = await client.get<ListFoundryAuditResponse>('/foundry/audit', { params });
  return res.data;
};

export const clearFoundryAudit = async (): Promise<{ cleared: number }> => {
  const res = await client.delete<{ cleared: number }>('/foundry/audit');
  return res.data;
};

// Referrers
export const pushReferrers = async (referrers: Array<{ cid: string; type: string; data?: any; annotations?: any }>) => {
  const res = await client.post('/store/referrers/push', { referrers });
  return res.data;
};

export const pullReferrers = async (referrers: Array<{ cid: string; referrer_type?: string }>) => {
  const res = await client.post('/store/referrers/pull', { referrers });
  return res.data;
};

export const deleteReferrer = async (cid: string, referrerType = '') => {
  const res = await client.delete('/store/referrers/delete', { data: { cid, referrer_type: referrerType } });
  return res.data;
};

// Publications
export const createPublication = async (cids: string[]) => {
  const res = await client.post('/routing/publications/create', { cids });
  return res.data;
};

export const getPublication = async (publicationId: string) => {
  const res = await client.get(`/routing/publications/${publicationId}`);
  return res.data;
};

export const listPublications = async (limit = 20, offset = 0) => {
  const res = await client.post('/routing/publications/list', { limit, offset });
  return res.data;
};

// Federation Sync
export const createFederationSync = async (remoteDirectoryUrl: string, cids: string[] = []) => {
  const res = await client.post('/federation/sync/create', {
    remote_directory_url: remoteDirectoryUrl,
    cids,
  });
  return res.data;
};

export const getFederationSync = async (syncId: string) => {
  const res = await client.get(`/federation/sync/${syncId}`);
  return res.data;
};

export const listFederationSyncs = async (limit = 20, offset = 0) => {
  const res = await client.post('/federation/sync/list', { limit, offset });
  return res.data;
};

export const deleteFederationSync = async (syncId: string) => {
  await client.delete(`/federation/sync/${syncId}`);
};

// Events SSE stream helper
export const getEventsStreamUrl = (): string => `${API_BASE}/events/listen`;

// --------------------------------------------------------------------------- //
// Observability & Evaluation
// --------------------------------------------------------------------------- //

export const listObservabilitySessions = async (limit = 50) => {
  const res = await client.get('/observability/sessions', { params: { limit } });
  return res.data;
};

export const getObservabilitySession = async (sessionId: string) => {
  const res = await client.get(`/observability/sessions/${sessionId}`);
  return res.data;
};

export const getObservabilityMetrics = async () => {
  const res = await client.get('/observability/metrics');
  return res.data;
};

export const getObservabilityTopology = async () => {
  const res = await client.get('/observability/topology');
  return res.data;
};

export const executeMasWorkflow = async (
  inputTask: string,
  workflowName = 'Enterprise Production Workflow',
  agents?: string[]
) => {
  const res = await client.post('/observability/execute', {
    input_task: inputTask,
    workflow_name: workflowName,
    agents: agents && agents.length > 0 ? agents : undefined,
  });
  return res.data;
};

export const clearObservabilitySessions = async () => {
  await client.delete('/observability/sessions');
};

// --------------------------------------------------------------------------- //
// AgentGym Enterprise Evaluation & Prompt Optimization
// --------------------------------------------------------------------------- //

export const getAgentGymConfig = async (): Promise<AgentGymConfigStatus> => {
  const res = await client.get('/agentgym/config');
  return res.data;
};

export const listAgentGymPacks = async (): Promise<{ packs: AgentGymPackSummary[] }> => {
  const res = await client.get('/agentgym/packs');
  return res.data;
};

export const getAgentGymPackDetail = async (packId: string): Promise<AgentGymPackDetail> => {
  const res = await client.get(`/agentgym/packs/${encodeURIComponent(packId)}`);
  return res.data;
};

export const autoSelectAgentGymEnv = async (payload: {
  agent_id?: string;
  agent_name?: string;
  description?: string;
  instructions?: string;
  tools?: string[];
  allow_general_fallback?: boolean;
}): Promise<AgentGymAutoSelectResponse> => {
  const res = await client.post('/agentgym/auto-select', payload);
  return res.data;
};

export const startAgentGymRun = async (
  payload: AgentGymStartRunPayload
): Promise<AgentGymRun> => {
  const res = await client.post('/agentgym/runs', payload);
  return res.data;
};

export const listAgentGymRuns = async (params?: {
  agent_id?: string;
  agent_name?: string;
  pack_id?: string;
  limit?: number;
}): Promise<{ runs: AgentGymRun[]; total: number }> => {
  const res = await client.get('/agentgym/runs', { params });
  return res.data;
};

export const getAgentGymRun = async (
  runId: string,
  refresh = true
): Promise<AgentGymRun> => {
  const res = await client.get(`/agentgym/runs/${runId}`, { params: { refresh } });
  return res.data;
};

export const getOptimizedAgent = async (
  agentRef: string
): Promise<AgentGymOptimizedAgent> => {
  const res = await client.get(`/agentgym/agents/${encodeURIComponent(agentRef)}/optimized`);
  return res.data;
};

export const seedAgentGymDemoAgents = async (): Promise<{
  created: Array<{ agent_id: string; name: string; cid: string }>;
  skipped: string[];
  total_seeded: number;
}> => {
  const res = await client.post('/agentgym/seed-demo-agents');
  return res.data;
};


