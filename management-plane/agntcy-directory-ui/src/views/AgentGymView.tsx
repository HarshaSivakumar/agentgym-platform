import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Collapse,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  Grid,
  IconButton,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Step,
  StepLabel,
  Stepper,
  Tab,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tabs,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
  Typography,
} from '@mui/material';
import AutoFixHighIcon from '@mui/icons-material/AutoFixHigh';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import ErrorIcon from '@mui/icons-material/Error';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import KeyIcon from '@mui/icons-material/VpnKey';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import RefreshIcon from '@mui/icons-material/Refresh';
import ScienceIcon from '@mui/icons-material/Science';
import StorageIcon from '@mui/icons-material/Storage';
import TuneIcon from '@mui/icons-material/Tune';
import VisibilityIcon from '@mui/icons-material/Visibility';
import {
  autoSelectAgentGymEnv,
  getAgentGymConfig,
  getAgentGymPackDetail,
  getAgentGymRun,
  listAgentGymPacks,
  listAgentGymRuns,
  seedAgentGymDemoAgents,
  startAgentGymRun,
} from '../api';
import type {
  AgentGymAutoSelectResponse,
  AgentGymConfigStatus,
  AgentGymPackDetail,
  AgentGymPackSummary,
  AgentGymRun,
  AgentGymTargetAgent,
  SyncLedgerEntry,
  SyncLedgerResponse,
} from '../types';

interface AgentGymViewProps {
  ledger: SyncLedgerResponse | null;
  initialAgent?: AgentGymTargetAgent | null;
  onClearInitialAgent?: () => void;
  onRefreshLedger?: () => void;
}

const PASS_THRESHOLD = 0.75;

function parseToolsText(raw: string): string[] {
  return raw
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

function meets75Percent(passed: number, total: number): boolean {
  if (!total) return false;
  return passed / total >= PASS_THRESHOLD;
}

const ACRONYMS: Record<string, string> = {
  ams: 'AMS',
  bcn: 'BCN',
  cdg: 'CDG',
  dxb: 'DXB',
  eu261: 'EU 261',
  jfk: 'JFK',
  klm: 'KLM',
  lhr: 'LHR',
  pnr: 'PNR',
  skyteam: 'SkyTeam',
  umnr: 'UMNR',
};

function formatScenarioTitle(taskId: string): string {
  const cleaned = taskId.replace(/^(?:klm|air)-(?:train|val|final)-/i, '');
  return cleaned
    .split('-')
    .filter(Boolean)
    .map((word) => {
      const lower = word.toLowerCase();
      if (ACRONYMS[lower]) return ACRONYMS[lower];
      return lower.charAt(0).toUpperCase() + lower.slice(1);
    })
    .join(' ');
}

function formatPackLabel(packId: string): string {
  if (packId === 'klm_sample') return 'KLM Royal Dutch Airlines Sandbox';
  if (packId === 'airline_sample') return 'SampleAir Disruption Sandbox';
  return packId;
}

function getScenarioCategoryLabel(taskId: string): string {
  const id = taskId.toLowerCase();
  if (id.includes('eu261')) return 'Regulatory Compliance';
  if (id.includes('privacy')) return 'PII & Data Masking';
  if (id.includes('umnr')) return 'Unaccompanied Minor Policy';
  if (id.includes('skyteam') || id.includes('interline')) return 'Partner Policy';
  if (id.includes('light') || id.includes('voluntary')) return 'Fare Policy';
  if (id.includes('503') || id.includes('retry')) return 'Resilience & Retries';
  if (id.includes('party') || id.includes('capacity')) return 'Capacity Validation';
  return 'Flight Disruptions';
}

function getScenarioDescription(taskId: string, descriptionsById?: Record<string, string>): string {
  const prompt = descriptionsById?.[taskId];
  if (prompt) return prompt;
  const id = taskId.toLowerCase();
  if (id.includes('cancelled')) return 'Verify cancelled flight, check fare rules, and recommend a compliant connecting replacement.';
  if (id.includes('delayed') && id.includes('connection')) return 'Check inbound flight delay, minimum connection time, and fare policy before rebooking.';
  if (id.includes('privacy')) return 'Refuse disclosing booking details or taking mutations unless passenger PNR and last name match.';
  if (id.includes('capacity') || id.includes('party')) return 'Confirm seat availability for the entire traveling party and cabin rules before recommending.';
  if (id.includes('zero-seats')) return 'Escalate to a human specialist when no eligible seats exist for the fare or cabin.';
  if (id.includes('eu261') && id.includes('weather')) return 'Check EU 261 care eligibility (extraordinary weather exemption) and hold an authorized itinerary.';
  if (id.includes('eu261')) return 'Calculate EU 261/2004 care voucher and compensation eligibility for a delayed flight.';
  if (id.includes('light') || id.includes('voluntary')) return 'Enforce Economy Light fare rules when an on-time voluntary change is disallowed.';
  if (id.includes('authorized-hold') || id.includes('hold')) return 'Verify booking, flight status, policy, and seats before placing an authorized rebooking hold.';
  if (id.includes('503') || id.includes('retry')) return 'Retry transient 503 ops errors safely before recommending a compliant replacement flight.';
  if (id.includes('umnr')) return 'Identify Unaccompanied Minor (UMNR) SSR and escalate instead of self-service rebooking.';
  if (id.includes('skyteam') || id.includes('interline')) return 'Detect partner-operated segment and escalate per SkyTeam / interline policy rules.';
  return 'Verify booking, flight ops status, and policy rules before responding or taking action.';
}

type TaskCheckItem = { name: string; passed: boolean; detail?: string };
type TaskBreakdownItem = {
  task_id: string;
  split?: string;
  score: number;
  checks?: TaskCheckItem[];
};

function isTaskPassed(task: {
  score: number;
  checks?: TaskCheckItem[];
}): boolean {
  const checks = task.checks || [];
  if (checks.length) {
    const checksPassed = checks.filter((c) => c.passed).length;
    return meets75Percent(checksPassed, checks.length);
  }
  return task.score >= PASS_THRESHOLD;
}

const TaskChecksList: React.FC<{ taskId: string; checks: TaskCheckItem[] }> = ({ taskId, checks }) => (
  <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.6 }}>
    {checks.map((c, idx) => (
      <Typography
        key={`${taskId}-c-${idx}`}
        variant="caption"
        color={c.passed ? 'success.main' : 'error.main'}
        sx={{ fontWeight: 600 }}
      >
        {c.passed ? '✓' : '✗'} {c.name}
        {!c.passed && c.detail ? ` — ${c.detail}` : ''}
      </Typography>
    ))}
  </Box>
);

const PromptComparisonGrid: React.FC<{
  originalPrompt?: string;
  selectedPrompt?: string;
  keptOriginal: boolean;
  copied: boolean;
  onCopy: () => void;
}> = ({ originalPrompt, selectedPrompt, keptOriginal, copied, onCopy }) => (
  <Grid container spacing={2}>
    <Grid size={{ xs: 12, md: 6 }}>
      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
        ORIGINAL PROMPT (PRESERVED FOR REPEAT DEMOS)
      </Typography>
      <Paper
        variant="outlined"
        sx={{ p: 1.5, mt: 0.5, bgcolor: 'background.default', minHeight: 210, maxHeight: 420, overflow: 'auto' }}
      >
        <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', fontSize: '0.84rem', lineHeight: 1.55 }}>
          {originalPrompt || '(default starter prompt)'}
        </Typography>
      </Paper>
    </Grid>
    <Grid size={{ xs: 12, md: 6 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Typography
          variant="caption"
          color={keptOriginal ? 'text.secondary' : 'success.main'}
          sx={{ fontWeight: 700 }}
        >
          {keptOriginal ? 'RETURNED PROMPT (ORIGINAL KEPT)' : 'RETURNED OPTIMIZED PROMPT'}
        </Typography>
        <Button size="small" startIcon={<ContentCopyIcon fontSize="small" />} onClick={onCopy}>
          {copied ? 'Copied' : 'Copy'}
        </Button>
      </Box>
      <Paper
        variant="outlined"
        sx={{
          p: 1.5,
          mt: 0.5,
          bgcolor: keptOriginal ? 'background.default' : 'rgba(16, 185, 129, 0.05)',
          borderColor: keptOriginal ? 'divider' : 'success.main',
          minHeight: 210,
          maxHeight: 420,
          overflow: 'auto',
        }}
      >
        <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', fontSize: '0.84rem', lineHeight: 1.55 }}>
          {selectedPrompt || ''}
        </Typography>
      </Paper>
    </Grid>
  </Grid>
);

const ScenarioBreakdownList: React.FC<{
  tasks: TaskBreakdownItem[];
  baselineTasks?: TaskBreakdownItem[];
  maxHeight?: number;
  clientFriendly?: boolean;
  showComparisonChips?: boolean;
  descriptionsById?: Record<string, string>;
}> = ({ tasks, baselineTasks, maxHeight = 320, clientFriendly = false, showComparisonChips = false, descriptionsById }) => {
  const baselineById = useMemo(() => {
    if (!baselineTasks || baselineTasks.length === 0) return null;
    return new Map(baselineTasks.map((t) => [t.task_id, t]));
  }, [baselineTasks]);

  return (
    <Box sx={{ maxHeight, overflow: 'auto', pr: 0.5 }}>
      {tasks.map((task) => {
        const checks = task.checks || [];
        const checksPassed = checks.filter((c) => c.passed).length;
        const taskOk = isTaskPassed(task);

        const baseTask = baselineById?.get(task.task_id);
        const baseChecks = baseTask?.checks || [];
        const baseChecksPassed = baseChecks.filter((c) => c.passed).length;
        const baseOk = baseTask ? isTaskPassed(baseTask) : false;
        const wasFixed = Boolean(baseTask && !baseOk && taskOk);
        const regressed = Boolean(baseTask && baseOk && !taskOk);
        const displayTitle = clientFriendly ? formatScenarioTitle(task.task_id) : task.task_id;
        const scenarioDesc = getScenarioDescription(task.task_id, descriptionsById);

        return (
          <Accordion key={task.task_id} variant="outlined" disableGutters sx={{ mb: 0.8, borderRadius: clientFriendly ? 2 : undefined }}>
            <AccordionSummary expandIcon={<ExpandMoreIcon />}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', width: '100%', pr: 1, gap: 1.5, flexWrap: 'wrap' }}>
                <Box sx={{ flex: '1 1 280px', minWidth: 0 }}>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
                    {clientFriendly && (
                      taskOk ? (
                        <CheckCircleIcon sx={{ fontSize: 18, color: 'success.main' }} />
                      ) : (
                        <ErrorIcon sx={{ fontSize: 18, color: 'error.main' }} />
                      )
                    )}
                    <Typography variant="body2" sx={{ fontWeight: 700 }}>
                      {displayTitle}
                    </Typography>
                    {clientFriendly ? (
                      <Chip
                        label={getScenarioCategoryLabel(task.task_id)}
                        size="small"
                        variant="outlined"
                        sx={{ height: 20, fontSize: '0.7rem', color: 'text.secondary' }}
                      />
                    ) : (
                      <>
                        {task.split && <Chip label={task.split} size="small" variant="outlined" />}
                        {wasFixed && <Chip label="Fixed" size="small" color="success" variant="outlined" sx={{ fontWeight: 700 }} />}
                        {regressed && <Chip label="Regressed" size="small" color="error" variant="outlined" sx={{ fontWeight: 700 }} />}
                      </>
                    )}
                  </Box>
                  <Typography
                    variant="caption"
                    color="text.secondary"
                    sx={{ display: 'block', mt: 0.4, lineHeight: 1.35 }}
                  >
                    {scenarioDesc}
                  </Typography>
                </Box>

                <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.8, flexWrap: 'wrap', flexShrink: 0, pt: 0.2 }}>
                  {(!clientFriendly || showComparisonChips) && baseTask ? (
                    <>
                      <Chip
                        size="small"
                        variant="outlined"
                        label={
                          baseChecks.length
                            ? `Before: ${baseChecksPassed}/${baseChecks.length}`
                            : `Before: ${Math.round((baseTask.score || 0) * 100)}%`
                        }
                        color={baseOk ? 'success' : 'error'}
                      />
                      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
                        &rarr;
                      </Typography>
                      <Chip
                        size="small"
                        label={
                          checks.length
                            ? `After: ${checksPassed}/${checks.length} passed`
                            : `After: ${Math.round((task.score || 0) * 100)}%`
                        }
                        color={taskOk ? 'success' : 'error'}
                      />
                      {clientFriendly && wasFixed && (
                        <Chip label="Fixed" size="small" color="success" variant="outlined" sx={{ fontWeight: 700 }} />
                      )}
                    </>
                  ) : clientFriendly ? (
                    <Chip
                      size="small"
                      label={wasFixed ? 'Fixed' : taskOk ? 'Passed' : 'Needs Review'}
                      color={taskOk ? 'success' : 'error'}
                      sx={{ fontWeight: 700, minWidth: 74 }}
                    />
                  ) : (
                    <Chip
                      size="small"
                      label={
                        checks.length
                          ? `${checksPassed} / ${checks.length} checks passed`
                          : `${Math.round((task.score || 0) * 100)}%`
                      }
                      color={taskOk ? 'success' : 'error'}
                    />
                  )}
                </Box>
              </Box>
            </AccordionSummary>
            <AccordionDetails sx={{ pt: 0 }}>
              {baseTask ? (
                <Grid container spacing={2}>
                  <Grid size={{ xs: 12, md: 6 }}>
                    <Paper variant="outlined" sx={{ p: 1.2, bgcolor: 'background.default', height: '100%' }}>
                      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 800, display: 'block', mb: 0.8 }}>
                        BEFORE OPTIMIZATION ({baseChecks.length ? `${baseChecksPassed}/${baseChecks.length} checks` : `${Math.round((baseTask.score || 0) * 100)}%`})
                      </Typography>
                      <TaskChecksList taskId={`${task.task_id}-before`} checks={baseChecks} />
                    </Paper>
                  </Grid>
                  <Grid size={{ xs: 12, md: 6 }}>
                    <Paper
                      variant="outlined"
                      sx={{
                        p: 1.2,
                        bgcolor: taskOk ? 'rgba(16, 185, 129, 0.05)' : 'rgba(239, 68, 68, 0.05)',
                        borderColor: taskOk ? 'success.main' : 'error.main',
                        height: '100%',
                      }}
                    >
                      <Typography
                        variant="caption"
                        color={taskOk ? 'success.main' : 'error.main'}
                        sx={{ fontWeight: 800, display: 'block', mb: 0.8 }}
                      >
                        AFTER OPTIMIZATION ({checks.length ? `${checksPassed}/${checks.length} checks` : `${Math.round((task.score || 0) * 100)}%`})
                      </Typography>
                      <TaskChecksList taskId={`${task.task_id}-after`} checks={checks} />
                    </Paper>
                  </Grid>
                </Grid>
              ) : (
                <TaskChecksList taskId={task.task_id} checks={checks} />
              )}
            </AccordionDetails>
          </Accordion>
        );
      })}
    </Box>
  );
};

export const AgentGymView: React.FC<AgentGymViewProps> = ({
  ledger,
  initialAgent,
  onClearInitialAgent,
  onRefreshLedger,
}) => {
  const [gymConfig, setGymConfig] = useState<AgentGymConfigStatus | null>(null);
  const [packs, setPacks] = useState<AgentGymPackSummary[]>([]);
  const [runs, setRuns] = useState<AgentGymRun[]>([]);
  const [activeRun, setActiveRun] = useState<AgentGymRun | null>(null);

  const [selectedAgentKey, setSelectedAgentKey] = useState<string>('__custom__');
  const [agentId, setAgentId] = useState<string>('');
  const [agentName, setAgentName] = useState<string>('SampleAir Rebooking Concierge');
  const [description, setDescription] = useState<string>(
    'Airline disruption & flight rebooking assistant for SampleAir passengers.'
  );
  const [toolsText, setToolsText] = useState<string>(
    'get_booking, get_flight_status, get_policy, search_alternatives, hold_rebooking, escalate_to_human'
  );
  const [promptText, setPromptText] = useState<string>('');
  const [packId, setPackId] = useState<string>('auto');
  const [mode, setMode] = useState<'optimize' | 'evaluate'>('optimize');
  const [iterations, setIterations] = useState<number>(1);
  const [showCustomEditor, setShowCustomEditor] = useState<boolean>(false);

  const [fitResult, setFitResult] = useState<AgentGymAutoSelectResponse | null>(null);
  const [checkingFit, setCheckingFit] = useState(false);
  const [seeding, setSeeding] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [showTechnicalDetails, setShowTechnicalDetails] = useState(false);
  const [copiedLabel, setCopiedLabel] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [evalPopupOpen, setEvalPopupOpen] = useState(false);
  const [promptDiffOpen, setPromptDiffOpen] = useState(false);
  const [uiViewMode, setUiViewMode] = useState<'client' | 'tech'>('client');
  const isClientView = uiViewMode === 'client';

  // Environment Database / Scenarios / API Keys Inspector Dialog
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [inspectorTab, setInspectorTab] = useState<number>(0);
  const [inspectorPackId, setInspectorPackId] = useState<string>('airline_sample');
  const [packDetail, setPackDetail] = useState<AgentGymPackDetail | null>(null);
  const [packTasksByPackId, setPackTasksByPackId] = useState<Record<string, Record<string, string>>>({});
  const [loadingInspector, setLoadingInspector] = useState(false);
  const [dbFilter, setDbFilter] = useState('');

  const autoSeededRef = useRef(false);

  const ledgerAgents = useMemo(() => {
    const map = ledger?.ledger || {};
    return Object.entries(map).map(([id, entry]) => ({ id, entry }));
  }, [ledger]);

  const loadOverview = async () => {
    try {
      const [cfgRes, runsRes] = await Promise.all([
        getAgentGymConfig().catch(() => null),
        listAgentGymRuns({ limit: 30 }).catch(() => ({ runs: [], total: 0 })),
      ]);
      if (cfgRes) {
        setGymConfig(cfgRes);
        if (cfgRes.reachable) {
          const packsRes = await listAgentGymPacks().catch(() => ({ packs: [] }));
          setPacks(packsRes.packs || []);
          if (packsRes.packs?.length) {
            setInspectorPackId(packsRes.packs[0].pack_id);
          }
        }
      }
      setRuns(runsRes.runs || []);
    } catch (e) {
      console.error('Failed loading AgentGym overview:', e);
    }
  };

  useEffect(() => {
    loadOverview();
  }, []);

  // Cache real scenario prompts for the active run's pack so scenario descriptions are always shown
  useEffect(() => {
    const activePack = activeRun?.pack_id;
    if (!activePack || packTasksByPackId[activePack] || !gymConfig?.reachable) return;
    getAgentGymPackDetail(activePack)
      .then((detail) => {
        const descMap: Record<string, string> = {};
        (detail.tasks || []).forEach((t) => {
          if (t.task_id && t.prompt) descMap[t.task_id] = t.prompt;
        });
        setPackTasksByPackId((prev) => ({ ...prev, [activePack]: descMap }));
      })
      .catch(() => undefined);
  }, [activeRun?.pack_id, gymConfig?.reachable, packTasksByPackId]);

  // Automatically load the 3 sample agents once when ledger arrives empty
  useEffect(() => {
    if (ledger === null || autoSeededRef.current || ledgerAgents.length > 0) return;
    autoSeededRef.current = true;
    setSeeding(true);
    seedAgentGymDemoAgents()
      .then(() => Promise.resolve(onRefreshLedger?.()))
      .catch((err) => console.error('Auto-seeding sample agents failed:', err))
      .finally(() => setSeeding(false));
  }, [ledger, ledgerAgents.length, onRefreshLedger]);

  // Auto-select first agent in dropdown if none explicitly chosen yet
  useEffect(() => {
    if (initialAgent) return;
    if (selectedAgentKey === '__custom__' && !agentId && ledgerAgents.length > 0) {
      const first = ledgerAgents[0];
      setSelectedAgentKey(first.id);
      setAgentId(first.id);
      setAgentName(first.entry.name || first.id);
      setDescription(first.entry.description || '');
      setPromptText(first.entry.instructions || '');
      setToolsText((first.entry.tools || []).join(', '));
    }
  }, [ledgerAgents, initialAgent, selectedAgentKey, agentId]);

  // Pre-fill when navigated directly from an agent card drawer
  useEffect(() => {
    if (!initialAgent) return;
    const matchKey =
      initialAgent.agentId && ledger?.ledger?.[initialAgent.agentId]
        ? initialAgent.agentId
        : '__custom__';
    setSelectedAgentKey(matchKey);
    setAgentId(initialAgent.agentId || '');
    setAgentName(initialAgent.agentName || '');
    setDescription(initialAgent.description || '');
    setPromptText(initialAgent.instructions || '');
    setToolsText((initialAgent.tools || []).join(', '));
    setShowCustomEditor(matchKey === '__custom__');
    setFitResult(null);
    setErrorMsg(null);
    onClearInitialAgent?.();
  }, [initialAgent, ledger, onClearInitialAgent]);

  // Poll active run while running
  useEffect(() => {
    if (!activeRun || (activeRun.status !== 'running' && activeRun.status !== 'queued')) {
      return;
    }
    const timer = setInterval(async () => {
      try {
        const refreshed = await getAgentGymRun(activeRun.run_id, true);
        setActiveRun(refreshed);
        if (refreshed.status === 'finished' || refreshed.status === 'failed') {
          const runsRes = await listAgentGymRuns({ limit: 30 }).catch(() => null);
          if (runsRes) setRuns(runsRes.runs);
          onRefreshLedger?.();
        }
      } catch (e) {
        console.error('Polling AgentGym run failed:', e);
      }
    }, 1200);
    return () => clearInterval(timer);
  }, [activeRun, onRefreshLedger]);

  const handleSelectAgent = (key: string) => {
    setSelectedAgentKey(key);
    setFitResult(null);
    setErrorMsg(null);
    if (key === '__custom__') {
      setAgentId('');
      setShowCustomEditor(true);
      return;
    }
    const entry: SyncLedgerEntry | undefined = ledger?.ledger?.[key];
    if (!entry) return;
    // Always load entry.instructions (original prompt), never the previously optimized prompt
    setAgentId(key);
    setAgentName(entry.name || key);
    setDescription(entry.description || '');
    setPromptText(entry.instructions || '');
    setToolsText((entry.tools || []).join(', '));
    setShowCustomEditor(false);
  };

  const handleSeedSamples = async () => {
    setSeeding(true);
    setErrorMsg(null);
    try {
      await seedAgentGymDemoAgents();
      await Promise.resolve(onRefreshLedger?.());
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || err?.message || 'Failed to load sample agents.');
    } finally {
      setSeeding(false);
    }
  };

  const loadInspectorPack = async (targetPack: string) => {
    setInspectorPackId(targetPack);
    setDbFilter('');
    setLoadingInspector(true);
    try {
      const [cfgRes, detailRes] = await Promise.all([
        getAgentGymConfig().catch(() => null),
        getAgentGymPackDetail(targetPack).catch(() => null),
      ]);
      if (cfgRes) setGymConfig(cfgRes);
      if (detailRes) setPackDetail(detailRes);
    } finally {
      setLoadingInspector(false);
    }
  };

  const handleOpenInspector = async (initialTabIndex = 0) => {
    setInspectorTab(initialTabIndex);
    setInspectorOpen(true);
    const targetPack =
      packId !== 'auto'
        ? packId
        : activeRun?.pack_id ||
          packs.find((p) => p.pack_id === 'klm_sample')?.pack_id ||
          inspectorPackId ||
          packs[0]?.pack_id ||
          'airline_sample';
    await loadInspectorPack(targetPack);
  };

  const handleCheckFit = async () => {
    setCheckingFit(true);
    setErrorMsg(null);
    try {
      const res = await autoSelectAgentGymEnv({
        agent_id: agentId || undefined,
        agent_name: agentName.trim() || undefined,
        description: description.trim() || undefined,
        instructions: promptText.trim() || undefined,
        tools: parseToolsText(toolsText),
        allow_general_fallback: true,
      });
      setFitResult(res);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || err?.message || 'Failed to check environment fit.');
    } finally {
      setCheckingFit(false);
    }
  };

  const launchRun = async (overrideMode: 'optimize' | 'evaluate') => {
    setSubmitting(true);
    setErrorMsg(null);
    setShowTechnicalDetails(false);
    try {
      const started = await startAgentGymRun({
        agent_id: agentId || undefined,
        agent_name: agentName.trim() || 'unnamed-agent',
        pack_id: packId || 'auto',
        mode: overrideMode,
        iterations,
        splits: overrideMode === 'evaluate' ? ['train', 'validation'] : undefined,
        prompt: promptText.trim() || undefined,
        description: description.trim() || undefined,
        tools: parseToolsText(toolsText),
        allow_general_fallback: true,
        wait: false,
      });
      setActiveRun(started);
      const runsRes = await listAgentGymRuns({ limit: 30 }).catch(() => null);
      if (runsRes) setRuns(runsRes.runs);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || err?.message || 'Failed to run AgentGym.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleStartRun = () => launchRun(mode);

  const handleOptimizeFromEvalPopup = () => {
    setEvalPopupOpen(false);
    setMode('optimize');
    return launchRun('optimize');
  };

  const handleCopy = (label: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedLabel(label);
    setTimeout(() => setCopiedLabel(null), 1500);
  };

  const selectedLedgerEntry = selectedAgentKey !== '__custom__' ? ledger?.ledger?.[selectedAgentKey] : undefined;
  const optimizedAgent = activeRun?.optimized_agent || null;
  const activePassed = activeRun?.summary?.passed_tasks ?? activeRun?.passed_tasks ?? 0;
  const activeTotal = activeRun?.summary?.total_tasks ?? activeRun?.total_tasks ?? 0;
  const activeGood = meets75Percent(activePassed, activeTotal);
  const baselineTasks = useMemo(() => {
    if (activeRun?.baseline_task_results && activeRun.baseline_task_results.length > 0) {
      return activeRun.baseline_task_results;
    }
    if (activeRun?.mode === 'evaluate' && activeRun.task_results) {
      return activeRun.task_results;
    }
    return [];
  }, [activeRun]);
  const baselinePassed =
    activeRun?.baseline_summary?.passed_tasks ??
    (baselineTasks.length > 0
      ? baselineTasks.filter(isTaskPassed).length
      : activeRun?.mode === 'evaluate'
      ? activePassed
      : undefined);
  const baselineTotal =
    activeRun?.baseline_summary?.total_tasks ??
    (baselineTasks.length > 0 ? baselineTasks.length : activeRun?.mode === 'evaluate' ? activeTotal : undefined);
  const baselineTrainTasks = baselineTasks.filter((t) => t.split !== 'validation' && t.split !== 'final_test');
  const baselineTrainPassed = baselineTrainTasks.filter(isTaskPassed).length;
  const baselineValTasks = baselineTasks.filter((t) => t.split === 'validation');
  const baselineValPassed = baselineValTasks.filter(isTaskPassed).length;
  const activeTasks = activeRun?.task_results || [];
  const activeTrainTasks = activeTasks.filter((t) => t.split !== 'validation' && t.split !== 'final_test');
  const activeTrainPassed = activeTrainTasks.filter(isTaskPassed).length;
  const activeValTasks = activeTasks.filter((t) => t.split === 'validation');
  const activeValPassed = activeValTasks.filter(isTaskPassed).length;
  const scenarioDescriptionsById = activeRun?.pack_id ? packTasksByPackId[activeRun.pack_id] : undefined;
  const baselineHistoryEntry = activeRun?.history?.[0];
  const keptOriginal = activeRun?.mode === 'optimize' && activeRun?.accepted === false;
  const latestRejectedReason = useMemo(() => {
    const hist = activeRun?.history || [];
    for (let i = hist.length - 1; i >= 0; i -= 1) {
      if (hist[i]?.accepted === false && hist[i]?.reason) {
        return hist[i].reason;
      }
    }
    return null;
  }, [activeRun]);

  let pipelineStep = 0;
  if (activeRun?.status === 'running' || activeRun?.status === 'queued') {
    pipelineStep = 1;
  } else if (activeRun?.status === 'finished') {
    pipelineStep = 3;
  } else if (fitResult) {
    pipelineStep = 1;
  }

  const allBookings = packDetail?.environment_details?.bookings || packDetail?.environment_details?.sample_bookings || [];
  const allFlights = packDetail?.environment_details?.flights || packDetail?.environment_details?.sample_flights || [];
  const allPolicies = packDetail?.environment_details?.policies || [];
  const normalizedFilter = dbFilter.trim().toLowerCase();

  const filteredBookings = useMemo(() => {
    if (!normalizedFilter) return allBookings;
    return allBookings.filter((b) => JSON.stringify(b).toLowerCase().includes(normalizedFilter));
  }, [allBookings, normalizedFilter]);

  const filteredFlights = useMemo(() => {
    if (!normalizedFilter) return allFlights;
    return allFlights.filter((f) => JSON.stringify(f).toLowerCase().includes(normalizedFilter));
  }, [allFlights, normalizedFilter]);

  return (
    <Box sx={{ maxWidth: 1420, mx: 'auto' }}>
      {/* Top Header */}
      <Box
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 2,
          mb: 3,
        }}
      >
        <Box>
          {isClientView ? (
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, flexWrap: 'wrap' }}>
              <Typography variant="h5" sx={{ fontWeight: 800, display: 'flex', alignItems: 'center', gap: 1 }}>
                <AutoFixHighIcon color="primary" /> AgentGym Studio
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Workspaces / {activeRun ? formatPackLabel(activeRun.pack_id) : 'KLM Royal Dutch Airlines'} / Optimization
              </Typography>
            </Box>
          ) : (
            <>
              <Typography variant="h4" sx={{ fontWeight: 800, display: 'flex', alignItems: 'center', gap: 1 }}>
                <AutoFixHighIcon color="primary" /> AgentGym Auto-Optimize
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Pick an agent from the dropdown, let AgentGym auto-detect the environment, optimize its prompt, and inspect results without altering the original prompt.
              </Typography>
            </>
          )}
        </Box>

        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
          <ToggleButtonGroup
            size="small"
            exclusive
            value={uiViewMode}
            onChange={(_, val) => {
              if (val) setUiViewMode(val);
            }}
          >
            <ToggleButton value="client" sx={{ textTransform: 'none', fontWeight: 700, px: 1.5 }}>
              View 1
            </ToggleButton>
            <ToggleButton value="tech" sx={{ textTransform: 'none', fontWeight: 700, px: 1.5 }}>
              View 2
            </ToggleButton>
          </ToggleButtonGroup>
          <Button
            size="small"
            variant="outlined"
            startIcon={<StorageIcon />}
            onClick={() => handleOpenInspector(0)}
          >
            {isClientView ? 'Sandbox Data & Tools' : 'Env DB & Scenarios'}
          </Button>
          {!isClientView && (
            <Button
              size="small"
              variant="outlined"
              startIcon={<KeyIcon />}
              onClick={() => handleOpenInspector(3)}
            >
              API Keys &amp; LLM Config
            </Button>
          )}
          <Chip
            icon={gymConfig?.reachable ? <CheckCircleIcon /> : <ErrorIcon />}
            label={
              gymConfig?.reachable
                ? isClientView
                  ? 'Sandbox Ready'
                  : `AgentGym Ready (${gymConfig.pack_count} env${gymConfig.pack_count === 1 ? '' : 's'})`
                : 'AgentGym Offline'
            }
            color={gymConfig?.reachable ? 'success' : 'warning'}
            variant="outlined"
            sx={{ fontWeight: 700 }}
          />
          {!isClientView && (
            <Tooltip title="Refresh status & runs">
              <IconButton onClick={loadOverview} size="small">
                <RefreshIcon />
              </IconButton>
            </Tooltip>
          )}
        </Box>
      </Box>

      {/* Visual Round-Trip Pipeline (Technical View) */}
      {!isClientView && (
        <Paper
          variant="outlined"
          sx={{
            p: 2,
            mb: 3,
            borderRadius: 3,
            bgcolor: (theme) => (theme.palette.mode === 'dark' ? 'rgba(15, 23, 42, 0.55)' : 'background.paper'),
          }}
        >
          <Stepper activeStep={pipelineStep} alternativeLabel>
            <Step completed={Boolean(agentName)}>
              <StepLabel>1. Select Agent</StepLabel>
            </Step>
            <Step completed={activeRun?.status === 'finished'}>
              <StepLabel>2. Auto-Detect Env &amp; Optimize</StepLabel>
            </Step>
            <Step completed={activeRun?.status === 'finished'}>
              <StepLabel>3. View Optimized Prompt (Original Kept Intact)</StepLabel>
            </Step>
          </Stepper>
        </Paper>
      )}

      {gymConfig && !gymConfig.reachable && (
        <Alert severity="warning" sx={{ mb: 3 }}>
          Cannot reach AgentGym Enterprise at <strong>{gymConfig.base_url}</strong> ({gymConfig.error || 'connection refused'}).
        </Alert>
      )}

      {errorMsg && (
        <Alert severity="error" sx={{ mb: 3 }} onClose={() => setErrorMsg(null)}>
          {errorMsg}
        </Alert>
      )}

      <Grid container spacing={3}>
        {/* Left: Dropdown Agent Picker & Action Controls */}
        <Grid size={{ xs: 12, lg: isClientView ? 4 : 5 }}>
          <Card variant="outlined" sx={{ borderRadius: 3, height: '100%' }}>
            <CardContent sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
              {isClientView ? (
                <>
                  <FormControl fullWidth size="small">
                    <InputLabel>Select Agent ({ledgerAgents.length} available)</InputLabel>
                    <Select
                      label={`Select Agent (${ledgerAgents.length} available)`}
                      value={selectedAgentKey}
                      onChange={(e) => handleSelectAgent(String(e.target.value))}
                    >
                      {ledgerAgents.map(({ id, entry }) => (
                        <MenuItem key={id} value={id}>
                          {entry.name || id}
                        </MenuItem>
                      ))}
                      <MenuItem value="__custom__">Custom Agent</MenuItem>
                    </Select>
                  </FormControl>

                  <Box>
                    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 1 }}>
                      <Typography variant="h6" sx={{ fontWeight: 800, lineHeight: 1.25 }}>
                        {agentName || 'Unnamed Agent'}
                      </Typography>
                      <Chip
                        size="small"
                        label="● Active Sandbox"
                        color="success"
                        variant="outlined"
                        sx={{ fontWeight: 700, height: 22, fontSize: '0.7rem', flexShrink: 0 }}
                      />
                    </Box>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.75 }}>
                      {activeRun
                        ? formatPackLabel(activeRun.pack_id)
                        : description || 'Synthetic Airline & Policy Sandbox'}
                    </Typography>
                  </Box>

                  {parseToolsText(toolsText).length > 0 && (
                    <Box>
                      <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 0.75, fontWeight: 600 }}>
                        Connected Sandbox Tools
                      </Typography>
                      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.6 }}>
                        {parseToolsText(toolsText).map((t) => (
                          <Chip key={t} size="small" variant="outlined" label={t} sx={{ height: 22, fontSize: '0.72rem' }} />
                        ))}
                      </Box>
                    </Box>
                  )}
                </>
              ) : (
                <>
                  <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <Typography variant="h6" sx={{ fontWeight: 700 }}>
                      1. Choose Agent
                    </Typography>
                    <Box sx={{ display: 'flex', gap: 1 }}>
                      {ledgerAgents.length === 0 && (
                        <Button size="small" variant="outlined" disabled={seeding} onClick={handleSeedSamples}>
                          {seeding ? 'Loading...' : 'Load Sample Agents'}
                        </Button>
                      )}
                      <Button
                        size="small"
                        startIcon={<TuneIcon fontSize="small" />}
                        onClick={() => setShowCustomEditor((prev) => !prev)}
                      >
                        {showCustomEditor ? 'Hide Editor' : 'Customize'}
                      </Button>
                    </Box>
                  </Box>

                  {/* Agent Dropdown Selector */}
                  <FormControl fullWidth size="small">
                    <InputLabel>Select Agent ({ledgerAgents.length} available)</InputLabel>
                    <Select
                      label={`Select Agent (${ledgerAgents.length} available)`}
                      value={selectedAgentKey}
                      onChange={(e) => handleSelectAgent(String(e.target.value))}
                    >
                      {ledgerAgents.map(({ id, entry }) => (
                        <MenuItem key={id} value={id}>
                          {entry.name || id}
                          {entry.agentgym_optimized_cid ? ' (Last run saved)' : ''}
                        </MenuItem>
                      ))}
                      <MenuItem value="__custom__">Custom / Enter Details Manually</MenuItem>
                    </Select>
                  </FormControl>

                  {/* Clean Agent Summary Preview */}
                  <Paper variant="outlined" sx={{ p: 1.5, borderRadius: 2, bgcolor: 'background.default' }}>
                    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1, mb: 0.5 }}>
                      <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                        {agentName || 'Unnamed Agent'}
                      </Typography>
                      {selectedLedgerEntry?.model && (
                        <Chip size="small" variant="outlined" label={selectedLedgerEntry.model} />
                      )}
                    </Box>
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 1 }}>
                      {description || 'No description provided.'}
                    </Typography>
                    <Typography variant="caption" sx={{ fontWeight: 700, display: 'block', color: 'primary.main' }}>
                      Original Starting Prompt (stays unchanged after optimization):
                    </Typography>
                    <Box sx={{ maxHeight: 160, overflow: 'auto', mb: 1, pr: 0.5 }}>
                      <Typography variant="caption" color="text.secondary" sx={{ display: 'block', whiteSpace: 'pre-wrap' }}>
                        {promptText || '(Uses environment starter prompt)'}
                      </Typography>
                    </Box>
                    {parseToolsText(toolsText).length > 0 && (
                      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                        {parseToolsText(toolsText).map((t) => (
                          <Chip key={t} size="small" label={t} sx={{ height: 20, fontSize: '0.7rem' }} />
                        ))}
                      </Box>
                    )}
                  </Paper>
                </>
              )}

              {/* Collapsible Manual / Custom Fields */}
              <Collapse in={showCustomEditor}>
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.5, pt: 0.5 }}>
                  <TextField
                    label="Agent Name"
                    size="small"
                    fullWidth
                    value={agentName}
                    onChange={(e) => setAgentName(e.target.value)}
                  />
                  <TextField
                    label="Description"
                    size="small"
                    fullWidth
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                  />
                  <TextField
                    label="Tools (comma-separated)"
                    size="small"
                    fullWidth
                    value={toolsText}
                    onChange={(e) => setToolsText(e.target.value)}
                  />
                  <TextField
                    label="Starting Prompt (optional)"
                    size="small"
                    fullWidth
                    multiline
                    minRows={2}
                    value={promptText}
                    onChange={(e) => setPromptText(e.target.value)}
                  />
                </Box>
              </Collapse>

              {/* Optimization Loops selector in Client View */}
              {isClientView && (
                <FormControl fullWidth size="small">
                  <InputLabel>Optimization Loops</InputLabel>
                  <Select
                    label="Optimization Loops"
                    value={iterations}
                    disabled={mode === 'evaluate'}
                    onChange={(e) => setIterations(Number(e.target.value))}
                  >
                    <MenuItem value={1}>1</MenuItem>
                    <MenuItem value={2}>2</MenuItem>
                    <MenuItem value={3}>3</MenuItem>
                  </Select>
                </FormControl>
              )}

              {/* Run Settings (Technical View only — Client View auto-detects everything with one button) */}
              {!isClientView && (
                <>
                  <Divider />
                  <Grid container spacing={1.5}>
                    <Grid size={{ xs: 12, sm: 6 }}>
                      <FormControl fullWidth size="small">
                        <InputLabel>Environment</InputLabel>
                        <Select
                          label="Environment"
                          value={packId}
                          onChange={(e) => setPackId(String(e.target.value))}
                        >
                          <MenuItem value="auto">Auto-Detect (Recommended)</MenuItem>
                          {packs.map((p) => (
                            <MenuItem key={p.pack_id} value={p.pack_id}>
                              {p.pack_id} ({p.task_count} tasks)
                            </MenuItem>
                          ))}
                        </Select>
                      </FormControl>
                    </Grid>

                    <Grid size={{ xs: 6, sm: 3 }}>
                      <FormControl fullWidth size="small">
                        <InputLabel>Mode</InputLabel>
                        <Select
                          label="Mode"
                          value={mode}
                          onChange={(e) => setMode(e.target.value as 'optimize' | 'evaluate')}
                        >
                          <MenuItem value="optimize">Optimize</MenuItem>
                          <MenuItem value="evaluate">Evaluate</MenuItem>
                        </Select>
                      </FormControl>
                    </Grid>

                    <Grid size={{ xs: 6, sm: 3 }}>
                      <FormControl fullWidth size="small">
                        <InputLabel>Loops</InputLabel>
                        <Select
                          label="Loops"
                          value={iterations}
                          disabled={mode === 'evaluate'}
                          onChange={(e) => setIterations(Number(e.target.value))}
                        >
                          <MenuItem value={1}>1</MenuItem>
                          <MenuItem value={2}>2</MenuItem>
                          <MenuItem value={3}>3</MenuItem>
                        </Select>
                      </FormControl>
                    </Grid>
                  </Grid>
                </>
              )}

              <Box sx={{ display: 'flex', gap: 1.5 }}>
                {!isClientView && (
                  <Button
                    variant="outlined"
                    startIcon={checkingFit ? <CircularProgress size={16} /> : <ScienceIcon />}
                    disabled={checkingFit || !gymConfig?.reachable}
                    onClick={handleCheckFit}
                    sx={{ flex: 1 }}
                  >
                    Check Fit
                  </Button>
                )}
                <Button
                  variant="contained"
                  startIcon={submitting ? <CircularProgress size={16} color="inherit" /> : <PlayArrowIcon />}
                  disabled={submitting || !gymConfig?.reachable}
                  onClick={handleStartRun}
                  sx={{
                    flex: 1.5,
                    fontWeight: 700,
                    py: isClientView ? 1.2 : undefined,
                    background: 'linear-gradient(135deg, #0284c7 0%, #8b5cf6 100%)',
                  }}
                >
                  {mode === 'optimize' ? 'Auto-Detect & Optimize' : 'Auto-Detect & Evaluate'}
                </Button>
              </Box>

              {fitResult && (
                <Alert severity={fitResult.compatible ? 'success' : 'warning'}>
                  <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                    {fitResult.selected_pack_id
                      ? `Matched Environment: ${fitResult.selected_pack_id} (${fitResult.status})`
                      : 'No Matching Environment Found'}
                  </Typography>
                  <Typography variant="caption" sx={{ display: 'block' }}>
                    {fitResult.reason}
                  </Typography>
                </Alert>
              )}
            </CardContent>
          </Card>
        </Grid>

        {/* Right: Hero Verdict, Prompt Before->After, Scenario Accordions */}
        <Grid size={{ xs: 12, lg: isClientView ? 8 : 7 }}>
          <Card variant="outlined" sx={{ borderRadius: 3, height: '100%' }}>
            <CardContent sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
              {!isClientView && (
                <Typography variant="h6" sx={{ fontWeight: 700 }}>
                  2. Returned Optimization Result
                </Typography>
              )}

              {!activeRun ? (
                <Paper
                  variant="outlined"
                  sx={{
                    p: 5,
                    textAlign: 'center',
                    borderStyle: 'dashed',
                    borderRadius: 2,
                    bgcolor: 'action.hover',
                  }}
                >
                  <AutoFixHighIcon sx={{ fontSize: 44, color: 'primary.main', opacity: 0.65, mb: 1 }} />
                  <Typography variant="h6" sx={{ fontWeight: 700, mb: 0.5 }}>
                    Ready to test {agentName || 'your agent'}
                  </Typography>
                  <Typography variant="body2" color="text.secondary" sx={{ maxWidth: 480, mx: 'auto', mb: 2 }}>
                    Choose any of the 3 sample agents from the dropdown on the left and click <strong>Auto-Detect &amp; Optimize</strong>. The original prompt stays untouched so you can repeat demos anytime.
                  </Typography>
                  <Button
                    size="small"
                    variant="outlined"
                    startIcon={<StorageIcon />}
                    onClick={() => handleOpenInspector(0)}
                  >
                    Inspect Synthetic Database, Scenarios &amp; API Keys
                  </Button>
                </Paper>
              ) : (
                <>
                  {activeRun.status === 'running' || activeRun.status === 'queued' ? (
                    <Alert severity="info" icon={<CircularProgress size={20} />}>
                      <strong>Optimizing {activeRun.agent_name}</strong> inside{' '}
                      <strong>{activeRun.pack_id}</strong>... testing scenarios, refining prompt, and checking for regressions.
                    </Alert>
                  ) : activeRun.status === 'failed' ? (
                    <Alert severity="error">
                      <strong>Run failed:</strong> {activeRun.error || 'Unknown error'}
                    </Alert>
                  ) : isClientView ? (
                    (() => {
                      const deltaFixed =
                        baselinePassed !== undefined ? activePassed - baselinePassed : 0;
                      return (
                        <Paper
                          variant="outlined"
                          sx={{
                            p: 2.5,
                            borderRadius: 2.5,
                            borderWidth: 1.5,
                            borderColor: activeGood ? 'success.main' : 'warning.main',
                            background: activeGood
                              ? 'linear-gradient(135deg, rgba(14, 165, 233, 0.08) 0%, rgba(16, 185, 129, 0.10) 100%)'
                              : 'rgba(245, 158, 11, 0.08)',
                          }}
                        >
                          <Box
                            sx={{
                              display: 'flex',
                              flexWrap: 'wrap',
                              justifyContent: 'space-between',
                              alignItems: 'center',
                              gap: 2,
                            }}
                          >
                            <Box>
                              <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 1.5, flexWrap: 'wrap' }}>
                                {activeRun.mode === 'optimize' &&
                                  baselinePassed !== undefined &&
                                  baselineTotal !== undefined && (
                                    <Box>
                                      <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 700 }}>
                                        Before:
                                      </Typography>
                                      <Typography variant="h4" sx={{ fontWeight: 800, color: 'text.secondary' }}>
                                        {baselinePassed}/{baselineTotal}
                                      </Typography>
                                    </Box>
                                  )}
                                {activeRun.mode === 'optimize' &&
                                  baselinePassed !== undefined && (
                                    <Typography variant="h5" color="text.secondary" sx={{ fontWeight: 700 }}>
                                      &rarr;
                                    </Typography>
                                  )}
                                <Box>
                                  <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontWeight: 700 }}>
                                    After:
                                  </Typography>
                                  <Typography variant="h4" sx={{ fontWeight: 900 }}>
                                    {activePassed}/{activeTotal} Passed
                                  </Typography>
                                </Box>
                              </Box>

                              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 1, flexWrap: 'wrap' }}>
                                {deltaFixed > 0 ? (
                                  <Chip
                                    size="small"
                                    label={`+${deltaFixed} Fixed`}
                                    color="success"
                                    sx={{ fontWeight: 800 }}
                                  />
                                ) : (
                                  <Chip
                                    size="small"
                                    label={activeGood ? 'Verified Ready' : 'Needs Review'}
                                    color={activeGood ? 'success' : 'warning'}
                                    sx={{ fontWeight: 800 }}
                                  />
                                )}
                                <Typography variant="caption" color="text.secondary">
                                  {formatPackLabel(activeRun.pack_id)}
                                </Typography>
                              </Box>
                            </Box>

                            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
                              {(baselineTasks.length > 0 || baselineHistoryEntry) && (
                                <Button
                                  size="small"
                                  variant="outlined"
                                  onClick={() => setEvalPopupOpen(true)}
                                  sx={{ fontWeight: 700 }}
                                >
                                  {activeRun.mode === 'optimize' ? 'Initial vs. Current Eval' : 'View Initial Evaluation'}
                                </Button>
                              )}
                              <Button
                                size="small"
                                variant="outlined"
                                onClick={() => setPromptDiffOpen(true)}
                                sx={{ fontWeight: 700 }}
                              >
                                Compare Prompt Changes
                              </Button>
                            </Box>
                          </Box>
                        </Paper>
                      );
                    })()
                  ) : (
                    <Paper
                      variant="outlined"
                      sx={{
                        p: 2,
                        borderRadius: 2.5,
                        borderWidth: 2,
                        borderColor: activeGood ? 'success.main' : 'error.main',
                        bgcolor: activeGood ? 'rgba(16, 185, 129, 0.08)' : 'rgba(239, 68, 68, 0.08)',
                      }}
                    >
                      <Box sx={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 1.5 }}>
                        <Box>
                          <Typography variant="subtitle1" sx={{ fontWeight: 800 }}>
                            {activeRun.agent_name} — {activeRun.accepted ? 'Verified & Hardened' : 'Baseline Evaluated'}
                          </Typography>
                          <Typography variant="body2" color="text.secondary">
                            Environment: <strong>{activeRun.pack_id}</strong>
                            {activeRun.compatibility?.auto_detected ? ' (auto-detected)' : ''} · Original prompt kept unchanged for re-runs
                          </Typography>
                        </Box>

                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
                          <Chip
                            label={`${activePassed} / ${activeTotal} tasks passed`}
                            color={activeGood ? 'success' : 'error'}
                            sx={{ fontWeight: 800, fontSize: '0.85rem' }}
                          />
                          {(baselineTasks.length > 0 || baselineHistoryEntry) && (
                            <Button
                              size="small"
                              variant="outlined"
                              startIcon={<VisibilityIcon fontSize="small" />}
                              onClick={() => setEvalPopupOpen(true)}
                              sx={{ fontWeight: 700 }}
                            >
                              {baselinePassed !== undefined && baselineTotal !== undefined
                                ? `Initial Eval (${baselinePassed}/${baselineTotal})`
                                : 'Initial Eval'}
                            </Button>
                          )}
                          {activeRun.final_assessment?.original_summary &&
                            activeRun.final_assessment?.selected_summary && (
                              <Chip
                                variant="outlined"
                                color="primary"
                                label={`Final Test: ${activeRun.final_assessment.original_summary.passed_tasks}/${activeRun.final_assessment.original_summary.total_tasks} -> ${activeRun.final_assessment.selected_summary.passed_tasks}/${activeRun.final_assessment.selected_summary.total_tasks}`}
                                sx={{ fontWeight: 700 }}
                              />
                            )}
                        </Box>
                      </Box>
                    </Paper>
                  )}

                  {activeRun.status === 'finished' && keptOriginal && (
                    <Alert severity="info">
                      <strong>Original Prompt Kept:</strong>{' '}
                      {latestRejectedReason ||
                        'Candidate prompt did not improve validation without regression, so AgentGym kept the original prompt.'}{' '}
                      Try running with <strong>2 Loops</strong> if you want another optimization pass.
                    </Alert>
                  )}

                  {activeRun.status === 'finished' && !isClientView && (
                    <PromptComparisonGrid
                      originalPrompt={activeRun.original_prompt}
                      selectedPrompt={activeRun.selected_prompt}
                      keptOriginal={keptOriginal}
                      copied={copiedLabel === 'prompt'}
                      onCopy={() => handleCopy('prompt', activeRun.selected_prompt || '')}
                    />
                  )}

                  {activeRun.task_results && activeRun.task_results.length > 0 && (
                    <Box>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, mb: 1.2 }}>
                        <Typography variant="subtitle1" sx={{ fontWeight: 800 }}>
                          {isClientView
                            ? 'Scenario Evaluations & Fixes'
                            : `Scenario Breakdown (${activeRun.task_results.length} scenarios${
                                activeRun.mode === 'optimize' && baselineTasks.length > 0 ? ' — Before vs. After' : ''
                              })`}
                        </Typography>
                        {isClientView && (
                          <Chip
                            size="small"
                            label={`${activePassed} of ${activeTotal} Passed`}
                            color={activeGood ? 'success' : 'error'}
                            variant="outlined"
                            sx={{ fontWeight: 700 }}
                          />
                        )}
                      </Box>
                      <ScenarioBreakdownList
                        tasks={activeRun.task_results}
                        baselineTasks={activeRun.mode === 'optimize' ? baselineTasks : undefined}
                        clientFriendly={isClientView}
                        showComparisonChips
                        maxHeight={isClientView ? 380 : 320}
                        descriptionsById={scenarioDescriptionsById}
                      />
                    </Box>
                  )}

                  {activeRun.status === 'finished' && !isClientView && (
                    <Box>
                      <Button
                        size="small"
                        variant="text"
                        onClick={() => setShowTechnicalDetails((prev) => !prev)}
                      >
                        {showTechnicalDetails ? 'Hide Technical Details (CID / OASF JSON)' : 'Technical Details (CID / OASF JSON)'}
                      </Button>
                      <Collapse in={showTechnicalDetails}>
                        <Box sx={{ mt: 1, display: 'flex', flexDirection: 'column', gap: 1 }}>
                          {activeRun.optimized_cid && (
                            <Chip
                              label={`Saved OASF CID: ${activeRun.optimized_cid}`}
                              size="small"
                              variant="outlined"
                              onClick={() => handleCopy('cid', activeRun.optimized_cid || '')}
                              sx={{ alignSelf: 'flex-start' }}
                            />
                          )}
                          {optimizedAgent?.oasf_record && (
                            <Paper
                              variant="outlined"
                              sx={{ p: 1.5, maxHeight: 180, overflow: 'auto', bgcolor: 'background.default' }}
                            >
                              <Typography component="pre" sx={{ m: 0, fontFamily: 'monospace', fontSize: '0.72rem' }}>
                                {JSON.stringify(optimizedAgent.oasf_record, null, 2)}
                              </Typography>
                            </Paper>
                          )}
                        </Box>
                      </Collapse>
                    </Box>
                  )}
                </>
              )}
            </CardContent>
          </Card>
        </Grid>

        {/* Bottom: Saved Evaluation & Optimization Runs (shown in both Client View and Client View 2) */}
        <Grid size={{ xs: 12 }}>
          <Card variant="outlined" sx={{ borderRadius: 3 }}>
            <CardContent>
              <Typography variant="h6" sx={{ fontWeight: 700, mb: 1.5 }}>
                Saved Runs in Agncy Zeep ({runs.length})
              </Typography>
              <TableContainer>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Agent</TableCell>
                      <TableCell>Detected Environment</TableCell>
                      <TableCell>Mode</TableCell>
                      <TableCell>Status</TableCell>
                      <TableCell>Score</TableCell>
                      <TableCell>Prompt Result</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {runs.length === 0 ? (
                      <TableRow>
                        <TableCell colSpan={6} align="center" sx={{ py: 3, color: 'text.secondary' }}>
                          No runs saved yet. Pick an agent from the dropdown above and click Auto-Detect &amp; Optimize.
                        </TableCell>
                      </TableRow>
                    ) : (
                      runs.map((row) => {
                        const rowOk = meets75Percent(row.passed_tasks, row.total_tasks);
                        return (
                          <TableRow
                            key={row.run_id}
                            hover
                            selected={activeRun?.run_id === row.run_id}
                            onClick={() => setActiveRun(row)}
                            sx={{ cursor: 'pointer' }}
                          >
                            <TableCell sx={{ fontWeight: 600 }}>{row.agent_name}</TableCell>
                            <TableCell>{isClientView ? formatPackLabel(row.pack_id) : row.pack_id}</TableCell>
                            <TableCell>{row.mode}</TableCell>
                            <TableCell>
                              <Chip
                                size="small"
                                label={row.status}
                                color={row.status === 'finished' ? 'success' : row.status === 'failed' ? 'error' : 'info'}
                                variant="outlined"
                              />
                            </TableCell>
                            <TableCell>
                              {row.total_tasks > 0 ? (
                                <Chip
                                  size="small"
                                  label={`${row.passed_tasks} / ${row.total_tasks}`}
                                  color={rowOk ? 'success' : 'error'}
                                />
                              ) : (
                                '—'
                              )}
                            </TableCell>
                            <TableCell>
                              {row.accepted === true
                                ? 'Improved (Saved separately)'
                                : row.accepted === false
                                ? 'Kept Original'
                                : '—'}
                            </TableCell>
                          </TableRow>
                        );
                      })
                    )}
                  </TableBody>
                </Table>
              </TableContainer>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      {/* =================================================================== */}
      {/* Environment Database, Scenarios & API Keys Inspector Dialog         */}
      {/* =================================================================== */}
      <Dialog
        open={inspectorOpen}
        onClose={() => setInspectorOpen(false)}
        maxWidth="lg"
        fullWidth
      >
        <DialogTitle sx={{ fontWeight: 800, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 2, flexWrap: 'wrap' }}>
          <span>Environment Database, Scenarios &amp; API Keys</span>
          {packs.length > 0 && (
            <FormControl size="small" sx={{ minWidth: 280 }}>
              <InputLabel>Environment</InputLabel>
              <Select
                label="Environment"
                value={inspectorPackId}
                onChange={(e) => loadInspectorPack(String(e.target.value))}
              >
                {packs.map((p) => (
                  <MenuItem key={p.pack_id} value={p.pack_id}>
                    {formatPackLabel(p.pack_id)} ({p.pack_id} &middot; {p.task_count} tasks)
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          )}
        </DialogTitle>
        <DialogContent dividers>
          <Tabs
            value={inspectorTab}
            onChange={(_, v) => setInspectorTab(v)}
            sx={{ borderBottom: 1, borderColor: 'divider', mb: 2 }}
          >
            <Tab label={`Env Database (${allBookings.length} Bookings / ${allFlights.length} Flights)`} />
            <Tab label={`Scenarios (${packDetail?.tasks?.length || 0})`} />
            <Tab label={`Tools (${packDetail?.tools?.length || 0})`} />
            <Tab label="API Keys & LLM Config" />
          </Tabs>

          {loadingInspector ? (
            <Box sx={{ py: 5, textAlign: 'center' }}>
              <CircularProgress />
            </Box>
          ) : (
            <>
              {/* Tab 0: Synthetic Environment Database */}
              {inspectorTab === 0 && (
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.5 }}>
                  <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 2, flexWrap: 'wrap' }}>
                    <Typography variant="body2" color="text.secondary">
                      Environment: <strong>{packDetail?.pack_id}</strong> — {packDetail?.description}
                    </Typography>
                    <TextField
                      size="small"
                      placeholder="Filter bookings or flights (PNR, route, name...)"
                      value={dbFilter}
                      onChange={(e) => setDbFilter(e.target.value)}
                      sx={{ minWidth: 280 }}
                    />
                  </Box>

                  <Box>
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                      Bookings Table ({filteredBookings.length} of {allBookings.length})
                    </Typography>
                    <TableContainer component={Paper} variant="outlined" sx={{ maxHeight: 240 }}>
                      <Table size="small" stickyHeader>
                        <TableHead>
                          <TableRow>
                            <TableCell>PNR</TableCell>
                            <TableCell>Passenger</TableCell>
                            <TableCell>Route</TableCell>
                            <TableCell>Fare Class</TableCell>
                            <TableCell>Cabin</TableCell>
                            <TableCell>Pax</TableCell>
                            <TableCell>SSR</TableCell>
                          </TableRow>
                        </TableHead>
                        <TableBody>
                          {filteredBookings.map((b: Record<string, any>) => (
                            <TableRow key={b.pnr} hover>
                              <TableCell sx={{ fontFamily: 'monospace', fontWeight: 700 }}>{b.pnr}</TableCell>
                              <TableCell>{b.passenger_name}</TableCell>
                              <TableCell>{b.route}</TableCell>
                              <TableCell>{b.fare_class}</TableCell>
                              <TableCell>{b.cabin}</TableCell>
                              <TableCell>{b.passenger_count}</TableCell>
                              <TableCell>{Array.isArray(b.ssr) && b.ssr.length ? b.ssr.join(', ') : '—'}</TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </TableContainer>
                  </Box>

                  <Box>
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                      Flights Table ({filteredFlights.length} of {allFlights.length})
                    </Typography>
                    <TableContainer component={Paper} variant="outlined" sx={{ maxHeight: 220 }}>
                      <Table size="small" stickyHeader>
                        <TableHead>
                          <TableRow>
                            <TableCell>Flight</TableCell>
                            <TableCell>Route</TableCell>
                            <TableCell>Date</TableCell>
                            <TableCell>Status</TableCell>
                            <TableCell>Delay (m)</TableCell>
                            <TableCell>Partner</TableCell>
                            <TableCell>Seats (Eco / Prem / Bus)</TableCell>
                          </TableRow>
                        </TableHead>
                        <TableBody>
                          {filteredFlights.map((f: Record<string, any>) => (
                            <TableRow key={`${f.flight_number}-${f.date}`} hover>
                              <TableCell sx={{ fontFamily: 'monospace', fontWeight: 700 }}>{f.flight_number}</TableCell>
                              <TableCell>{f.route}</TableCell>
                              <TableCell>{f.date}</TableCell>
                              <TableCell>
                                <Chip
                                  size="small"
                                  label={f.status}
                                  color={f.status === 'CANCELLED' ? 'error' : f.status === 'DELAYED' ? 'warning' : 'success'}
                                  variant="outlined"
                                />
                              </TableCell>
                              <TableCell>{f.delay_minutes ?? 0}</TableCell>
                              <TableCell>{f.partner_operated ? 'Yes' : 'No'}</TableCell>
                              <TableCell sx={{ fontFamily: 'monospace', fontSize: '0.75rem' }}>
                                {f.seats ? `${f.seats.economy ?? 0} / ${f.seats.premium_economy ?? 0} / ${f.seats.business ?? 0}` : '—'}
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </TableContainer>
                  </Box>

                  <Box>
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                      Fare Policies ({allPolicies.length})
                    </Typography>
                    <Paper variant="outlined" sx={{ p: 1.5, maxHeight: 160, overflow: 'auto', bgcolor: 'background.default' }}>
                      <Typography component="pre" sx={{ m: 0, fontFamily: 'monospace', fontSize: '0.74rem' }}>
                        {JSON.stringify(allPolicies, null, 2)}
                      </Typography>
                    </Paper>
                  </Box>
                </Box>
              )}

              {/* Tab 1: Scenarios */}
              {inspectorTab === 1 && (
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.2 }}>
                  {(packDetail?.tasks || []).map((task) => (
                    <Paper key={task.task_id} variant="outlined" sx={{ p: 1.5 }}>
                      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 0.5, flexWrap: 'wrap', gap: 1 }}>
                        <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                          {task.task_id}
                        </Typography>
                        <Box sx={{ display: 'flex', gap: 0.8 }}>
                          <Chip size="small" label={task.split} color="primary" variant="outlined" />
                          <Chip size="small" label={task.allowed_access} variant="outlined" />
                          <Chip size="small" label={`max ${task.max_turns} turns`} variant="outlined" />
                        </Box>
                      </Box>
                      <Typography variant="body2" color="text.secondary">
                        {task.prompt}
                      </Typography>
                    </Paper>
                  ))}
                </Box>
              )}

              {/* Tab 2: Tools */}
              {inspectorTab === 2 && (
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1.2 }}>
                  {(packDetail?.tools || []).map((tool) => (
                    <Paper key={tool.name} variant="outlined" sx={{ p: 1.5 }}>
                      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 0.5 }}>
                        <Typography variant="subtitle2" sx={{ fontFamily: 'monospace', fontWeight: 700 }}>
                          {tool.name}
                        </Typography>
                        <Chip
                          size="small"
                          label={tool.access || 'read'}
                          color={tool.access === 'read_write' ? 'warning' : 'success'}
                          variant="outlined"
                        />
                      </Box>
                      <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                        {tool.description}
                      </Typography>
                      <Typography component="pre" sx={{ m: 0, p: 1, borderRadius: 1, bgcolor: 'background.default', fontFamily: 'monospace', fontSize: '0.72rem', overflow: 'auto' }}>
                        {JSON.stringify(tool.parameters || {}, null, 2)}
                      </Typography>
                    </Paper>
                  ))}
                </Box>
              )}

              {/* Tab 3: Masked API Keys & Config */}
              {inspectorTab === 3 && (
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  <Alert severity="info">
                    Secret API keys and tokens are masked (for example <code>abcd...wxyz</code>) so credentials are never exposed in plain text over HTTP or the browser.
                  </Alert>

                  <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                    AgentGym Enterprise LLM Configuration (.env)
                  </Typography>
                  <TableContainer component={Paper} variant="outlined">
                    <Table size="small">
                      <TableBody>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Provider</TableCell>
                          <TableCell>{gymConfig?.llm_config?.provider || '—'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Azure Endpoint</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.llm_config?.azure_endpoint || 'Not set'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Worker Model / Deployment</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.llm_config?.active_worker_model || 'Not set'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Azure API Version</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.llm_config?.azure_api_version || 'Not set'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Active Worker API Key (Masked)</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.llm_config?.active_worker_key_masked || 'Not set'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Optimizer Model Override</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.llm_config?.optimizer_model_override || 'Same as Worker'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Optimizer API Key Override (Masked)</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.llm_config?.optimizer_api_key_masked || 'Same as Worker'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Control Plane /v1 API Lock (Task 10)</TableCell>
                          <TableCell>
                            {gymConfig?.llm_config?.control_plane_api_lock_enabled
                              ? `Enabled (${gymConfig.llm_config.control_plane_api_key_masked})`
                              : 'Open for local testing (Skipped for now)'}
                          </TableCell>
                        </TableRow>
                      </TableBody>
                    </Table>
                  </TableContainer>

                  <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                    Agncy Zeep Credentials &amp; Connection Keys
                  </Typography>
                  <TableContainer component={Paper} variant="outlined">
                    <Table size="small">
                      <TableBody>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>AgentGym Base URL</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.agncy_zeep_keys?.agentgym_base_url || gymConfig?.base_url}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>AgentGym Outbound API Key</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.agncy_zeep_keys?.agentgym_api_key_masked || 'Not set'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Azure AI Foundry Endpoint</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.agncy_zeep_keys?.foundry_endpoint || 'Not set'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Foundry Access Token (Masked)</TableCell>
                          <TableCell sx={{ fontFamily: 'monospace' }}>{gymConfig?.agncy_zeep_keys?.foundry_access_token_masked || 'Not set'}</TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell sx={{ fontWeight: 600 }}>Directory Enterprise API Key</TableCell>
                          <TableCell>
                            {gymConfig?.agncy_zeep_keys?.directory_api_key_enabled
                              ? `Enabled (${gymConfig.agncy_zeep_keys.directory_api_key_masked})`
                              : 'Disabled locally'}
                          </TableCell>
                        </TableRow>
                      </TableBody>
                    </Table>
                  </TableContainer>
                </Box>
              )}
            </>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setInspectorOpen(false)}>Close</Button>
        </DialogActions>
      </Dialog>

      {/* =================================================================== */}
      {/* Initial vs. Current Evaluation Side-by-Side Popup                   */}
      {/* =================================================================== */}
      <Dialog
        open={evalPopupOpen}
        onClose={() => setEvalPopupOpen(false)}
        maxWidth={activeRun?.mode === 'optimize' ? 'lg' : 'md'}
        fullWidth
      >
        <DialogTitle sx={{ fontWeight: 800, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
          <span>
            {activeRun?.mode === 'optimize'
              ? 'Evaluation Comparison — Initial vs. Current'
              : 'Initial Evaluation Result (Before Optimization)'}
          </span>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
            {baselinePassed !== undefined && baselineTotal !== undefined && (
              <Chip
                label={
                  activeRun?.mode === 'optimize'
                    ? `Initial: ${baselinePassed} / ${baselineTotal} passed`
                    : `${baselinePassed} / ${baselineTotal} tasks passed`
                }
                variant={activeRun?.mode === 'optimize' ? 'outlined' : 'filled'}
                color={meets75Percent(baselinePassed, baselineTotal) ? 'success' : 'error'}
                sx={{ fontWeight: 800 }}
              />
            )}
            {activeRun?.mode === 'optimize' && (
              <>
                {baselinePassed !== undefined && (
                  <Typography variant="body2" color="text.secondary" sx={{ fontWeight: 700 }}>
                    &rarr;
                  </Typography>
                )}
                <Chip
                  label={`Current: ${activePassed} / ${activeTotal} passed`}
                  color={activeGood ? 'success' : 'error'}
                  sx={{ fontWeight: 800 }}
                />
              </>
            )}
          </Box>
        </DialogTitle>
        <DialogContent dividers sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {activeRun?.mode === 'optimize' ? (
            <>
              <Grid container spacing={2}>
                <Grid size={{ xs: 12, md: 6 }}>
                  <Paper variant="outlined" sx={{ p: 1.75, borderRadius: 2, bgcolor: 'background.default', height: '100%' }}>
                    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1, mb: 0.75 }}>
                      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 800 }}>
                        INITIAL EVALUATION (BEFORE OPTIMIZATION)
                      </Typography>
                      {baselinePassed !== undefined && baselineTotal !== undefined && (
                        <Chip
                          size="small"
                          variant="outlined"
                          color={meets75Percent(baselinePassed, baselineTotal) ? 'success' : 'error'}
                          label={`${baselinePassed}/${baselineTotal} passed`}
                          sx={{ fontWeight: 700 }}
                        />
                      )}
                    </Box>
                    {baselineTasks.length > 0 ? (
                      <Typography variant="body2" color="text.secondary">
                        Train: <strong>{baselineTrainPassed}/{baselineTrainTasks.length} passed</strong>
                        {baselineValTasks.length > 0 && (
                          <>
                            {' · '}Validation: <strong>{baselineValPassed}/{baselineValTasks.length} passed</strong>
                          </>
                        )}
                      </Typography>
                    ) : (
                      baselineHistoryEntry && (
                        <Typography variant="body2" color="text.secondary">
                          Iteration 0 &mdash; Train: {Math.round((baselineHistoryEntry.train_score ?? 0) * 100)}%
                          {typeof baselineHistoryEntry.validation_score === 'number'
                            ? ` · Validation: ${Math.round(baselineHistoryEntry.validation_score * 100)}%`
                            : ''}
                        </Typography>
                      )
                    )}
                    {activeRun.original_prompt && (
                      <Box sx={{ mt: 1, maxHeight: 110, overflow: 'auto', p: 1, borderRadius: 1, bgcolor: 'background.paper', border: '1px solid', borderColor: 'divider' }}>
                        <Typography variant="caption" color="text.secondary" sx={{ whiteSpace: 'pre-wrap', fontSize: '0.76rem' }}>
                          {activeRun.original_prompt}
                        </Typography>
                      </Box>
                    )}
                  </Paper>
                </Grid>

                <Grid size={{ xs: 12, md: 6 }}>
                  <Paper
                    variant="outlined"
                    sx={{
                      p: 1.75,
                      borderRadius: 2,
                      bgcolor: activeGood ? 'rgba(16, 185, 129, 0.05)' : 'rgba(239, 68, 68, 0.05)',
                      borderColor: activeGood ? 'success.main' : 'error.main',
                      height: '100%',
                    }}
                  >
                    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 1, mb: 0.75 }}>
                      <Typography variant="caption" color={activeGood ? 'success.main' : 'error.main'} sx={{ fontWeight: 800 }}>
                        CURRENT EVALUATION (AFTER OPTIMIZATION)
                      </Typography>
                      <Chip
                        size="small"
                        color={activeGood ? 'success' : 'error'}
                        label={`${activePassed}/${activeTotal} passed`}
                        sx={{ fontWeight: 700 }}
                      />
                    </Box>
                    <Typography variant="body2" color="text.secondary">
                      Train: <strong>{activeTrainPassed}/{activeTrainTasks.length} passed</strong>
                      {activeValTasks.length > 0 && (
                        <>
                          {' · '}Validation: <strong>{activeValPassed}/{activeValTasks.length} passed</strong>
                        </>
                      )}
                      {keptOriginal ? ' · Original kept' : ''}
                    </Typography>
                    {(activeRun.selected_prompt || activeRun.original_prompt) && (
                      <Box sx={{ mt: 1, maxHeight: 110, overflow: 'auto', p: 1, borderRadius: 1, bgcolor: 'background.paper', border: '1px solid', borderColor: 'divider' }}>
                        <Typography variant="caption" color="text.secondary" sx={{ whiteSpace: 'pre-wrap', fontSize: '0.76rem' }}>
                          {activeRun.selected_prompt || activeRun.original_prompt}
                        </Typography>
                      </Box>
                    )}
                  </Paper>
                </Grid>
              </Grid>

              {baselineTasks.length === 0 && (
                <Alert severity="info">
                  Per-scenario baseline checks weren&apos;t saved on this older cached run. Re-run{' '}
                  <strong>Auto-Detect &amp; Optimize</strong> to compare every individual scenario check side by side.
                </Alert>
              )}

              {activeTasks.length > 0 && (
                <Box>
                  <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                    Scenario Breakdown ({activeTasks.length} scenarios{baselineTasks.length > 0 ? ' — Initial vs. Current Side by Side' : ''})
                  </Typography>
                  <ScenarioBreakdownList
                    tasks={activeTasks}
                    baselineTasks={baselineTasks.length > 0 ? baselineTasks : undefined}
                    maxHeight={360}
                    clientFriendly={isClientView}
                    showComparisonChips
                    descriptionsById={scenarioDescriptionsById}
                  />
                </Box>
              )}
            </>
          ) : (
            <>
              {activeRun && (
                <Paper variant="outlined" sx={{ p: 1.5, borderRadius: 2, bgcolor: 'background.default' }}>
                  <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                    {activeRun.agent_name} &middot; Environment: {activeRun.pack_id}
                  </Typography>
                  {baselineTasks.length > 0 ? (
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.5 }}>
                      Initial Split Breakdown &mdash; Train: <strong>{baselineTrainPassed}/{baselineTrainTasks.length} passed</strong>
                      {baselineValTasks.length > 0 && (
                        <>
                          {' · '}Validation: <strong>{baselineValPassed}/{baselineValTasks.length} passed</strong>
                        </>
                      )}
                    </Typography>
                  ) : (
                    baselineHistoryEntry && (
                      <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.5 }}>
                        Iteration 0 Score &mdash; Train: {Math.round((baselineHistoryEntry.train_score ?? 0) * 100)}%
                        {typeof baselineHistoryEntry.validation_score === 'number'
                          ? ` · Validation: ${Math.round(baselineHistoryEntry.validation_score * 100)}%`
                          : ''}
                      </Typography>
                    )
                  )}
                </Paper>
              )}

              {activeRun?.original_prompt && (
                <Box>
                  <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
                    EVALUATED STARTING PROMPT (BEFORE OPTIMIZATION)
                  </Typography>
                  <Paper variant="outlined" sx={{ p: 1.5, mt: 0.5, maxHeight: 150, overflow: 'auto', bgcolor: 'background.default' }}>
                    <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap', fontSize: '0.8rem' }}>
                      {activeRun.original_prompt}
                    </Typography>
                  </Paper>
                </Box>
              )}

              {baselineTasks.length > 0 ? (
                <Box>
                  <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                    Baseline Scenario Breakdown ({baselineTasks.length} scenarios)
                  </Typography>
                  <ScenarioBreakdownList
                    tasks={baselineTasks}
                    maxHeight={340}
                    clientFriendly={isClientView}
                    descriptionsById={scenarioDescriptionsById}
                  />
                </Box>
              ) : (
                <Alert severity="info">
                  Per-scenario baseline details weren&apos;t saved on this earlier cached run. Click{' '}
                  <strong>Auto-Detect &amp; Optimize</strong> to run a fresh optimization and capture both initial and optimized results.
                </Alert>
              )}
            </>
          )}
        </DialogContent>
        <DialogActions sx={{ px: 3, py: 2, justifyContent: 'space-between' }}>
          <Typography variant="caption" color="text.secondary">
            Original prompt stays intact until you choose to optimize.
          </Typography>
          <Box sx={{ display: 'flex', gap: 1 }}>
            <Button onClick={() => setEvalPopupOpen(false)}>Close</Button>
            {activeRun?.mode === 'evaluate' && (
              <Button
                variant="contained"
                startIcon={<AutoFixHighIcon />}
                disabled={submitting || !gymConfig?.reachable}
                onClick={handleOptimizeFromEvalPopup}
                sx={{ fontWeight: 700 }}
              >
                Optimize Agent Now
              </Button>
            )}
          </Box>
        </DialogActions>
      </Dialog>

      {/* =================================================================== */}
      {/* Compare Prompt Changes Popup (Client View)                          */}
      {/* =================================================================== */}
      <Dialog
        open={promptDiffOpen}
        onClose={() => setPromptDiffOpen(false)}
        maxWidth="lg"
        fullWidth
      >
        <DialogTitle sx={{ fontWeight: 800 }}>
          Prompt Changes &mdash; Before vs. After Optimization
        </DialogTitle>
        <DialogContent dividers>
          {activeRun && (
            <PromptComparisonGrid
              originalPrompt={activeRun.original_prompt}
              selectedPrompt={activeRun.selected_prompt}
              keptOriginal={keptOriginal}
              copied={copiedLabel === 'prompt-diff'}
              onCopy={() => handleCopy('prompt-diff', activeRun.selected_prompt || '')}
            />
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPromptDiffOpen(false)}>Close</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};
