import React, { useState, useEffect } from 'react';
import {
  Box,
  Grid,
  Card,
  CardContent,
  Typography,
  Button,
  TextField,
  FormControlLabel,
  Checkbox,
  Chip,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Alert,
  CircularProgress,
  IconButton,
  Tooltip,
  Drawer,
  Divider,
} from '@mui/material';
import SyncIcon from '@mui/icons-material/Sync';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import PauseIcon from '@mui/icons-material/Pause';
import StopIcon from '@mui/icons-material/Stop';
import DeleteSweepIcon from '@mui/icons-material/DeleteSweep';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import RefreshIcon from '@mui/icons-material/Refresh';
import CloudQueueIcon from '@mui/icons-material/CloudQueue';
import SendIcon from '@mui/icons-material/Send';
import KeyIcon from '@mui/icons-material/VpnKey';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import VisibilityIcon from '@mui/icons-material/Visibility';
import CloseIcon from '@mui/icons-material/Close';
import HistoryIcon from '@mui/icons-material/History';
import {
  syncFoundry,
  getAutoSyncStatus,
  startAutoSync,
  stopAutoSync,
  pauseAutoSync,
  resumeAutoSync,
  getSyncLedger,
  clearSyncLedger,
  getFoundryAgents,
  triggerWebhook,
  getFoundryConfig,
  getFoundryAudit,
  clearFoundryAudit,
  getEventsStreamUrl,
  API_BASE,
} from '../api';
import type {
  AutoSyncStatusResponse,
  SyncLedgerResponse,
  SyncLedgerEntry,
  FoundryAgent,
  FoundryAuditEvent,
  SyncSummaryResponse,
} from '../types';

export const FoundrySyncView: React.FC = () => {
  // State
  const [autoSync, setAutoSync] = useState<AutoSyncStatusResponse | null>(null);
  const [ledger, setLedger] = useState<SyncLedgerResponse | null>(null);
  const [foundryAgents, setFoundryAgents] = useState<FoundryAgent[]>([]);
  const [agentsLoading, setAgentsLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [syncSummary, setSyncSummary] = useState<SyncSummaryResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [inspectedAgent, setInspectedAgent] = useState<
    (Omit<Partial<FoundryAgent & SyncLedgerEntry>, 'created_at'> & { created_at?: number | string }) | null
  >(null);
  const [auditEvents, setAuditEvents] = useState<FoundryAuditEvent[]>([]);
  const [auditFilter, setAuditFilter] = useState<string>('ALL');
  const [auditSearch, setAuditSearch] = useState<string>('');
  const [inspectedAudit, setInspectedAudit] = useState<FoundryAuditEvent | null>(null);

  // Environment status (Reader URL from .env)
  const [foundryEndpoint, setFoundryEndpoint] = useState('');
  const [isConfigured, setIsConfigured] = useState(false);

  // Form controls
  const [intervalSeconds, setIntervalSeconds] = useState(30);
  const [publishRouting, setPublishRouting] = useState(true);
  const [forceSync, setForceSync] = useState(false);

  const loadData = async () => {
    try {
      const [statusData, ledgerData, configData, auditData] = await Promise.all([
        getAutoSyncStatus().catch(() => null),
        getSyncLedger().catch(() => null),
        getFoundryConfig().catch(() => null),
        getFoundryAudit({ limit: 150 }).catch(() => null),
      ]);
      if (statusData) {
        setAutoSync(statusData);
        if (statusData.interval_seconds) {
          setIntervalSeconds(statusData.interval_seconds);
        }
      }
      if (ledgerData) setLedger(ledgerData);
      if (configData) {
        setIsConfigured(configData.configured);
        if (configData.project_endpoint) {
          setFoundryEndpoint(configData.project_endpoint);
        }
      }
      if (auditData) setAuditEvents(auditData.events || []);
    } catch (e: any) {
      console.error(e);
    }
  };

  const loadFoundryAgents = async () => {
    setAgentsLoading(true);
    setErrorMsg(null);
    try {
      const data = await getFoundryAgents();
      setFoundryAgents(data.agents || []);
      setIsConfigured(true);
    } catch (e: any) {
      const msg = e.response?.data?.detail;
      if (e.response?.status === 503) {
        setIsConfigured(false);
      } else {
        setErrorMsg(
          msg || 'Failed to load Azure AI Foundry agents. Please verify FOUNDRY_PROJECT_ENDPOINT and FOUNDRY_ACCESS_TOKEN in .env.'
        );
      }
    } finally {
      setAgentsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    loadFoundryAgents();

    const pollTimer = setInterval(() => {
      loadData();
    }, 15000);

    let es: EventSource | null = null;
    try {
      es = new EventSource(getEventsStreamUrl());
      es.onmessage = (event) => {
        try {
          const parsed = JSON.parse(event.data);
          if (parsed?.type && parsed.type !== 'EVENT_TYPE_UNSPECIFIED') {
            loadData();
            loadFoundryAgents();
          }
        } catch {
          // ignore malformed event frames
        }
      };
    } catch {
      // ignore if EventSource is unavailable
    }

    return () => {
      clearInterval(pollTimer);
      es?.close();
    };
  }, []);

  // Handlers
  const handleManualSync = async () => {
    setSyncing(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const summary = await syncFoundry(publishRouting, forceSync);
      setSyncSummary(summary);
      setSuccessMsg(
        `Sync completed: ${summary.created ?? summary.pushed} created, ${summary.updated ?? 0} updated, ${summary.deleted ?? 0} deleted, ${summary.skipped_unchanged} unchanged.`
      );
      loadData();
      loadFoundryAgents();
    } catch (e: any) {
      setErrorMsg(e.response?.data?.detail || 'Manual sync failed.');
    } finally {
      setSyncing(false);
    }
  };

  const handleStartAutoSync = async () => {
    try {
      const res = await startAutoSync(intervalSeconds, publishRouting);
      setAutoSync(res);
      setSuccessMsg(`Direct auto-sync scheduled every ${intervalSeconds} seconds.`);
      loadData();
    } catch (e: any) {
      setErrorMsg(e.response?.data?.detail || 'Failed to start auto-sync.');
    }
  };

  const handleStopAutoSync = async () => {
    try {
      const res = await stopAutoSync();
      setAutoSync(res);
      setSuccessMsg('Auto-sync scheduler stopped.');
      loadData();
    } catch (e: any) {
      setErrorMsg(e.response?.data?.detail || 'Failed to stop auto-sync.');
    }
  };

  const handlePauseAutoSync = async () => {
    try {
      const res = await pauseAutoSync();
      setAutoSync(res);
      loadData();
    } catch (e: any) {
      setErrorMsg(e.response?.data?.detail || 'Failed to pause auto-sync.');
    }
  };

  const handleResumeAutoSync = async () => {
    try {
      const res = await resumeAutoSync();
      setAutoSync(res);
      loadData();
    } catch (e: any) {
      setErrorMsg(e.response?.data?.detail || 'Failed to resume auto-sync.');
    }
  };

  const handleClearLedger = async () => {
    try {
      await clearSyncLedger();
      setLedger({ ledger: {} });
      setSuccessMsg('Sync ledger cleared. Next run will perform a full sync.');
      loadData();
    } catch (e: any) {
      setErrorMsg(e.response?.data?.detail || 'Failed to clear ledger.');
    }
  };

  const handleClearAudit = async () => {
    try {
      await clearFoundryAudit();
      setAuditEvents([]);
      setSuccessMsg('Foundry audit history cleared.');
    } catch (e: any) {
      setErrorMsg(e.response?.data?.detail || 'Failed to clear audit history.');
    }
  };

  const handleTriggerWebhook = async () => {
    setSyncing(true);
    try {
      await triggerWebhook();
      setSuccessMsg('Webhook ping sent successfully. Sync triggered!');
      loadData();
    } catch {
      setErrorMsg('Webhook trigger failed.');
    } finally {
      setSyncing(false);
    }
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setSuccessMsg(`Copied to clipboard: ${text}`);
  };

  const ledgerEntries = ledger ? Object.entries(ledger.ledger) : [];

  const filteredAuditEvents = auditEvents.filter((evt) => {
    const matchesAction =
      auditFilter === 'ALL'
        ? true
        : auditFilter === 'SCHEDULER'
        ? evt.action.startsWith('SCHEDULER_') || evt.action === 'LEDGER_CLEARED'
        : evt.action === auditFilter;

    const q = auditSearch.trim().toLowerCase();
    const matchesQuery =
      !q ||
      (evt.agent_name || '').toLowerCase().includes(q) ||
      (evt.agent_id || '').toLowerCase().includes(q) ||
      (evt.summary || '').toLowerCase().includes(q) ||
      (evt.action || '').toLowerCase().includes(q) ||
      (evt.trigger || '').toLowerCase().includes(q);

    return matchesAction && matchesQuery;
  });

  const getAuditActionColor = (
    action: string,
    status: string
  ): 'success' | 'info' | 'error' | 'warning' | 'default' => {
    if (status === 'error' || action === 'SYNC_FAILED' || action === 'AGENT_DELETED') return 'error';
    if (status === 'warning') return 'warning';
    if (action === 'AGENT_CREATED' || action === 'SCHEDULER_STARTED' || action === 'SCHEDULER_RESUMED') return 'success';
    if (action === 'AGENT_MODIFIED') return 'info';
    return 'default';
  };

  return (
    <Box>
      <Box sx={{ mb: 3 }}>
        <Typography variant="h5" gutterBottom sx={{ fontWeight: 700 }}>
          Microsoft Azure AI Foundry Synchronization Studio
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Automatically or manually synchronize agents from Azure AI Foundry projects into the AGNTCY Directory Service as OASF records.
        </Typography>
      </Box>

      {errorMsg && (
        <Alert severity="error" sx={{ mb: 3 }} onClose={() => setErrorMsg(null)}>
          {errorMsg}
        </Alert>
      )}
      {successMsg && (
        <Alert severity="success" sx={{ mb: 3 }} onClose={() => setSuccessMsg(null)}>
          {successMsg}
        </Alert>
      )}

      {/* Azure AI Foundry Configuration Status (Loaded strictly from .env) */}
      <Card
        sx={{
          mb: 3,
          border: isConfigured ? '1px solid rgba(16, 185, 129, 0.4)' : '1px solid rgba(255, 255, 255, 0.1)',
          background: isConfigured
            ? 'linear-gradient(135deg, rgba(16, 185, 129, 0.05) 0%, rgba(15, 23, 42, 0.6) 100%)'
            : undefined,
        }}
      >
        <CardContent>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 1, flexWrap: 'wrap', gap: 1 }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
              <KeyIcon color={isConfigured ? 'success' : 'action'} />
              <Typography variant="h6" sx={{ fontWeight: 700 }}>
                Azure AI Foundry Integration (Reader Access)
              </Typography>
            </Box>
            <Chip
              label={isConfigured ? 'CONFIGURED IN .ENV' : 'NOT CONFIGURED IN .ENV'}
              color={isConfigured ? 'success' : 'default'}
              size="small"
              icon={isConfigured ? <CheckCircleIcon /> : undefined}
              sx={{ fontWeight: 700 }}
            />
          </Box>
          {isConfigured ? (
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.5 }}>
              <Typography variant="body2" color="text.secondary">
                Connected via environment variables. Reader access allows discovering, inspecting, and synchronizing all agents, models, and tools into the AGNTCY Directory.
              </Typography>
              {foundryEndpoint && (
                <Typography variant="caption" sx={{ fontFamily: 'monospace', color: 'primary.light', mt: 0.5 }}>
                  Project Endpoint: <strong>{foundryEndpoint}</strong> (Auth Mode: Reader Token)
                </Typography>
              )}
            </Box>
          ) : (
            <Typography variant="body2" color="text.secondary">
              Azure AI Foundry is not configured. Provide <code>FOUNDRY_PROJECT_ENDPOINT</code> and <code>FOUNDRY_ACCESS_TOKEN</code> in your <code>.env</code> file to enable synchronization.
            </Typography>
          )}
        </CardContent>
      </Card>

      <Grid container spacing={3} sx={{ mb: 3 }}>
        {/* Auto-Sync Configuration */}
        <Grid size={{ xs: 12, md: 6 }}>
          <Card sx={{ height: '100%' }}>
            <CardContent>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                  <CloudQueueIcon color="primary" />
                  <Typography variant="h6" sx={{ fontWeight: 700 }}>
                    Automatic Sync Scheduler
                  </Typography>
                </Box>
                <Chip
                  label={
                    autoSync?.enabled
                      ? autoSync.status === 'running'
                        ? 'ACTIVE'
                        : 'PAUSED'
                      : 'STOPPED'
                  }
                  color={
                    autoSync?.enabled && autoSync.status === 'running'
                      ? 'success'
                      : 'default'
                  }
                  size="small"
                  sx={{ fontWeight: 700 }}
                />
              </Box>

              <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                Runs continuous background reconciliation via APScheduler (plus live direct sync on reads). On each run, newly created, skill/tool-modified, and deleted Foundry agents are synced to the Directory.
              </Typography>

              {autoSync?.next_run && (
                <Alert severity="info" sx={{ mb: 2, py: 0.5 }}>
                  Next run: <strong>{new Date(autoSync.next_run).toLocaleString()}</strong>
                  {autoSync.interval_seconds ? ` (every ${autoSync.interval_seconds}s)` : ''}
                  {autoSync.last_sync_at ? ` • Last synced: ${new Date(autoSync.last_sync_at).toLocaleTimeString()}` : ''}
                </Alert>
              )}

              <Box sx={{ display: 'flex', gap: 2, alignItems: 'center', mb: 2 }}>
                <TextField
                  label="Interval (seconds)"
                  type="number"
                  size="small"
                  value={intervalSeconds}
                  onChange={(e) => setIntervalSeconds(Math.max(5, Number(e.target.value)))}
                  slotProps={{ htmlInput: { min: 5, max: 86400 } }}
                  sx={{ width: 170 }}
                />
                <FormControlLabel
                  control={
                    <Checkbox
                      checked={publishRouting}
                      onChange={(e) => setPublishRouting(e.target.checked)}
                    />
                  }
                  label="Publish to Routing"
                />
              </Box>

              <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
                <Button
                  variant="contained"
                  startIcon={<PlayArrowIcon />}
                  onClick={handleStartAutoSync}
                >
                  Start / Update
                </Button>
                <Button
                  variant="outlined"
                  startIcon={<PauseIcon />}
                  onClick={handlePauseAutoSync}
                  disabled={!autoSync?.enabled || autoSync.status === 'paused'}
                >
                  Pause
                </Button>
                <Button
                  variant="outlined"
                  startIcon={<PlayArrowIcon />}
                  onClick={handleResumeAutoSync}
                  disabled={!autoSync?.enabled || autoSync.status === 'running'}
                >
                  Resume
                </Button>
                <Button
                  variant="outlined"
                  color="error"
                  startIcon={<StopIcon />}
                  onClick={handleStopAutoSync}
                  disabled={!autoSync?.enabled}
                >
                  Stop
                </Button>
              </Box>
            </CardContent>
          </Card>
        </Grid>

        {/* Manual Sync On-Demand */}
        <Grid size={{ xs: 12, md: 6 }}>
          <Card sx={{ height: '100%' }}>
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
                <SyncIcon color="secondary" />
                <Typography variant="h6" sx={{ fontWeight: 700 }}>
                  Manual Sync On-Demand
                </Typography>
              </Box>

              <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                Trigger an instant pull from Azure AI Foundry right now. Unchanged agents are automatically skipped using content hashing.
              </Typography>

              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1, mb: 2 }}>
                <FormControlLabel
                  control={
                    <Checkbox
                      checked={publishRouting}
                      onChange={(e) => setPublishRouting(e.target.checked)}
                    />
                  }
                  label="Publish pushed CIDs to Routing Layer"
                />
                <FormControlLabel
                  control={
                    <Checkbox
                      checked={forceSync}
                      onChange={(e) => setForceSync(e.target.checked)}
                    />
                  }
                  label="Force re-push all agents (bypass hash cache)"
                />
              </Box>

              <Button
                variant="contained"
                color="secondary"
                size="large"
                fullWidth
                startIcon={syncing ? <CircularProgress size={20} color="inherit" /> : <SyncIcon />}
                onClick={handleManualSync}
                disabled={syncing}
                sx={{ mb: 2 }}
              >
                {syncing ? 'Synchronizing…' : 'Execute Sync Now'}
              </Button>

              {syncSummary && (
                <Box
                  sx={{
                    p: 1.5,
                    borderRadius: 2,
                    backgroundColor: 'rgba(139, 92, 246, 0.08)',
                    border: '1px solid rgba(139, 92, 246, 0.2)',
                  }}
                >
                  <Typography variant="caption" sx={{ fontWeight: 700, display: 'block' }} gutterBottom>
                    Last Sync Summary:
                  </Typography>
                  <Typography variant="body2">
                    Fetched: <strong>{syncSummary.total_fetched}</strong> | Created:{' '}
                    <strong>{syncSummary.created ?? syncSummary.pushed}</strong> | Updated:{' '}
                    <strong>{syncSummary.updated ?? 0}</strong> | Deleted:{' '}
                    <strong>{syncSummary.deleted ?? 0}</strong> | Skipped:{' '}
                    <strong>{syncSummary.skipped_unchanged}</strong>
                  </Typography>
                  {syncSummary.cids.length > 0 && (
                    <Box sx={{ mt: 1 }}>
                      <Typography variant="caption" color="text.secondary">
                        Generated CIDs:
                      </Typography>
                      {syncSummary.cids.map((cid) => (
                        <Chip
                          key={cid}
                          label={cid}
                          size="small"
                          sx={{ m: 0.2, fontFamily: 'monospace', fontSize: '0.75rem' }}
                          onClick={() => copyToClipboard(cid)}
                        />
                      ))}
                    </Box>
                  )}
                </Box>
              )}
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      {/* Webhook & Event Grid Integration */}
      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 1 }}>
            <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
              Event-Driven Webhook (Azure Event Grid)
            </Typography>
            <Button
              size="small"
              variant="outlined"
              startIcon={<SendIcon />}
              onClick={handleTriggerWebhook}
              disabled={syncing}
            >
              Test Webhook Ping
            </Button>
          </Box>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
            To sync in real-time as agents are edited in Azure, configure an Azure Event Grid subscription pointing to:
          </Typography>
          <Box
            sx={{
              p: 1,
              borderRadius: 1,
              backgroundColor: (theme) =>
                theme.palette.mode === 'dark' ? '#0f172a' : '#f1f5f9',
              fontFamily: 'monospace',
              fontSize: '0.85rem',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
            }}
          >
            <span>{API_BASE}/foundry/webhook</span>
            <Tooltip title="Copy Webhook URL">
              <IconButton size="small" onClick={() => copyToClipboard(`${API_BASE}/foundry/webhook`)}>
                <ContentCopyIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          </Box>
        </CardContent>
      </Card>

      {/* Synced Agents Ledger */}
      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
            <Box>
              <Typography variant="h6" sx={{ fontWeight: 700 }}>
                Synchronization Ledger ({ledgerEntries.length})
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Agents currently mapped and persisted in the Agntcy Directory store
              </Typography>
            </Box>
            <Button
              size="small"
              color="error"
              variant="outlined"
              startIcon={<DeleteSweepIcon />}
              onClick={handleClearLedger}
              disabled={ledgerEntries.length === 0}
            >
              Clear Ledger
            </Button>
          </Box>

          {ledgerEntries.length === 0 ? (
            <Typography variant="body2" color="text.secondary" sx={{ py: 3, textAlign: 'center' }}>
              No agents have been synced yet. Click "Execute Sync Now" above to pull your Foundry agents.
            </Typography>
          ) : (
            <TableContainer component={Paper} elevation={0} sx={{ border: '1px solid rgba(255,255,255,0.06)' }}>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell><strong>Agent Name</strong></TableCell>
                    <TableCell><strong>Foundry Agent ID</strong></TableCell>
                    <TableCell><strong>Model / Kind</strong></TableCell>
                    <TableCell><strong>Tools / Skills</strong></TableCell>
                    <TableCell><strong>CID in Agntcy Directory</strong></TableCell>
                    <TableCell><strong>Last Synced</strong></TableCell>
                    <TableCell align="right"><strong>Details</strong></TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {ledgerEntries.map(([agentId, data]) => (
                    <TableRow key={agentId} hover sx={{ cursor: 'pointer' }} onClick={() => setInspectedAgent({ id: agentId, ...data })}>
                      <TableCell>
                        <Box>
                          <Typography variant="body2" sx={{ fontWeight: 700 }}>{data.name || agentId}</Typography>
                          <Box sx={{ display: 'flex', gap: 0.5, mt: 0.3, flexWrap: 'wrap' }}>
                            {data.version && <Chip size="small" label={`v${data.version.replace(/^v/, '')}`} sx={{ height: 18, fontSize: '0.68rem' }} />}
                            {data.state && (
                              <Chip
                                size="small"
                                label={data.state}
                                color={data.state === 'enabled' ? 'success' : 'default'}
                                sx={{ height: 18, fontSize: '0.68rem' }}
                              />
                            )}
                          </Box>
                        </Box>
                      </TableCell>
                      <TableCell sx={{ fontFamily: 'monospace' }}>{agentId}</TableCell>
                      <TableCell>
                        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.4 }}>
                          {data.model && <Chip label={data.model} size="small" color="primary" variant="outlined" sx={{ width: 'fit-content' }} />}
                          {data.kind && <Typography variant="caption" color="text.secondary">{data.kind}</Typography>}
                        </Box>
                      </TableCell>
                      <TableCell>
                        {(data.tools && data.tools.length > 0 ? data.tools : data.skills || []).length > 0 ? (
                          (data.tools && data.tools.length > 0 ? data.tools : data.skills || []).map((item) => (
                            <Chip key={item} label={item} size="small" sx={{ mr: 0.5, mb: 0.5 }} />
                          ))
                        ) : (
                          <Typography variant="caption" color="text.secondary">
                            —
                          </Typography>
                        )}
                      </TableCell>
                      <TableCell onClick={(e) => e.stopPropagation()}>
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
                          <span style={{ fontFamily: 'monospace' }}>{data.cid}</span>
                          <Tooltip title="Copy CID">
                            <IconButton size="small" onClick={() => copyToClipboard(data.cid)}>
                              <ContentCopyIcon sx={{ fontSize: 14 }} />
                            </IconButton>
                          </Tooltip>
                        </Box>
                      </TableCell>
                      <TableCell>{new Date(data.synced_at).toLocaleString()}</TableCell>
                      <TableCell align="right" onClick={(e) => e.stopPropagation()}>
                        <Button
                          size="small"
                          variant="text"
                          startIcon={<VisibilityIcon fontSize="small" />}
                          onClick={() => setInspectedAgent({ id: agentId, ...data })}
                        >
                          View
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          )}
        </CardContent>
      </Card>

      {/* Available Agents in Azure AI Foundry (Preview) */}
      <Card>
        <CardContent>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
            <Box>
              <Typography variant="h6" sx={{ fontWeight: 700 }}>
                Live Preview: Agents in Azure AI Foundry ({foundryAgents.length})
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Direct query against your Azure AI Projects project endpoint — click any agent to inspect all Foundry data
              </Typography>
            </Box>
            <Button
              size="small"
              variant="outlined"
              startIcon={agentsLoading ? <CircularProgress size={16} /> : <RefreshIcon />}
              onClick={loadFoundryAgents}
              disabled={agentsLoading}
            >
              Refresh Foundry
            </Button>
          </Box>

          {agentsLoading ? (
            <Box sx={{ py: 4, display: 'flex', justifyContent: 'center' }}>
              <CircularProgress />
            </Box>
          ) : foundryAgents.length === 0 ? (
            <Typography variant="body2" color="text.secondary" sx={{ py: 3, textAlign: 'center' }}>
              No agents returned from Foundry. Ensure your Azure project endpoint and credentials are valid.
            </Typography>
          ) : (
            <TableContainer component={Paper} elevation={0} sx={{ border: '1px solid rgba(255,255,255,0.06)' }}>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell><strong>Name & Version</strong></TableCell>
                    <TableCell><strong>ID & State</strong></TableCell>
                    <TableCell><strong>Model / Kind</strong></TableCell>
                    <TableCell><strong>Tools & Foundry Skills</strong></TableCell>
                    <TableCell><strong>Description & Instructions</strong></TableCell>
                    <TableCell align="right"><strong>Full Data</strong></TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {foundryAgents.map((agent) => (
                    <TableRow
                      key={agent.id}
                      hover
                      sx={{ cursor: 'pointer' }}
                      onClick={() => setInspectedAgent(agent)}
                    >
                      <TableCell>
                        <Typography variant="body2" sx={{ fontWeight: 700 }}>{agent.name}</Typography>
                        <Box sx={{ display: 'flex', gap: 0.5, mt: 0.4, flexWrap: 'wrap' }}>
                          {agent.version && <Chip label={`v${agent.version.replace(/^v/, '')}`} size="small" sx={{ height: 18, fontSize: '0.68rem' }} />}
                          {agent.status && <Chip label={agent.status} size="small" variant="outlined" sx={{ height: 18, fontSize: '0.68rem' }} />}
                        </Box>
                      </TableCell>
                      <TableCell>
                        <Typography variant="caption" sx={{ fontFamily: 'monospace', display: 'block' }}>{agent.id}</Typography>
                        {agent.state && (
                          <Chip
                            label={agent.state}
                            size="small"
                            color={agent.state === 'enabled' ? 'success' : 'default'}
                            sx={{ mt: 0.4, height: 18, fontSize: '0.68rem' }}
                          />
                        )}
                      </TableCell>
                      <TableCell>
                        <Chip label={agent.model} size="small" color="primary" variant="outlined" />
                        {agent.kind && (
                          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.3 }}>
                            kind: {agent.kind}
                            {agent.temperature !== null && agent.temperature !== undefined ? ` • temp=${agent.temperature}` : ''}
                          </Typography>
                        )}
                      </TableCell>
                      <TableCell>
                        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.4 }}>
                          {agent.tools.map((tool) => (
                            <Chip key={`tool-${tool}`} label={tool} size="small" />
                          ))}
                          {(agent.foundry_skill_labels || []).map((sk) => (
                            <Chip key={`skill-${sk}`} label={`skill: ${sk}`} size="small" color="secondary" variant="outlined" />
                          ))}
                          {agent.tools.length === 0 && (!agent.foundry_skill_labels || agent.foundry_skill_labels.length === 0) && (
                            <Typography variant="caption" color="text.secondary">
                              None
                            </Typography>
                          )}
                        </Box>
                      </TableCell>
                      <TableCell sx={{ color: 'text.secondary', maxWidth: 320 }}>
                        <Typography variant="body2" noWrap>{agent.description || '—'}</Typography>
                        {agent.instructions && (
                          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontFamily: 'monospace' }} noWrap>
                            Instructions: {agent.instructions}
                          </Typography>
                        )}
                      </TableCell>
                      <TableCell align="right" onClick={(e) => e.stopPropagation()}>
                        <Button
                          size="small"
                          variant="outlined"
                          startIcon={<VisibilityIcon fontSize="small" />}
                          onClick={() => setInspectedAgent(agent)}
                        >
                          Details
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          )}
        </CardContent>
      </Card>

      {/* Slide-Over Microsoft Foundry Agent Full Details Drawer */}
      <Drawer
        anchor="right"
        open={Boolean(inspectedAgent)}
        onClose={() => setInspectedAgent(null)}
        slotProps={{
          paper: {
            sx: {
              width: { xs: '100%', sm: 540 },
              p: 3,
              backgroundColor: (theme: any) => (theme.palette.mode === 'dark' ? '#0f172a' : '#ffffff'),
            },
          },
        }}
      >
        {inspectedAgent && (
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <Box>
                <Typography variant="h6" sx={{ fontWeight: 800 }}>
                  {inspectedAgent.name || inspectedAgent.id}
                </Typography>
                <Typography variant="caption" sx={{ fontFamily: 'monospace', color: 'text.secondary' }}>
                  ID: {inspectedAgent.id}
                  {inspectedAgent.agent_guid ? ` • GUID: ${inspectedAgent.agent_guid}` : ''}
                </Typography>
              </Box>
              <IconButton size="small" onClick={() => setInspectedAgent(null)}>
                <CloseIcon />
              </IconButton>
            </Box>

            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.8 }}>
              {inspectedAgent.version && <Chip size="small" label={`Version: ${inspectedAgent.version}`} color="primary" />}
              {inspectedAgent.kind && <Chip size="small" label={`Kind: ${inspectedAgent.kind}`} variant="outlined" />}
              {inspectedAgent.model && <Chip size="small" label={`Model: ${inspectedAgent.model}`} color="primary" variant="outlined" />}
              {inspectedAgent.state && (
                <Chip
                  size="small"
                  label={`State: ${inspectedAgent.state}`}
                  color={inspectedAgent.state === 'enabled' ? 'success' : 'default'}
                />
              )}
              {inspectedAgent.configuration_state && (
                <Chip size="small" label={`Config: ${inspectedAgent.configuration_state}`} variant="outlined" />
              )}
              {inspectedAgent.status && <Chip size="small" label={`Status: ${inspectedAgent.status}`} variant="outlined" />}
              {inspectedAgent.draft !== null && inspectedAgent.draft !== undefined && (
                <Chip size="small" label={`Draft: ${String(inspectedAgent.draft)}`} variant="outlined" />
              )}
            </Box>

            <Divider />

            <Box>
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                DESCRIPTION & TIMESTAMPS
              </Typography>
              <Typography variant="body2" sx={{ mb: 0.5 }}>
                {inspectedAgent.description || 'No description provided.'}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Created:{' '}
                {inspectedAgent.created_at_iso
                  ? new Date(inspectedAgent.created_at_iso).toLocaleString()
                  : inspectedAgent.created_at
                  ? new Date(
                      typeof inspectedAgent.created_at === 'number'
                        ? inspectedAgent.created_at * 1000
                        : inspectedAgent.created_at
                    ).toLocaleString()
                  : '—'}
                {inspectedAgent.synced_at ? ` • Synced: ${new Date(inspectedAgent.synced_at).toLocaleString()}` : ''}
              </Typography>
            </Box>

            {(inspectedAgent.temperature !== null && inspectedAgent.temperature !== undefined) ||
            (inspectedAgent.top_p !== null && inspectedAgent.top_p !== undefined) ||
            inspectedAgent.tool_choice ||
            inspectedAgent.reasoning ||
            inspectedAgent.harness ||
            inspectedAgent.cpu ||
            inspectedAgent.memory ||
            inspectedAgent.otel_agent_id ||
            inspectedAgent.workflow ? (
              <Box>
                <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                  RUNTIME & MODEL PARAMETERS
                </Typography>
                <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.6 }}>
                  {inspectedAgent.temperature !== null && inspectedAgent.temperature !== undefined && (
                    <Chip size="small" label={`temperature: ${inspectedAgent.temperature}`} variant="outlined" />
                  )}
                  {inspectedAgent.top_p !== null && inspectedAgent.top_p !== undefined && (
                    <Chip size="small" label={`top_p: ${inspectedAgent.top_p}`} variant="outlined" />
                  )}
                  {inspectedAgent.tool_choice && (
                    <Chip size="small" label={`tool_choice: ${JSON.stringify(inspectedAgent.tool_choice)}`} variant="outlined" />
                  )}
                  {inspectedAgent.cpu && <Chip size="small" label={`cpu: ${inspectedAgent.cpu}`} variant="outlined" />}
                  {inspectedAgent.memory && <Chip size="small" label={`memory: ${inspectedAgent.memory}`} variant="outlined" />}
                  {inspectedAgent.otel_agent_id && (
                    <Chip size="small" label={`otel_agent_id: ${inspectedAgent.otel_agent_id}`} variant="outlined" />
                  )}
                </Box>
                {inspectedAgent.workflow && (
                  <Box component="pre" sx={{ mt: 1, p: 1, borderRadius: 1, bgcolor: 'action.hover', fontSize: '0.75rem', overflow: 'auto', maxHeight: 140 }}>
                    {inspectedAgent.workflow}
                  </Box>
                )}
              </Box>
            ) : null}

            {inspectedAgent.instructions && (
              <Box>
                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 0.5 }}>
                  <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
                    INSTRUCTIONS / SYSTEM PROMPT
                  </Typography>
                  <IconButton size="small" onClick={() => copyToClipboard(inspectedAgent.instructions || '')}>
                    <ContentCopyIcon sx={{ fontSize: 14 }} />
                  </IconButton>
                </Box>
                <Box
                  sx={{
                    p: 1.5,
                    borderRadius: 1.5,
                    bgcolor: 'action.hover',
                    fontFamily: 'monospace',
                    fontSize: '0.8rem',
                    whiteSpace: 'pre-wrap',
                    maxHeight: 200,
                    overflowY: 'auto',
                  }}
                >
                  {inspectedAgent.instructions}
                </Box>
              </Box>
            )}

            <Box>
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                TOOLS ({(inspectedAgent.tools || []).length}) & FOUNDRY SKILLS ({(inspectedAgent.foundry_skills || []).length})
              </Typography>
              <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.6 }}>
                {(inspectedAgent.tools || []).map((t) => (
                  <Chip key={`d-tool-${t}`} size="small" label={t} />
                ))}
                {(inspectedAgent.foundry_skills || []).map((sk, idx) => (
                  <Chip
                    key={`d-skill-${idx}`}
                    size="small"
                    color="secondary"
                    variant="outlined"
                    label={sk.version ? `${sk.name} (${sk.version})` : sk.name}
                  />
                ))}
                {(inspectedAgent.tools || []).length === 0 && (inspectedAgent.foundry_skills || []).length === 0 && (
                  <Typography variant="caption" color="text.secondary">No tools or skills configured.</Typography>
                )}
              </Box>
              {inspectedAgent.tool_descriptors && inspectedAgent.tool_descriptors.length > 0 && (
                <Box
                  component="pre"
                  sx={{
                    mt: 1,
                    p: 1,
                    borderRadius: 1,
                    bgcolor: 'action.hover',
                    fontFamily: 'monospace',
                    fontSize: '0.72rem',
                    maxHeight: 140,
                    overflow: 'auto',
                  }}
                >
                  {JSON.stringify(inspectedAgent.tool_descriptors, null, 2)}
                </Box>
              )}
            </Box>

            {inspectedAgent.metadata && Object.keys(inspectedAgent.metadata).length > 0 && (
              <Box>
                <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                  METADATA TAGS
                </Typography>
                <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.6 }}>
                  {Object.entries(inspectedAgent.metadata).map(([k, v]) => (
                    <Chip key={k} size="small" variant="outlined" label={`${k}: ${String(v)}`} />
                  ))}
                </Box>
              </Box>
            )}

            {(inspectedAgent.agent_endpoint || inspectedAgent.agent_card) && (
              <Box>
                <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                  ENDPOINT & AGENT CARD
                </Typography>
                <Box
                  component="pre"
                  sx={{
                    m: 0,
                    p: 1,
                    borderRadius: 1,
                    bgcolor: 'action.hover',
                    fontFamily: 'monospace',
                    fontSize: '0.72rem',
                    maxHeight: 150,
                    overflow: 'auto',
                  }}
                >
                  {JSON.stringify(
                    {
                      agent_endpoint: inspectedAgent.agent_endpoint,
                      agent_card: inspectedAgent.agent_card,
                    },
                    null,
                    2
                  )}
                </Box>
              </Box>
            )}

            <Box>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 0.5 }}>
                <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
                  COMPLETE MICROSOFT FOUNDRY PAYLOAD (JSON)
                </Typography>
                <IconButton
                  size="small"
                  onClick={() =>
                    copyToClipboard(JSON.stringify(inspectedAgent.raw_details || inspectedAgent, null, 2))
                  }
                >
                  <ContentCopyIcon sx={{ fontSize: 14 }} />
                </IconButton>
              </Box>
              <Box
                component="pre"
                sx={{
                  m: 0,
                  p: 1.5,
                  borderRadius: 1.5,
                  bgcolor: (theme) => (theme.palette.mode === 'dark' ? '#090d16' : '#f1f5f9'),
                  fontFamily: 'monospace',
                  fontSize: '0.72rem',
                  maxHeight: 260,
                  overflow: 'auto',
                }}
              >
                {JSON.stringify(inspectedAgent.raw_details || inspectedAgent, null, 2)}
              </Box>
            </Box>
          </Box>
        )}
      </Drawer>

      {/* Microsoft Foundry Task & Change Audit History */}
      <Card sx={{ mt: 3 }}>
        <CardContent>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2, flexWrap: 'wrap', gap: 1 }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
              <HistoryIcon color="primary" />
              <Box>
                <Typography variant="h6" sx={{ fontWeight: 700 }}>
                  Microsoft Foundry Audit History ({filteredAuditEvents.length})
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Chronological log of sync runs, agent creations, skill/tool/instruction diffs, deletions, and scheduler actions
                </Typography>
              </Box>
            </Box>
            <Box sx={{ display: 'flex', gap: 1 }}>
              <Button size="small" variant="outlined" startIcon={<RefreshIcon />} onClick={loadData}>
                Refresh Audit
              </Button>
              <Button
                size="small"
                color="error"
                variant="outlined"
                startIcon={<DeleteSweepIcon />}
                onClick={handleClearAudit}
                disabled={auditEvents.length === 0}
              >
                Clear History
              </Button>
            </Box>
          </Box>

          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 1.5, mb: 2 }}>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.8 }}>
              {[
                { key: 'ALL', label: 'All' },
                { key: 'AGENT_CREATED', label: 'Created' },
                { key: 'AGENT_MODIFIED', label: 'Modified' },
                { key: 'AGENT_DELETED', label: 'Deleted' },
                { key: 'SYNC_RUN', label: 'Sync Runs' },
                { key: 'SYNC_FAILED', label: 'Failed' },
                { key: 'SCHEDULER', label: 'Scheduler / Ledger' },
              ].map((item) => (
                <Chip
                  key={item.key}
                  label={item.label}
                  size="small"
                  clickable
                  color={auditFilter === item.key ? 'primary' : 'default'}
                  variant={auditFilter === item.key ? 'filled' : 'outlined'}
                  onClick={() => setAuditFilter(item.key)}
                  sx={{ fontWeight: 600 }}
                />
              ))}
            </Box>

            <TextField
              size="small"
              placeholder="Filter by agent, ID, summary, or trigger…"
              value={auditSearch}
              onChange={(e) => setAuditSearch(e.target.value)}
              sx={{ minWidth: 260 }}
            />
          </Box>

          {filteredAuditEvents.length === 0 ? (
            <Typography variant="body2" color="text.secondary" sx={{ py: 3, textAlign: 'center' }}>
              No Microsoft Foundry audit history events match the current filter.
            </Typography>
          ) : (
            <TableContainer component={Paper} elevation={0} sx={{ border: '1px solid rgba(255,255,255,0.06)', maxHeight: 440 }}>
              <Table size="small" stickyHeader>
                <TableHead>
                  <TableRow>
                    <TableCell><strong>Timestamp</strong></TableCell>
                    <TableCell><strong>Action</strong></TableCell>
                    <TableCell><strong>Trigger</strong></TableCell>
                    <TableCell><strong>Agent</strong></TableCell>
                    <TableCell><strong>Summary & Changes</strong></TableCell>
                    <TableCell align="right"><strong>Diff</strong></TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {filteredAuditEvents.map((evt) => {
                    const toolsAdded = evt.changes?.tools_added || [];
                    const toolsRemoved = evt.changes?.tools_removed || [];
                    const skillsAdded = evt.changes?.skills_added || [];
                    const skillsRemoved = evt.changes?.skills_removed || [];

                    return (
                      <TableRow
                        key={evt.audit_id}
                        hover
                        sx={{ cursor: 'pointer' }}
                        onClick={() => setInspectedAudit(evt)}
                      >
                        <TableCell sx={{ whiteSpace: 'nowrap', fontSize: '0.78rem', color: 'text.secondary' }}>
                          <Tooltip title={evt.timestamp}>
                            <span>{new Date(evt.timestamp).toLocaleString()}</span>
                          </Tooltip>
                        </TableCell>
                        <TableCell>
                          <Chip
                            size="small"
                            label={evt.action}
                            color={getAuditActionColor(evt.action, evt.status)}
                            sx={{ fontWeight: 700, fontSize: '0.7rem' }}
                          />
                        </TableCell>
                        <TableCell>
                          <Chip size="small" label={evt.trigger} variant="outlined" sx={{ fontSize: '0.7rem' }} />
                        </TableCell>
                        <TableCell>
                          {evt.agent_name || evt.agent_id ? (
                            <Box>
                              <Typography variant="body2" sx={{ fontWeight: 600 }}>
                                {evt.agent_name || evt.agent_id}
                              </Typography>
                              {evt.agent_id && (
                                <Typography variant="caption" color="text.secondary" sx={{ fontFamily: 'monospace' }}>
                                  {evt.agent_id}
                                </Typography>
                              )}
                            </Box>
                          ) : (
                            <Typography variant="caption" color="text.secondary">
                              Project-level
                            </Typography>
                          )}
                        </TableCell>
                        <TableCell sx={{ maxWidth: 420 }}>
                          <Typography variant="body2">{evt.summary}</Typography>
                          {(toolsAdded.length > 0 ||
                            toolsRemoved.length > 0 ||
                            skillsAdded.length > 0 ||
                            skillsRemoved.length > 0) && (
                            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mt: 0.5 }}>
                              {toolsAdded.map((t) => (
                                <Chip key={`ta-${t}`} size="small" color="success" variant="outlined" label={`+ tool: ${t}`} sx={{ height: 20, fontSize: '0.68rem' }} />
                              ))}
                              {toolsRemoved.map((t) => (
                                <Chip key={`tr-${t}`} size="small" color="error" variant="outlined" label={`- tool: ${t}`} sx={{ height: 20, fontSize: '0.68rem' }} />
                              ))}
                              {skillsAdded.map((s) => (
                                <Chip key={`sa-${s}`} size="small" color="secondary" variant="outlined" label={`+ skill: ${s}`} sx={{ height: 20, fontSize: '0.68rem' }} />
                              ))}
                              {skillsRemoved.map((s) => (
                                <Chip key={`sr-${s}`} size="small" color="error" variant="outlined" label={`- skill: ${s}`} sx={{ height: 20, fontSize: '0.68rem' }} />
                              ))}
                            </Box>
                          )}
                        </TableCell>
                        <TableCell align="right" onClick={(e) => e.stopPropagation()}>
                          <Button
                            size="small"
                            variant="text"
                            startIcon={<VisibilityIcon fontSize="small" />}
                            onClick={() => setInspectedAudit(evt)}
                          >
                            Diff
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </TableContainer>
          )}
        </CardContent>
      </Card>

      {/* Slide-Over Audit Event Diff Drawer */}
      <Drawer
        anchor="right"
        open={Boolean(inspectedAudit)}
        onClose={() => setInspectedAudit(null)}
        slotProps={{
          paper: {
            sx: {
              width: { xs: '100%', sm: 540 },
              p: 3,
              backgroundColor: (theme: any) => (theme.palette.mode === 'dark' ? '#0f172a' : '#ffffff'),
            },
          },
        }}
      >
        {inspectedAudit && (
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <Box>
                <Typography variant="h6" sx={{ fontWeight: 800 }}>
                  Audit Event Diff
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ fontFamily: 'monospace' }}>
                  {inspectedAudit.audit_id} • {new Date(inspectedAudit.timestamp).toLocaleString()}
                </Typography>
              </Box>
              <IconButton size="small" onClick={() => setInspectedAudit(null)}>
                <CloseIcon />
              </IconButton>
            </Box>

            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.8 }}>
              <Chip
                size="small"
                label={inspectedAudit.action}
                color={getAuditActionColor(inspectedAudit.action, inspectedAudit.status)}
                sx={{ fontWeight: 700 }}
              />
              <Chip size="small" label={`Trigger: ${inspectedAudit.trigger}`} variant="outlined" />
              <Chip size="small" label={`Status: ${inspectedAudit.status}`} variant="outlined" />
              {inspectedAudit.details?.duration_ms !== undefined && (
                <Chip size="small" label={`${inspectedAudit.details.duration_ms} ms`} variant="outlined" />
              )}
            </Box>

            <Typography variant="body2">{inspectedAudit.summary}</Typography>

            {(inspectedAudit.agent_name || inspectedAudit.agent_id || inspectedAudit.cid || inspectedAudit.previous_cid) && (
              <Box sx={{ p: 1.5, borderRadius: 1.5, bgcolor: 'action.hover', fontFamily: 'monospace', fontSize: '0.78rem' }}>
                {inspectedAudit.agent_name && <div>Agent: {inspectedAudit.agent_name}</div>}
                {inspectedAudit.agent_id && <div>Foundry ID: {inspectedAudit.agent_id}</div>}
                {inspectedAudit.previous_cid && <div>Previous CID: {inspectedAudit.previous_cid}</div>}
                {inspectedAudit.cid && <div>Current CID: {inspectedAudit.cid}</div>}
              </Box>
            )}

            <Divider />

            {inspectedAudit.changes?.field_changes &&
              Object.keys(inspectedAudit.changes.field_changes).length > 0 && (
                <Box>
                  <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 1 }}>
                    FIELD-LEVEL CHANGES (BEFORE → AFTER)
                  </Typography>
                  <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
                    {Object.entries(inspectedAudit.changes.field_changes).map(([field, diff]) => (
                      <Box
                        key={field}
                        sx={{
                          p: 1.2,
                          borderRadius: 1.5,
                          border: '1px solid',
                          borderColor: 'divider',
                          bgcolor: 'action.hover',
                        }}
                      >
                        <Typography variant="caption" sx={{ fontWeight: 800, textTransform: 'uppercase' }}>
                          {field}
                        </Typography>
                        <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 1, mt: 0.5 }}>
                          <Box>
                            <Typography variant="caption" color="error.main" sx={{ fontWeight: 700 }}>
                              Before
                            </Typography>
                            <Box
                              component="pre"
                              sx={{ m: 0, fontFamily: 'monospace', fontSize: '0.72rem', whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}
                            >
                              {diff.before === null || diff.before === undefined
                                ? '—'
                                : typeof diff.before === 'string'
                                ? diff.before
                                : JSON.stringify(diff.before, null, 2)}
                            </Box>
                          </Box>
                          <Box>
                            <Typography variant="caption" color="success.main" sx={{ fontWeight: 700 }}>
                              After
                            </Typography>
                            <Box
                              component="pre"
                              sx={{ m: 0, fontFamily: 'monospace', fontSize: '0.72rem', whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}
                            >
                              {diff.after === null || diff.after === undefined
                                ? '—'
                                : typeof diff.after === 'string'
                                ? diff.after
                                : JSON.stringify(diff.after, null, 2)}
                            </Box>
                          </Box>
                        </Box>
                      </Box>
                    ))}
                  </Box>
                </Box>
              )}

            <Box>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 0.5 }}>
                <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
                  RAW AUDIT EVENT (JSON)
                </Typography>
                <IconButton size="small" onClick={() => copyToClipboard(JSON.stringify(inspectedAudit, null, 2))}>
                  <ContentCopyIcon sx={{ fontSize: 14 }} />
                </IconButton>
              </Box>
              <Box
                component="pre"
                sx={{
                  m: 0,
                  p: 1.5,
                  borderRadius: 1.5,
                  bgcolor: (theme) => (theme.palette.mode === 'dark' ? '#090d16' : '#f1f5f9'),
                  fontFamily: 'monospace',
                  fontSize: '0.72rem',
                  maxHeight: 240,
                  overflow: 'auto',
                }}
              >
                {JSON.stringify(inspectedAudit, null, 2)}
              </Box>
            </Box>
          </Box>
        )}
      </Drawer>
    </Box>
  );
};
