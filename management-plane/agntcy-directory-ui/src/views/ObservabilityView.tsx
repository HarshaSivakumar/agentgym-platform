import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Grid,
  Card,
  CardContent,
  Button,
  Chip,
  Alert,
  CircularProgress,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  LinearProgress,
  Tabs,
  Tab,
  IconButton,
  TextField,
  FormControlLabel,
  Switch,
} from '@mui/material';
import AssessmentIcon from '@mui/icons-material/Assessment';
import RefreshIcon from '@mui/icons-material/Refresh';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import WarningAmberIcon from '@mui/icons-material/WarningAmber';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import HubIcon from '@mui/icons-material/Hub';
import DeleteSweepIcon from '@mui/icons-material/DeleteSweep';
import CloseIcon from '@mui/icons-material/Close';
import FileDownloadIcon from '@mui/icons-material/FileDownload';

import {
  listObservabilitySessions,
  getObservabilitySession,
  getObservabilityMetrics,
  getObservabilityTopology,
  executeMasWorkflow,
  clearObservabilitySessions,
  getSyncLedger,
} from '../api';
import type {
  ObservabilityMetrics,
  ObservabilitySessionSummary,
  MasTopology,
} from '../types';

export const ObservabilityView: React.FC = () => {
  const [metrics, setMetrics] = useState<ObservabilityMetrics | null>(null);
  const [sessions, setSessions] = useState<ObservabilitySessionSummary[]>([]);
  const [topology, setTopology] = useState<MasTopology | null>(null);
  const [syncedAgents, setSyncedAgents] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [executingWorkflow, setExecutingWorkflow] = useState(false);
  const [workflowError, setWorkflowError] = useState<string | null>(null);
  const [workflowSuccess, setWorkflowSuccess] = useState<string | null>(null);

  // Selected session for detailed inspection
  const [selectedSession, setSelectedSession] = useState<any | null>(null);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [inspectOpen, setInspectOpen] = useState(false);
  const [detailTab, setDetailTab] = useState(0);

  const [autoRefresh, setAutoRefresh] = useState(false);
  const [customTaskPrompt, setCustomTaskPrompt] = useState('');
  const [customAgentsInput, setCustomAgentsInput] = useState<string>('');

  const fetchData = async () => {
    setLoading(true);
    try {
      const [mRes, sRes, tRes, ledgerRes] = await Promise.allSettled([
        getObservabilityMetrics(),
        listObservabilitySessions(50),
        getObservabilityTopology(),
        getSyncLedger(),
      ]);

      if (mRes.status === 'fulfilled') setMetrics(mRes.value);
      if (sRes.status === 'fulfilled') setSessions(sRes.value.sessions || []);
      if (tRes.status === 'fulfilled') setTopology(tRes.value);
      if (ledgerRes.status === 'fulfilled' && ledgerRes.value?.ledger) {
        const names = Object.values(ledgerRes.value.ledger).map(
          (item: any) => item.name || item.agent_id || 'Unnamed-Agent'
        );
        setSyncedAgents(names);
      }
    } catch (err) {
      console.error('Failed to fetch observability data:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  useEffect(() => {
    if (!autoRefresh) return;
    const interval = setInterval(() => {
      fetchData();
    }, 5000);
    return () => clearInterval(interval);
  }, [autoRefresh]);

  const handleExecuteProductionWorkflow = async () => {
    setWorkflowError(null);
    setWorkflowSuccess(null);

    const enteredAgents = customAgentsInput
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    const agentsToRun =
      enteredAgents.length > 0 ? enteredAgents : syncedAgents.length > 0 ? syncedAgents : [];

    if (agentsToRun.length === 0) {
      setWorkflowError(
        'No agents available. Please enter target agent names (e.g. Risk-Assessor, Portfolio-Manager) or sync agents in the Foundry Sync tab.'
      );
      return;
    }

    setExecutingWorkflow(true);
    try {
      const res = await executeMasWorkflow(
        customTaskPrompt || 'Execute production multi-agent attestation and directory publishing.',
        'Enterprise Production Workflow',
        agentsToRun
      );
      setWorkflowSuccess(res.message || 'Workflow executed and persisted successfully.');
      await fetchData();
    } catch (err: any) {
      const msg = err?.response?.data?.detail || err?.message || 'Workflow execution failed.';
      setWorkflowError(msg);
    } finally {
      setExecutingWorkflow(false);
    }
  };

  const handleExportJson = (dataToExport: any, filename = 'mas_telemetry_trace.json') => {
    const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(dataToExport, null, 2));
    const downloadAnchor = document.createElement('a');
    downloadAnchor.setAttribute('href', dataStr);
    downloadAnchor.setAttribute('download', filename);
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
  };

  const handleInspect = async (sessionId: string) => {
    setInspectLoading(true);
    setInspectOpen(true);
    try {
      const data = await getObservabilitySession(sessionId);
      setSelectedSession(data);
    } catch (err) {
      console.error('Failed to inspect session:', err);
    } finally {
      setInspectLoading(false);
    }
  };

  const handleClear = async () => {
    try {
      await clearObservabilitySessions();
      await fetchData();
    } catch (err) {
      console.error(err);
    }
  };

  const evaluation = selectedSession?.evaluation;

  return (
    <Box>
      {/* Header */}
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
        <Box>
          <Typography variant="h5" sx={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: 1 }}>
            <AssessmentIcon color="primary" /> Multi-Agent Observability & Evaluation
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Telemetry tracing, handoff flow graphs, loop detection, and dimensional performance evaluation across the Internet of Agents.
          </Typography>
        </Box>
        <Box sx={{ display: 'flex', gap: 1.5, alignItems: 'center' }}>
          <FormControlLabel
            control={
              <Switch
                size="small"
                checked={autoRefresh}
                onChange={(e) => setAutoRefresh(e.target.checked)}
              />
            }
            label={<Typography variant="caption" sx={{ fontWeight: 600 }}>Auto-Refresh</Typography>}
          />
          <Button
            variant="outlined"
            size="small"
            startIcon={<FileDownloadIcon />}
            onClick={() => handleExportJson(sessions, 'mas_all_sessions_telemetry.json')}
            disabled={sessions.length === 0}
          >
            Export All
          </Button>
          <Button
            variant="outlined"
            size="small"
            startIcon={<RefreshIcon />}
            onClick={fetchData}
            disabled={loading}
          >
            Refresh
          </Button>
          <Button
            variant="outlined"
            color="error"
            size="small"
            startIcon={<DeleteSweepIcon />}
            onClick={handleClear}
          >
            Clear Traces
          </Button>
        </Box>
      </Box>

      {/* KPI Metrics Cards */}
      <Grid container spacing={2.5} sx={{ mb: 4 }}>
        <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
          <Card>
            <CardContent>
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600, textTransform: 'uppercase' }}>
                System Efficiency
              </Typography>
              <Typography variant="h4" sx={{ my: 0.5, fontWeight: 800, color: (metrics?.average_efficiency || 0) >= 80 ? 'success.main' : 'warning.main' }}>
                {metrics ? `${metrics.average_efficiency}%` : '—'}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Optimal vs actual step ratio
              </Typography>
            </CardContent>
          </Card>
        </Grid>

        <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
          <Card>
            <CardContent>
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600, textTransform: 'uppercase' }}>
                Loop Incident Rate
              </Typography>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, my: 0.5 }}>
                <Typography variant="h4" sx={{ fontWeight: 800, color: (metrics?.loop_incident_rate_pct || 0) > 0 ? 'error.main' : 'success.main' }}>
                  {metrics ? `${metrics.loop_incident_rate_pct}%` : '0%'}
                </Typography>
                {(metrics?.loop_incident_rate_pct || 0) > 0 && <WarningAmberIcon color="error" />}
              </Box>
              <Typography variant="caption" color="text.secondary">
                Cyclic oscillation alert rate
              </Typography>
            </CardContent>
          </Card>
        </Grid>

        <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
          <Card>
            <CardContent>
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600, textTransform: 'uppercase' }}>
                Quality Score (MAS-QS)
              </Typography>
              <Typography variant="h4" sx={{ my: 0.5, fontWeight: 800, color: 'primary.main' }}>
                {metrics ? `${metrics.average_quality_score}/100` : '—'}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Composite evaluation score
              </Typography>
            </CardContent>
          </Card>
        </Grid>

        <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
          <Card>
            <CardContent>
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600, textTransform: 'uppercase' }}>
                Avg Session Latency
              </Typography>
              <Typography variant="h4" sx={{ my: 0.5, fontWeight: 800 }}>
                {metrics ? `${metrics.avg_duration_ms} ms` : '—'}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Multi-agent execution time
              </Typography>
            </CardContent>
          </Card>
        </Grid>

        <Grid size={{ xs: 12, sm: 6, md: 2.4 }}>
          <Card>
            <CardContent>
              <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600, textTransform: 'uppercase' }}>
                Total Cost & Tokens
              </Typography>
              <Typography variant="h4" sx={{ my: 0.5, fontWeight: 800, color: 'info.main' }}>
                {metrics ? `$${metrics.total_cost_usd}` : '$0.00'}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                {metrics ? `${metrics.total_tokens_consumed.toLocaleString()} tokens` : '0 tokens'}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      {/* Enterprise Multi-Agent Workflow Execution Engine */}
      <Card sx={{ mb: 4, bgcolor: 'background.paper', border: '1px solid rgba(2, 132, 199, 0.25)', borderRadius: 2 }}>
        <CardContent sx={{ p: 2.5 }}>
          <Box sx={{ mb: 2 }}>
            <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 0.5 }}>
              Enterprise Multi-Agent Workflow Engine
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Execute collaborative workflows across autonomous agents with real-time OpenTelemetry distributed tracing, persistent PostgreSQL/Redis storage, and dimensional evaluation scoring.
            </Typography>
          </Box>

          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            {workflowError && (
              <Alert severity="error" onClose={() => setWorkflowError(null)} sx={{ borderRadius: 2 }}>
                {workflowError}
              </Alert>
            )}
            {workflowSuccess && (
              <Alert severity="success" onClose={() => setWorkflowSuccess(null)} sx={{ borderRadius: 2 }}>
                {workflowSuccess}
              </Alert>
            )}

            <TextField
              fullWidth
              size="small"
              label="Production Task Prompt"
              value={customTaskPrompt}
              onChange={(e) => setCustomTaskPrompt(e.target.value)}
              placeholder="Enter enterprise task for multi-agent synthesis, verification, and attestation..."
            />

            <TextField
              fullWidth
              size="small"
              label="Target Participating Agents (comma-separated)"
              value={customAgentsInput}
              onChange={(e) => setCustomAgentsInput(e.target.value)}
              placeholder={
                syncedAgents.length > 0
                  ? `Defaulting to synced agents: ${syncedAgents.join(', ')}`
                  : 'Enter agent names, e.g.: Portfolio-Manager, Risk-Assessor, Compliance-Officer'
              }
              helperText={
                syncedAgents.length > 0
                  ? `Found ${syncedAgents.length} synced agent(s) from Microsoft Azure AI Foundry. Leave blank to run all synced agents, or specify custom agent names.`
                  : 'No agents currently synced from Azure Foundry. Enter agent names above to execute them.'
              }
            />

            {syncedAgents.length > 0 && (
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
                <Typography variant="caption" sx={{ fontWeight: 600, color: 'text.secondary' }}>
                  Click to select synced agent:
                </Typography>
                {syncedAgents.map((name) => {
                  const isSelected = customAgentsInput.includes(name);
                  return (
                    <Chip
                      key={name}
                      label={name}
                      size="small"
                      color={isSelected ? 'primary' : 'default'}
                      variant={isSelected ? 'filled' : 'outlined'}
                      clickable
                      onClick={() => {
                        const current = customAgentsInput
                          .split(',')
                          .map((s) => s.trim())
                          .filter(Boolean);
                        const next = current.includes(name)
                          ? current.filter((x) => x !== name)
                          : [...current, name];
                        setCustomAgentsInput(next.join(', '));
                      }}
                    />
                  );
                })}
              </Box>
            )}

            <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
              <Button
                variant="contained"
                color="primary"
                startIcon={executingWorkflow ? <CircularProgress size={16} color="inherit" /> : <PlayArrowIcon />}
                onClick={handleExecuteProductionWorkflow}
                disabled={executingWorkflow}
                sx={{ px: 3, py: 0.9, fontWeight: 700, textTransform: 'none' }}
              >
                {executingWorkflow ? 'Executing Workflow…' : 'Execute Workflow'}
              </Button>
            </Box>
          </Box>
        </CardContent>
      </Card>

      {/* Multi-Agent IoA Topology Visualizer */}
      <Card sx={{ mb: 4 }}>
        <CardContent>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
            <Typography variant="subtitle1" sx={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: 1 }}>
              <HubIcon color="secondary" /> Internet of Agents (IoA) Topology & Communication Mesh
            </Typography>
            <Chip size="small" label="Live Telemetry Graph" color="secondary" variant="outlined" />
          </Box>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Real-time multi-agent interaction graph depicting participating autonomous nodes, directed task handoffs, and communication volumes.
          </Typography>

          {(topology?.nodes || []).length === 0 ? (
            <Alert severity="info" sx={{ my: 1.5, borderRadius: 2 }}>
              No active agents discovered yet. Sync your agents from <strong>Microsoft Azure AI Foundry</strong> in the Foundry Sync tab or execute a production task to dynamically populate the communication topology.
            </Alert>
          ) : (
            <Grid container spacing={2}>
              {(topology?.nodes || []).map((node) => (
                <Grid size={{ xs: 12, sm: 6, md: 4, lg: 2 }} key={node.name}>
                  <Paper
                    elevation={0}
                    sx={{
                      p: 2,
                      textAlign: 'center',
                      bgcolor: node.type === 'infrastructure' ? 'rgba(14, 165, 233, 0.08)' : 'rgba(139, 92, 246, 0.08)',
                      border: '1px solid',
                      borderColor: node.type === 'infrastructure' ? 'rgba(14, 165, 233, 0.25)' : 'rgba(139, 92, 246, 0.25)',
                      borderRadius: 2,
                    }}
                  >
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, fontSize: '0.85rem' }}>
                      {node.name}
                    </Typography>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 1 }}>
                      {node.role}
                    </Typography>
                    <Chip
                      size="small"
                      label={node.type.toUpperCase()}
                      color={node.type === 'infrastructure' ? 'info' : 'primary'}
                      sx={{ fontSize: '0.65rem', height: 18 }}
                    />
                  </Paper>
                </Grid>
              ))}
            </Grid>
          )}

          {/* Active Edges Summary */}
          {topology && topology.edges.length > 0 && (
            <Box sx={{ mt: 3, p: 1.5, bgcolor: 'background.default', borderRadius: 1.5 }}>
              <Typography variant="caption" sx={{ fontWeight: 700, textTransform: 'uppercase', color: 'text.secondary', display: 'block', mb: 1 }}>
                Observed Interaction Handoff Edges ({topology.edges.length})
              </Typography>
              <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
                {topology.edges.map((e, idx) => (
                  <Chip
                    key={idx}
                    size="small"
                    variant="outlined"
                    label={`${e.source} ➔ ${e.target} (${e.count}x)`}
                  />
                ))}
              </Box>
            </Box>
          )}
        </CardContent>
      </Card>

      {/* Monitored Sessions Table */}
      <Card>
        <CardContent>
          <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 2 }}>
            Monitored Sessions & Evaluation Log
          </Typography>

          {sessions.length === 0 ? (
            <Alert severity="info" sx={{ mt: 1 }}>
              No multi-agent sessions observed yet. Click "Run Optimal Workflow" above to generate live telemetry.
            </Alert>
          ) : (
            <TableContainer component={Paper} elevation={0} sx={{ border: '1px solid rgba(255,255,255,0.06)' }}>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell><strong>Session ID</strong></TableCell>
                    <TableCell><strong>Workflow Name</strong></TableCell>
                    <TableCell><strong>Duration</strong></TableCell>
                    <TableCell><strong>Agents Involved</strong></TableCell>
                    <TableCell><strong>Loops Detected</strong></TableCell>
                    <TableCell><strong>Evaluation Score</strong></TableCell>
                    <TableCell><strong>Status</strong></TableCell>
                    <TableCell align="right"><strong>Action</strong></TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {sessions.map((sess) => (
                    <TableRow key={sess.session_id} hover>
                      <TableCell sx={{ fontFamily: 'monospace', fontSize: '0.8rem' }}>
                        {sess.session_id}
                      </TableCell>
                      <TableCell sx={{ fontWeight: 600 }}>{sess.workflow_name}</TableCell>
                      <TableCell>{sess.duration_ms} ms</TableCell>
                      <TableCell>
                        <Box sx={{ display: 'flex', gap: 0.5, flexWrap: 'wrap' }}>
                          {sess.agents.map((ag) => (
                            <Chip key={ag} size="small" label={ag} sx={{ fontSize: '0.7rem' }} />
                          ))}
                        </Box>
                      </TableCell>
                      <TableCell>
                        {sess.loop_count > 0 ? (
                          <Chip
                            size="small"
                            color="error"
                            label={`${sess.loop_count} Loop Anomaly`}
                            icon={<WarningAmberIcon />}
                          />
                        ) : (
                          <Chip
                            size="small"
                            color="success"
                            variant="outlined"
                            label="0 (Optimal)"
                            icon={<CheckCircleIcon />}
                          />
                        )}
                      </TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          color={sess.overall_score >= 85 ? 'success' : (sess.overall_score >= 65 ? 'warning' : 'error')}
                          label={`${sess.overall_score}% (${sess.grade})`}
                        />
                      </TableCell>
                      <TableCell>
                        <Chip size="small" label={sess.status.toUpperCase()} color={sess.status === 'completed' ? 'success' : 'error'} />
                      </TableCell>
                      <TableCell align="right">
                        <Button
                          size="small"
                          variant="outlined"
                          onClick={() => handleInspect(sess.session_id)}
                        >
                          Inspect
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

      {/* Session Detail & Evaluation Inspector Dialog */}
      <Dialog
        open={inspectOpen}
        onClose={() => setInspectOpen(false)}
        maxWidth="md"
        fullWidth
      >
        <DialogTitle sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <Box>
            <Typography variant="h6" sx={{ fontWeight: 700 }}>
              Session Evaluation & Telemetry Inspector
            </Typography>
            <Typography variant="caption" sx={{ fontFamily: 'monospace', color: 'text.secondary' }}>
              {selectedSession?.session_id}
            </Typography>
          </Box>
          <IconButton onClick={() => setInspectOpen(false)}>
            <CloseIcon />
          </IconButton>
        </DialogTitle>

        <DialogContent dividers>
          {inspectLoading ? (
            <Box sx={{ p: 4, textAlign: 'center' }}>
              <CircularProgress />
            </Box>
          ) : selectedSession ? (
            <Box>
              <Tabs value={detailTab} onChange={(_, v) => setDetailTab(v)} sx={{ mb: 2, borderBottom: 1, borderColor: 'divider' }}>
                <Tab label="Evaluation Scorecard" />
                <Tab label="Agent Spans & Telemetry" />
                <Tab label="Raw JSON" />
              </Tabs>

              {/* Tab 0: Evaluation Scorecard */}
              {detailTab === 0 && evaluation && (
                <Box>
                  {/* Overall Grade Banner */}
                  <Box
                    sx={{
                      p: 2,
                      mb: 3,
                      borderRadius: 2,
                      bgcolor: evaluation.overall_score >= 80 ? 'rgba(34, 197, 94, 0.1)' : 'rgba(239, 68, 68, 0.1)',
                      border: '1px solid',
                      borderColor: evaluation.overall_score >= 80 ? 'rgba(34, 197, 94, 0.3)' : 'rgba(239, 68, 68, 0.3)',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                    }}
                  >
                    <Box>
                      <Typography variant="h5" sx={{ fontWeight: 800 }}>
                        Overall Score: {evaluation.overall_score} / 100
                      </Typography>
                      <Typography variant="body2" color="text.secondary">
                        Classification: <strong>{evaluation.grade}</strong>
                      </Typography>
                    </Box>
                    <Chip
                      label={evaluation.grade}
                      color={evaluation.overall_score >= 80 ? 'success' : 'error'}
                      sx={{ fontWeight: 700 }}
                    />
                  </Box>

                  {/* Dimensional Gauges */}
                  <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1.5, textTransform: 'uppercase' }}>
                    Dimensional Performance Metrics
                  </Typography>
                  <Grid container spacing={2} sx={{ mb: 3 }}>
                    {Object.entries(evaluation.dimensions || {}).map(([dim, val]: [string, any]) => (
                      <Grid size={{ xs: 12, sm: 6, md: 2.4 }} key={dim}>
                        <Paper elevation={0} sx={{ p: 1.5, bgcolor: 'background.default', borderRadius: 1.5 }}>
                          <Typography variant="caption" color="text.secondary" sx={{ textTransform: 'capitalize' }}>
                            {dim.replace('_', ' ')}
                          </Typography>
                          <Typography variant="h6" sx={{ fontWeight: 700, my: 0.5 }}>
                            {val}%
                          </Typography>
                          <LinearProgress
                            variant="determinate"
                            value={val}
                            color={val >= 80 ? 'success' : (val >= 60 ? 'warning' : 'error')}
                            sx={{ height: 6, borderRadius: 1 }}
                          />
                        </Paper>
                      </Grid>
                    ))}
                  </Grid>

                  {/* Diagnostic Findings */}
                  <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1, textTransform: 'uppercase' }}>
                    Diagnostic Findings & Loop Analysis
                  </Typography>
                  <Box sx={{ mb: 3 }}>
                    {(evaluation.diagnostic_findings || []).map((finding: string, i: number) => (
                      <Alert
                        key={i}
                        severity={finding.includes('loop') || finding.includes('Cyclic') ? 'warning' : 'info'}
                        sx={{ mb: 1 }}
                      >
                        {finding}
                      </Alert>
                    ))}
                  </Box>

                  {/* Actionable Recommendations */}
                  <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1, textTransform: 'uppercase' }}>
                    Engine Recommendations
                  </Typography>
                  <Box sx={{ p: 2, bgcolor: 'background.default', borderRadius: 1.5 }}>
                    <ul style={{ margin: 0, paddingLeft: 20 }}>
                      {(evaluation.recommendations || []).map((rec: string, i: number) => (
                        <li key={i} style={{ marginBottom: 6 }}>
                          <Typography variant="body2">{rec}</Typography>
                        </li>
                      ))}
                    </ul>
                  </Box>
                </Box>
              )}

              {/* Tab 1: Agent Spans & Telemetry */}
              {detailTab === 1 && (
                <Box>
                  <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1.5 }}>
                    Recorded Spans DAG ({selectedSession.spans?.length || 0})
                  </Typography>
                  {(selectedSession.spans || []).length === 0 ? (
                    <Alert severity="info">Local in-memory spans captured for this execution.</Alert>
                  ) : (
                    <TableContainer component={Paper} elevation={0}>
                      <Table size="small">
                        <TableHead>
                          <TableRow>
                            <TableCell><strong>Span Name</strong></TableCell>
                            <TableCell><strong>Duration</strong></TableCell>
                            <TableCell><strong>Status</strong></TableCell>
                          </TableRow>
                        </TableHead>
                        <TableBody>
                          {selectedSession.spans.map((sp: any, idx: number) => (
                            <TableRow key={idx}>
                              <TableCell sx={{ fontFamily: 'monospace' }}>{sp.name}</TableCell>
                              <TableCell>{sp.duration_ms} ms</TableCell>
                              <TableCell><Chip size="small" label={sp.status} color="success" /></TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </TableContainer>
                  )}

                  <Box sx={{ mt: 3 }}>
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                      Agent Handoff Path
                    </Typography>
                    <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap' }}>
                      {(selectedSession.handoff_sequence || []).map((step: string, idx: number) => (
                        <Chip
                          key={idx}
                          label={`${idx + 1}. ${step}`}
                          color={idx === 0 ? 'primary' : 'default'}
                        />
                      ))}
                    </Box>
                  </Box>
                </Box>
              )}

              {/* Tab 2: Raw JSON */}
              {detailTab === 2 && (
                <Box sx={{ p: 1.5, bgcolor: 'background.default', borderRadius: 1, maxHeight: 400, overflowY: 'auto' }}>
                  <pre style={{ margin: 0, fontSize: '0.8rem' }}>
                    {JSON.stringify(selectedSession, null, 2)}
                  </pre>
                </Box>
              )}
            </Box>
          ) : null}
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 2, justifyContent: 'space-between' }}>
          <Button
            size="small"
            startIcon={<FileDownloadIcon />}
            variant="outlined"
            onClick={() => handleExportJson(selectedSession, `${selectedSession?.session_id || 'session'}_trace.json`)}
          >
            Export Trace (JSON)
          </Button>
          <Button onClick={() => setInspectOpen(false)} variant="contained">Close</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};
