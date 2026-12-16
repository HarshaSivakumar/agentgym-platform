import React, { useState, useEffect, useMemo, useRef } from 'react';
import {
  Box,
  Grid,
  Card,
  CardContent,
  Typography,
  Button,
  TextField,
  InputAdornment,
  Chip,
  IconButton,
  Drawer,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  LinearProgress,
  Tooltip,
  Divider,
  Alert,
  Fade,
} from '@mui/material';
import SearchIcon from '@mui/icons-material/Search';
import SyncIcon from '@mui/icons-material/Sync';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import AddIcon from '@mui/icons-material/Add';
import CloseIcon from '@mui/icons-material/Close';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import SpeedIcon from '@mui/icons-material/Speed';
import CodeIcon from '@mui/icons-material/Code';
import SupportAgentIcon from '@mui/icons-material/SupportAgent';
import AnalyticsIcon from '@mui/icons-material/Analytics';
import SmartToyIcon from '@mui/icons-material/SmartToy';
import SecurityIcon from '@mui/icons-material/Security';
import OpenInNewIcon from '@mui/icons-material/OpenInNew';
import RefreshIcon from '@mui/icons-material/Refresh';
import type {
  AgentGymTargetAgent,
  HealthStatus,
  AutoSyncStatusResponse,
  SyncLedgerResponse,
} from '../types';
import type { ViewType } from '../components/Sidebar';
import { pushRecords, publishRouting, seedAgentGymDemoAgents } from '../api';

export interface AgentCardData {
  id: string;
  cid: string;
  name: string;
  version: string;
  description: string;
  category: 'Support' | 'Code' | 'Analytics' | 'Security' | 'General';
  source: 'Azure AI Foundry' | 'OASF Native' | 'Directory Store';
  status: 'active' | 'synced' | 'verified';
  latencyMs: number;
  uptimePct: number;
  skills: string[];
  authors: string[];
  locators: string[];
  kind?: string;
  foundryState?: string;
  foundryStatus?: string;
  model?: string;
  instructions?: string;
  tools?: string[];
  toolDescriptors?: Array<Record<string, any>>;
  foundrySkills?: Array<Record<string, any>>;
  metadata?: Record<string, any>;
  temperature?: number | null;
  topP?: number | null;
  agentEndpoint?: Record<string, any> | null;
  agentCard?: Record<string, any> | null;
  agentGuid?: string;
  createdAt?: string;
  rawJson?: any;
  gymOptimizedCid?: string;
  gymOptimizedPrompt?: string;
  gymAccepted?: boolean;
  gymMeetsThreshold?: boolean;
}

const CATEGORIES = ['All', 'Support', 'Code', 'Analytics', 'Security', 'Azure Synced'];

interface DashboardViewProps {
  health: HealthStatus | null;
  autoSync: AutoSyncStatusResponse | null;
  ledger: SyncLedgerResponse | null;
  onNavigate: (view: ViewType) => void;
  onQuickSync: () => void;
  syncing: boolean;
  onOptimizeInAgentGym?: (agent: AgentGymTargetAgent) => void;
  onRefreshLedger?: () => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  health,
  autoSync,
  ledger,
  onNavigate,
  onQuickSync,
  syncing,
  onOptimizeInAgentGym,
  onRefreshLedger,
}) => {
  const [seedingSamples, setSeedingSamples] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('All');
  const [selectedAgent, setSelectedAgent] = useState<AgentCardData | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [registerModalOpen, setRegisterModalOpen] = useState(false);
  const [copiedCid, setCopiedCid] = useState<string | null>(null);
  const [localRegisteredAgents, setLocalRegisteredAgents] = useState<AgentCardData[]>([]);
  const searchInputRef = useRef<HTMLInputElement>(null);

  // New Agent Registration Form State
  const [newAgentName, setNewAgentName] = useState('');
  const [newAgentVersion, setNewAgentVersion] = useState('v1.0.0');
  const [newAgentDesc, setNewAgentDesc] = useState('');
  const [newAgentSkills, setNewAgentSkills] = useState('');
  const [registering, setRegistering] = useState(false);
  const [registerNotice, setRegisterNotice] = useState<{ type: 'success' | 'error'; msg: string } | null>(null);

  // Keyboard shortcut Ctrl+K / Cmd+K to focus search bar
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  // Populate exclusively from live data (ledger synced from Azure AI Foundry/PostgreSQL + locally registered)
  const allAgents = useMemo<AgentCardData[]>(() => {
    const list: AgentCardData[] = [...localRegisteredAgents];
    if (ledger?.ledger) {
      Object.entries(ledger.ledger).forEach(([agentId, entry]: [string, any]) => {
        const exists = list.some((a) => a.cid === entry.cid || a.id === agentId);
        if (!exists) {
          list.push({
            id: agentId,
            cid: entry.cid || '',
            name: entry.name || agentId,
            version: entry.version || 'v1.0.0',
            description: entry.description || `Agent synchronized from Microsoft Azure AI Foundry (${agentId}).`,
            category: 'Support',
            source: 'Azure AI Foundry',
            status: 'synced',
            latencyMs: 0,
            uptimePct: 100,
            skills: entry.skills || ['azure-ai-foundry', 'oasf-record'],
            authors: entry.authors || ['Microsoft Azure AI Foundry'],
            locators: entry.locators || (entry.cid ? [`cid://${entry.cid}`] : []),
            kind: entry.kind,
            foundryState: entry.state,
            foundryStatus: entry.status,
            model: entry.model,
            instructions: entry.instructions,
            tools: entry.tools || [],
            toolDescriptors: entry.tool_descriptors || [],
            foundrySkills: entry.foundry_skills || [],
            metadata: entry.metadata || {},
            temperature: entry.temperature,
            topP: entry.top_p,
            agentEndpoint: entry.agent_endpoint,
            agentCard: entry.agent_card,
            agentGuid: entry.agent_guid,
            createdAt: entry.created_at,
            rawJson: entry.raw_details || entry,
            gymOptimizedCid: entry.agentgym_optimized_cid,
            gymOptimizedPrompt: entry.agentgym_optimized_prompt,
            gymAccepted: entry.agentgym_accepted,
            gymMeetsThreshold: entry.agentgym_meets_threshold,
          });
        }
      });
    }
    return list;
  }, [ledger, localRegisteredAgents]);

  // Filter agents by search query and category
  const filteredAgents = useMemo(() => {
    return allAgents.filter((agent) => {
      const q = searchQuery.toLowerCase().trim();
      const matchesQuery =
        !q ||
        agent.name.toLowerCase().includes(q) ||
        agent.description.toLowerCase().includes(q) ||
        agent.cid.toLowerCase().includes(q) ||
        agent.skills.some((s) => s.toLowerCase().includes(q)) ||
        agent.category.toLowerCase().includes(q);

      if (!matchesQuery) return false;

      if (selectedCategory === 'All') return true;
      if (selectedCategory === 'Azure Synced') return agent.source === 'Azure AI Foundry';
      return agent.category.toLowerCase() === selectedCategory.toLowerCase();
    });
  }, [allAgents, searchQuery, selectedCategory]);

  const handleCopyCid = (cid: string, e: React.MouseEvent) => {
    e.stopPropagation();
    navigator.clipboard.writeText(cid);
    setCopiedCid(cid);
    setTimeout(() => setCopiedCid(null), 2000);
  };

  const handleOpenDrawer = (agent: AgentCardData) => {
    setSelectedAgent(agent);
    setDrawerOpen(true);
  };

  const handleRegisterAgent = async () => {
    if (!newAgentName.trim()) {
      setRegisterNotice({ type: 'error', msg: 'Please provide an agent name.' });
      return;
    }
    setRegistering(true);
    setRegisterNotice(null);

    const skillsArray = newAgentSkills
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .map((name, i) => ({ name, id: 10000 + i }));

    const recordData = {
      name: newAgentName.trim(),
      version: newAgentVersion.trim() || 'v1.0.0',
      schema_version: '1.1.0',
      description: newAgentDesc.trim() || `Autonomous agent ${newAgentName}`,
      authors: ['Enterprise Agent Registry'],
      skills: skillsArray,
      locators: [{ type: 'endpoint', urls: [`https://agent.enterprise.internal/${newAgentName.toLowerCase().replace(/\s+/g, '-')}`] }],
      annotations: { registered_via: 'minimalist_portal', env: 'production' },
    };

    try {
      const res = await pushRecords([recordData]);
      if (res.cids && res.cids.length > 0) {
        await publishRouting(res.cids).catch(() => {});
        const newCard: AgentCardData = {
          id: newAgentName.toLowerCase().replace(/\s+/g, '-'),
          cid: res.cids[0],
          name: newAgentName.trim(),
          version: newAgentVersion.trim() || 'v1.0.0',
          description: newAgentDesc.trim() || `Autonomous agent ${newAgentName}`,
          category: 'General',
          source: 'Directory Store',
          status: 'active',
          latencyMs: 0,
          uptimePct: 100,
          skills: skillsArray.map((s) => s.name),
          authors: ['Enterprise Agent Registry'],
          locators: [`cid://${res.cids[0]}`],
          rawJson: recordData,
        };
        setLocalRegisteredAgents((prev) => [newCard, ...prev]);
        setRegisterNotice({ type: 'success', msg: `Agent published successfully! CID: ${res.cids[0]}` });
        setTimeout(() => {
          setRegisterModalOpen(false);
          setRegisterNotice(null);
          setNewAgentName('');
          setNewAgentDesc('');
          setNewAgentSkills('');
        }, 1500);
      }
    } catch (err: any) {
      setRegisterNotice({ type: 'error', msg: err?.response?.data?.detail || err?.message || 'Failed to register agent.' });
    } finally {
      setRegistering(false);
    }
  };

  const getCategoryIcon = (category: string) => {
    switch (category) {
      case 'Support':
        return <SupportAgentIcon sx={{ fontSize: 20, color: '#38bdf8' }} />;
      case 'Code':
        return <CodeIcon sx={{ fontSize: 20, color: '#a78bfa' }} />;
      case 'Analytics':
        return <AnalyticsIcon sx={{ fontSize: 20, color: '#34d399' }} />;
      case 'Security':
        return <SecurityIcon sx={{ fontSize: 20, color: '#f43f5e' }} />;
      default:
        return <SmartToyIcon sx={{ fontSize: 20, color: '#f59e0b' }} />;
    }
  };

  const isHealthy = health?.status === 'healthy';

  return (
    <Box sx={{ maxWidth: 1240, mx: 'auto', px: { xs: 2, md: 3 }, py: 2 }}>
      {/* =================================================================== */}
      {/* Top Status HUD Bar                                                 */}
      {/* =================================================================== */}
      <Box
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 2,
          p: 1.5,
          px: 2.5,
          mb: 4,
          borderRadius: 3,
          backgroundColor: (theme) => (theme.palette.mode === 'dark' ? 'rgba(30, 41, 59, 0.7)' : 'rgba(255, 255, 255, 0.9)'),
          backdropFilter: 'blur(12px)',
          border: (theme) => `1px solid ${theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.06)'}`,
          boxShadow: '0 4px 20px -4px rgba(0,0,0,0.1)',
        }}
      >
        {/* Left Status Chips */}
        <Box sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 1.5 }}>
          {/* Directory Connection */}
          <Chip
            size="small"
            icon={<CheckCircleIcon sx={{ fontSize: 14, color: isHealthy ? '#10b981' : '#f59e0b' }} />}
            label={`Directory: ${isHealthy ? 'Connected' : 'Ready'}`}
            sx={{
              fontWeight: 600,
              fontSize: '0.8rem',
              backgroundColor: (theme) => (theme.palette.mode === 'dark' ? 'rgba(16, 185, 129, 0.12)' : 'rgba(16, 185, 129, 0.08)'),
              color: isHealthy ? '#10b981' : '#f59e0b',
              border: '1px solid rgba(16, 185, 129, 0.25)',
            }}
          />

          {/* Azure Sync Status */}
          <Chip
            size="small"
            icon={<SyncIcon sx={{ fontSize: 14, color: '#38bdf8' }} />}
            label={`Azure Sync: ${autoSync?.enabled ? 'Active' : 'Ready'}`}
            onClick={() => onNavigate('foundry')}
            sx={{
              fontWeight: 600,
              fontSize: '0.8rem',
              cursor: 'pointer',
              backgroundColor: (theme) => (theme.palette.mode === 'dark' ? 'rgba(56, 189, 248, 0.12)' : 'rgba(56, 189, 248, 0.08)'),
              color: '#38bdf8',
              border: '1px solid rgba(56, 189, 248, 0.25)',
              '&:hover': { backgroundColor: 'rgba(56, 189, 248, 0.2)' },
            }}
          />

          {/* Storage Engine Status */}
          <Chip
            size="small"
            label={`Storage: ${health?.postgres === 'connected' ? 'PostgreSQL' : 'Active'}`}
            sx={{
              fontWeight: 600,
              fontSize: '0.8rem',
              backgroundColor: (theme) => (theme.palette.mode === 'dark' ? 'rgba(139, 92, 246, 0.12)' : 'rgba(139, 92, 246, 0.08)'),
              color: '#a78bfa',
              border: '1px solid rgba(139, 92, 246, 0.25)',
            }}
          />
        </Box>

        {/* Right Actions */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          <Tooltip title="Trigger on-demand sync from Microsoft Azure AI Foundry">
            <Button
              size="small"
              variant="outlined"
              startIcon={<SyncIcon className={syncing ? 'animate-spin' : ''} />}
              onClick={onQuickSync}
              disabled={syncing}
              sx={{ borderRadius: 2, px: 2, textTransform: 'none', fontWeight: 600 }}
            >
              {syncing ? 'Syncing…' : 'Sync Now'}
            </Button>
          </Tooltip>

          <Button
            size="small"
            variant="contained"
            color="primary"
            startIcon={<AddIcon />}
            onClick={() => setRegisterModalOpen(true)}
            sx={{
              borderRadius: 2,
              px: 2.2,
              fontWeight: 700,
              textTransform: 'none',
              background: 'linear-gradient(135deg, #0284c7 0%, #8b5cf6 100%)',
              boxShadow: '0 4px 14px rgba(2, 132, 199, 0.35)',
            }}
          >
            Register Agent
          </Button>
        </Box>
      </Box>

      {syncing && <LinearProgress sx={{ mb: 3, borderRadius: 1 }} />}

      {/* =================================================================== */}
      {/* Hero Section: Centered Minimalist Search Bar                        */}
      {/* =================================================================== */}
      <Box sx={{ textAlign: 'center', my: 5 }}>
        <Typography
          variant="h4"
          sx={{
            fontWeight: 800,
            letterSpacing: '-0.03em',
            mb: 1.5,
            background: (theme) =>
              theme.palette.mode === 'dark'
                ? 'linear-gradient(135deg, #ffffff 0%, #94a3b8 100%)'
                : 'linear-gradient(135deg, #0f172a 0%, #475569 100%)',
            WebkitBackgroundClip: 'text',
            WebkitTextFillColor: 'transparent',
          }}
        >
          Discover & Orchestrate AI Agents
        </Typography>
        <Typography variant="body1" color="text.secondary" sx={{ maxWidth: 640, mx: 'auto', mb: 4, fontSize: '1.05rem' }}>
          Search, verify, and route autonomous agents across your enterprise directory with instant OASF schema resolution.
        </Typography>

        {/* Big Search Input with ⌘K Badge */}
        <Box sx={{ maxWidth: 680, mx: 'auto', position: 'relative' }}>
          <TextField
            inputRef={searchInputRef}
            fullWidth
            placeholder="Search agents, skills, or CIDs... (⌘K)"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            slotProps={{
              input: {
                startAdornment: (
                  <InputAdornment position="start">
                    <SearchIcon sx={{ color: 'primary.main', fontSize: 26, mr: 0.5 }} />
                  </InputAdornment>
                ),
                endAdornment: (
                  <InputAdornment position="end">
                    {searchQuery ? (
                      <IconButton size="small" onClick={() => setSearchQuery('')}>
                        <CloseIcon fontSize="small" />
                      </IconButton>
                    ) : (
                      <Box
                        sx={{
                          display: { xs: 'none', sm: 'flex' },
                          alignItems: 'center',
                          gap: 0.5,
                          px: 1,
                          py: 0.3,
                          borderRadius: 1,
                          bgcolor: 'action.hover',
                          fontSize: '0.75rem',
                          fontWeight: 700,
                          color: 'text.secondary',
                          border: '1px solid',
                          borderColor: 'divider',
                        }}
                      >
                        ⌘K
                      </Box>
                    )}
                  </InputAdornment>
                ),
              },
            }}
            sx={{
              '& .MuiOutlinedInput-root': {
                borderRadius: 4,
                py: 0.8,
                px: 1.5,
                fontSize: '1.05rem',
                backgroundColor: (theme) => (theme.palette.mode === 'dark' ? '#1e293b' : '#ffffff'),
                boxShadow: (theme) =>
                  theme.palette.mode === 'dark'
                    ? '0 8px 30px rgba(0, 0, 0, 0.4), 0 0 0 1px rgba(255, 255, 255, 0.08)'
                    : '0 8px 30px rgba(0, 0, 0, 0.06), 0 0 0 1px rgba(0, 0, 0, 0.06)',
                transition: 'all 0.2s ease-in-out',
                '&:hover': {
                  borderColor: 'primary.main',
                  boxShadow: '0 8px 32px rgba(2, 132, 199, 0.2)',
                },
                '&.Mui-focused': {
                  borderColor: 'primary.main',
                  boxShadow: '0 8px 32px rgba(2, 132, 199, 0.25)',
                },
              },
            }}
          />
        </Box>

        {/* Category Pills Filter */}
        <Box sx={{ display: 'flex', justifyContent: 'center', flexWrap: 'wrap', gap: 1, mt: 2.5 }}>
          {CATEGORIES.map((cat) => {
            const isSelected = selectedCategory === cat;
            return (
              <Chip
                key={cat}
                label={cat}
                onClick={() => setSelectedCategory(cat)}
                variant={isSelected ? 'filled' : 'outlined'}
                color={isSelected ? 'primary' : 'default'}
                sx={{
                  fontWeight: 600,
                  fontSize: '0.85rem',
                  px: 1,
                  py: 0.5,
                  borderRadius: 2,
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                  backgroundColor: isSelected
                    ? undefined
                    : (theme) => (theme.palette.mode === 'dark' ? 'rgba(30, 41, 59, 0.5)' : '#ffffff'),
                }}
              />
            );
          })}
        </Box>
      </Box>

      {/* =================================================================== */}
      {/* Agent Catalog Grid                                                  */}
      {/* =================================================================== */}
      <Box sx={{ mt: 5 }}>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2.5 }}>
          <Typography variant="h6" sx={{ fontWeight: 700 }}>
            Registered Enterprise Agents ({filteredAgents.length})
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {allAgents.length > 0 ? 'Live directory records' : 'Awaiting agent registration or sync'}
          </Typography>
        </Box>

        {filteredAgents.length === 0 ? (
          <Card
            sx={{
              p: 6,
              textAlign: 'center',
              borderRadius: 3,
              backgroundColor: (theme) => (theme.palette.mode === 'dark' ? 'rgba(30, 41, 59, 0.4)' : '#ffffff'),
              border: (theme) => `1px dashed ${theme.palette.divider}`,
            }}
          >
            <SmartToyIcon sx={{ fontSize: 52, color: 'text.secondary', mb: 1.5, opacity: 0.4 }} />
            <Typography variant="h6" sx={{ fontWeight: 700, mb: 1 }}>
              {searchQuery ? 'No matching agents found' : 'No Agents Registered Yet'}
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ maxWidth: 440, mx: 'auto', mb: 3 }}>
              {searchQuery
                ? `No agents match "${searchQuery}". Try adjusting your search query or category filters.`
                : 'The directory is ready. Sync agents from Microsoft Azure AI Foundry or register an agent record below.'}
            </Typography>
            <Box sx={{ display: 'flex', justifyContent: 'center', gap: 2, flexWrap: 'wrap' }}>
              <Button
                variant="contained"
                color="secondary"
                disabled={seedingSamples}
                onClick={async () => {
                  setSeedingSamples(true);
                  try {
                    await seedAgentGymDemoAgents();
                    await Promise.resolve(onRefreshLedger?.());
                  } finally {
                    setSeedingSamples(false);
                  }
                }}
              >
                {seedingSamples ? 'Loading...' : 'Load Sample Agents'}
              </Button>
              <Button
                variant="contained"
                color="primary"
                startIcon={<AddIcon />}
                onClick={() => setRegisterModalOpen(true)}
              >
                Register Agent
              </Button>
              <Button
                variant="outlined"
                startIcon={<SyncIcon />}
                onClick={onQuickSync}
                disabled={syncing}
              >
                {syncing ? 'Syncing…' : 'Sync Azure Foundry'}
              </Button>
            </Box>
          </Card>
        ) : (
          <Grid container spacing={3}>
            {filteredAgents.map((agent) => (
              <Grid key={agent.id} size={{ xs: 12, sm: 6, md: 4 }}>
                <Fade in timeout={300}>
                  <Card
                    onClick={() => handleOpenDrawer(agent)}
                    sx={{
                      height: '100%',
                      display: 'flex',
                      flexDirection: 'column',
                      borderRadius: 3,
                      cursor: 'pointer',
                      transition: 'all 0.25s cubic-bezier(0.4, 0, 0.2, 1)',
                      position: 'relative',
                      overflow: 'hidden',
                      '&:hover': {
                        transform: 'translateY(-4px)',
                        boxShadow: (theme) =>
                          theme.palette.mode === 'dark'
                            ? '0 12px 30px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(2, 132, 199, 0.4)'
                            : '0 12px 30px rgba(2, 132, 199, 0.15), 0 0 0 1px rgba(2, 132, 199, 0.3)',
                      },
                    }}
                  >
                    <CardContent sx={{ p: 2.5, flexGrow: 1, display: 'flex', flexDirection: 'column' }}>
                      {/* Card Header */}
                      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', mb: 1.5 }}>
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.2 }}>
                          <Box
                            sx={{
                              width: 38,
                              height: 38,
                              borderRadius: 2,
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                              backgroundColor: (theme) =>
                                theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.04)',
                              border: '1px solid rgba(255,255,255,0.08)',
                            }}
                          >
                            {getCategoryIcon(agent.category)}
                          </Box>
                          <Box>
                            <Typography variant="subtitle1" sx={{ fontWeight: 700, lineHeight: 1.2 }}>
                              {agent.name}
                            </Typography>
                            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.8, mt: 0.3, flexWrap: 'wrap' }}>
                              <Chip
                                size="small"
                                label={agent.version}
                                sx={{ height: 18, fontSize: '0.7rem', fontWeight: 700 }}
                              />
                              {agent.model && agent.model !== 'unknown' && (
                                <Chip
                                  size="small"
                                  label={agent.model}
                                  color="primary"
                                  variant="outlined"
                                  sx={{ height: 18, fontSize: '0.68rem', fontWeight: 600 }}
                                />
                              )}
                              {agent.kind && (
                                <Typography variant="caption" color="text.secondary">
                                  {agent.kind}
                                </Typography>
                              )}
                              {!agent.kind && (
                                <Typography variant="caption" color="text.secondary">
                                  {agent.category}
                                </Typography>
                              )}
                            </Box>
                          </Box>
                        </Box>

                        <Box sx={{ display: 'flex', gap: 0.5, alignItems: 'center', flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                          {agent.gymOptimizedCid && (
                            <Chip
                              size="small"
                              label="GYM OPTIMIZED"
                              color={agent.gymMeetsThreshold ? 'success' : 'warning'}
                              sx={{ height: 20, fontSize: '0.65rem', fontWeight: 800 }}
                            />
                          )}
                          <Chip
                            size="small"
                            label={agent.status.toUpperCase()}
                            color={agent.status === 'verified' ? 'success' : agent.status === 'synced' ? 'info' : 'default'}
                            sx={{ height: 20, fontSize: '0.65rem', fontWeight: 800 }}
                          />
                        </Box>
                      </Box>

                      {/* Description */}
                      <Typography
                        variant="body2"
                        color="text.secondary"
                        sx={{
                          mb: 2,
                          lineHeight: 1.5,
                          display: '-webkit-box',
                          WebkitLineClamp: 2,
                          WebkitBoxOrient: 'vertical',
                          overflow: 'hidden',
                        }}
                      >
                        {agent.description}
                      </Typography>

                      {/* Skills Tags */}
                      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.6, mb: 2, mt: 'auto' }}>
                        {agent.skills.slice(0, 3).map((skill) => (
                          <Chip
                            key={skill}
                            size="small"
                            label={skill.split('/').pop()}
                            sx={{
                              fontSize: '0.7rem',
                              height: 20,
                              borderRadius: 1,
                              backgroundColor: (theme) =>
                                theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.06)' : 'rgba(0,0,0,0.04)',
                            }}
                          />
                        ))}
                        {agent.skills.length > 3 && (
                          <Chip
                            size="small"
                            label={`+${agent.skills.length - 3}`}
                            sx={{ fontSize: '0.7rem', height: 20, borderRadius: 1 }}
                          />
                        )}
                      </Box>

                      <Divider sx={{ my: 1.5, opacity: 0.5 }} />

                      {/* Card Footer: Metrics & Actions */}
                      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        {/* Latency & Source */}
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                          <SpeedIcon sx={{ fontSize: 14, color: 'text.secondary' }} />
                          <Typography variant="caption" sx={{ fontWeight: 600 }}>
                            {agent.source}
                          </Typography>
                        </Box>

                        {/* View Agent Trigger */}
                        <Button
                          size="small"
                          variant="text"
                          endIcon={<OpenInNewIcon sx={{ fontSize: 14 }} />}
                          sx={{ textTransform: 'none', fontWeight: 700, p: 0.5 }}
                        >
                          View Agent
                        </Button>
                      </Box>
                    </CardContent>
                  </Card>
                </Fade>
              </Grid>
            ))}
          </Grid>
        )}
      </Box>

      {/* =================================================================== */}
      {/* Slide-over Inspection Drawer                                        */}
      {/* =================================================================== */}
      <Drawer
        anchor="right"
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        slotProps={{
          paper: {
            sx: {
              width: { xs: '100%', sm: 480 },
              p: 3,
              backgroundColor: (theme: any) => (theme.palette.mode === 'dark' ? '#0f172a' : '#ffffff'),
              borderLeft: (theme: any) => `1px solid ${theme.palette.divider}`,
            },
          },
        }}
      >
        {selectedAgent && (
          <Box sx={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
            {/* Drawer Header */}
            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.2 }}>
                {getCategoryIcon(selectedAgent.category)}
                <Typography variant="h6" sx={{ fontWeight: 800 }}>
                  Agent Details
                </Typography>
              </Box>
              <IconButton size="small" onClick={() => setDrawerOpen(false)}>
                <CloseIcon />
              </IconButton>
            </Box>

            <Divider sx={{ mb: 3 }} />

            {/* Agent Overview */}
            <Box sx={{ mb: 3 }}>
              <Typography variant="h5" sx={{ fontWeight: 800, mb: 0.5 }}>
                {selectedAgent.name}
              </Typography>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1.5 }}>
                <Chip size="small" label={selectedAgent.version} color="primary" sx={{ fontWeight: 700 }} />
                <Chip size="small" label={selectedAgent.source} variant="outlined" sx={{ fontWeight: 600 }} />
                <Chip
                  size="small"
                  label={selectedAgent.status.toUpperCase()}
                  color={selectedAgent.status === 'verified' ? 'success' : 'info'}
                  sx={{ fontWeight: 700 }}
                />
              </Box>
              <Typography variant="body2" color="text.secondary">
                {selectedAgent.description}
              </Typography>
              {selectedAgent.gymOptimizedPrompt && (
                <Alert severity={selectedAgent.gymMeetsThreshold ? 'success' : 'info'} sx={{ mt: 1.5 }}>
                  <Typography variant="caption" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                    ACTIVE AGENTGYM OPTIMIZED PROMPT ({selectedAgent.gymAccepted ? 'IMPROVED' : 'VERIFIED'})
                  </Typography>
                  <Typography variant="caption" sx={{ whiteSpace: 'pre-wrap', display: 'block' }}>
                    {selectedAgent.gymOptimizedPrompt}
                  </Typography>
                </Alert>
              )}
            </Box>

            {/* CID Copy Block */}
            {selectedAgent.cid && (
              <Box
                sx={{
                  p: 1.5,
                  borderRadius: 2,
                  mb: 3,
                  bgcolor: 'action.hover',
                  border: '1px solid',
                  borderColor: 'divider',
                }}
              >
                <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, textTransform: 'uppercase' }}>
                  Content Identifier (CID)
                </Typography>
                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mt: 0.5 }}>
                  <Typography variant="body2" sx={{ fontFamily: 'monospace', fontWeight: 600, wordBreak: 'break-all' }}>
                    {selectedAgent.cid}
                  </Typography>
                  <Tooltip title={copiedCid === selectedAgent.cid ? 'Copied!' : 'Copy CID'}>
                    <IconButton size="small" onClick={(e) => handleCopyCid(selectedAgent.cid, e)}>
                      <ContentCopyIcon fontSize="small" />
                    </IconButton>
                  </Tooltip>
                </Box>
              </Box>
            )}

            {/* Capabilities & Skills */}
            <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
              Capabilities & Skills
            </Typography>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.8, mb: 3 }}>
              {selectedAgent.skills.map((skill) => (
                <Chip key={skill} label={skill} size="small" sx={{ borderRadius: 1.5, fontWeight: 500 }} />
              ))}
            </Box>

            {/* Microsoft Foundry Runtime & Definition Details */}
            {selectedAgent.source === 'Azure AI Foundry' && (
              <Box sx={{ mb: 3 }}>
                <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                  Microsoft Foundry Details
                </Typography>
                <Box
                  sx={{
                    p: 1.5,
                    borderRadius: 2,
                    bgcolor: 'action.hover',
                    border: '1px solid',
                    borderColor: 'divider',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 1,
                  }}
                >
                  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.8 }}>
                    {selectedAgent.model && (
                      <Chip size="small" label={`Model: ${selectedAgent.model}`} color="primary" variant="outlined" />
                    )}
                    {selectedAgent.kind && (
                      <Chip size="small" label={`Kind: ${selectedAgent.kind}`} variant="outlined" />
                    )}
                    {selectedAgent.foundryState && (
                      <Chip
                        size="small"
                        label={`State: ${selectedAgent.foundryState}`}
                        color={selectedAgent.foundryState === 'enabled' ? 'success' : 'default'}
                        variant="outlined"
                      />
                    )}
                    {selectedAgent.foundryStatus && (
                      <Chip size="small" label={`Status: ${selectedAgent.foundryStatus}`} variant="outlined" />
                    )}
                    {selectedAgent.temperature !== null && selectedAgent.temperature !== undefined && (
                      <Chip size="small" label={`Temp: ${selectedAgent.temperature}`} variant="outlined" />
                    )}
                    {selectedAgent.topP !== null && selectedAgent.topP !== undefined && (
                      <Chip size="small" label={`Top-P: ${selectedAgent.topP}`} variant="outlined" />
                    )}
                  </Box>

                  <Typography variant="caption" color="text.secondary" sx={{ fontFamily: 'monospace' }}>
                    Foundry ID: {selectedAgent.id}
                    {selectedAgent.agentGuid ? ` • GUID: ${selectedAgent.agentGuid}` : ''}
                    {selectedAgent.createdAt ? ` • Created: ${new Date(selectedAgent.createdAt).toLocaleString()}` : ''}
                  </Typography>

                  {selectedAgent.instructions && (
                    <Box>
                      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                        INSTRUCTIONS
                      </Typography>
                      <Typography
                        variant="caption"
                        sx={{
                          display: 'block',
                          whiteSpace: 'pre-wrap',
                          fontFamily: 'monospace',
                          p: 1,
                          borderRadius: 1,
                          bgcolor: 'background.default',
                          maxHeight: 160,
                          overflowY: 'auto',
                        }}
                      >
                        {selectedAgent.instructions}
                      </Typography>
                    </Box>
                  )}

                  {selectedAgent.tools && selectedAgent.tools.length > 0 && (
                    <Box>
                      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                        TOOLS ({selectedAgent.tools.length})
                      </Typography>
                      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                        {selectedAgent.tools.map((tool) => (
                          <Chip key={tool} size="small" label={tool} />
                        ))}
                      </Box>
                    </Box>
                  )}

                  {selectedAgent.foundrySkills && selectedAgent.foundrySkills.length > 0 && (
                    <Box>
                      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                        FOUNDRY SKILLS ({selectedAgent.foundrySkills.length})
                      </Typography>
                      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                        {selectedAgent.foundrySkills.map((sk, idx) => (
                          <Chip
                            key={`${sk.name || idx}`}
                            size="small"
                            color="secondary"
                            variant="outlined"
                            label={sk.version ? `${sk.name} (${sk.version})` : sk.name}
                          />
                        ))}
                      </Box>
                    </Box>
                  )}

                  {selectedAgent.metadata && Object.keys(selectedAgent.metadata).length > 0 && (
                    <Box>
                      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                        METADATA TAGS
                      </Typography>
                      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                        {Object.entries(selectedAgent.metadata).map(([k, v]) => (
                          <Chip key={k} size="small" variant="outlined" label={`${k}: ${String(v)}`} />
                        ))}
                      </Box>
                    </Box>
                  )}

                  {selectedAgent.rawJson && (
                    <Box>
                      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
                        RAW FOUNDRY DATA (JSON)
                      </Typography>
                      <Box
                        component="pre"
                        sx={{
                          m: 0,
                          p: 1,
                          borderRadius: 1,
                          bgcolor: 'background.default',
                          fontFamily: 'monospace',
                          fontSize: '0.7rem',
                          maxHeight: 180,
                          overflow: 'auto',
                        }}
                      >
                        {JSON.stringify(selectedAgent.rawJson, null, 2)}
                      </Box>
                    </Box>
                  )}
                </Box>
              </Box>
            )}

            {/* Locators */}
            {selectedAgent.locators && selectedAgent.locators.length > 0 && (
              <>
                <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
                  Service Locators
                </Typography>
                <Box sx={{ mb: 3 }}>
                  {selectedAgent.locators.map((loc) => (
                    <Typography
                      key={loc}
                      variant="caption"
                      sx={{ display: 'block', fontFamily: 'monospace', bgcolor: 'action.hover', p: 1, borderRadius: 1, mb: 0.5 }}
                    >
                      {loc}
                    </Typography>
                  ))}
                </Box>
              </>
            )}

            {/* Authors */}
            {selectedAgent.authors && selectedAgent.authors.length > 0 && (
              <>
                <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 0.5 }}>
                  Authors
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
                  {selectedAgent.authors.join(', ')}
                </Typography>
              </>
            )}

            {/* Action Buttons */}
            <Box sx={{ mt: 'auto', display: 'flex', flexDirection: 'column', gap: 1.5 }}>
              <Button
                fullWidth
                variant="contained"
                color="secondary"
                onClick={() => {
                  setDrawerOpen(false);
                  if (onOptimizeInAgentGym) {
                    onOptimizeInAgentGym({
                      agentId: selectedAgent.id,
                      agentName: selectedAgent.name,
                      description: selectedAgent.description,
                      instructions: selectedAgent.instructions,
                      tools: selectedAgent.tools || [],
                    });
                  } else {
                    onNavigate('agentgym');
                  }
                }}
              >
                Optimize in AgentGym
              </Button>
              <Box sx={{ display: 'flex', gap: 1.5 }}>
                <Button
                  fullWidth
                  variant="contained"
                  onClick={() => {
                    setDrawerOpen(false);
                    onNavigate('store');
                  }}
                >
                  Inspect in Store
                </Button>
                <Button
                  fullWidth
                  variant="outlined"
                  onClick={() => {
                    setDrawerOpen(false);
                    onNavigate('observability');
                  }}
                >
                  View Traces
                </Button>
              </Box>
            </Box>
          </Box>
        )}
      </Drawer>

      {/* =================================================================== */}
      {/* Quick Register Agent Modal                                         */}
      {/* =================================================================== */}
      <Dialog
        open={registerModalOpen}
        onClose={() => setRegisterModalOpen(false)}
        maxWidth="sm"
        fullWidth
        slotProps={{ paper: { sx: { borderRadius: 3, p: 1 } } }}
      >
        <DialogTitle sx={{ fontWeight: 800 }}>Register New Agent to Directory</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Publish an autonomous agent to the AGNTCY Directory Store and Routing Mesh as an OASF Record.
          </Typography>

          {registerNotice && (
            <Alert severity={registerNotice.type} sx={{ mb: 2 }}>
              {registerNotice.msg}
            </Alert>
          )}

          <TextField
            autoFocus
            margin="dense"
            label="Agent Name"
            fullWidth
            placeholder="e.g. Risk Assessment Agent"
            value={newAgentName}
            onChange={(e) => setNewAgentName(e.target.value)}
            sx={{ mb: 2 }}
          />

          <TextField
            margin="dense"
            label="Version"
            fullWidth
            placeholder="v1.0.0"
            value={newAgentVersion}
            onChange={(e) => setNewAgentVersion(e.target.value)}
            sx={{ mb: 2 }}
          />

          <TextField
            margin="dense"
            label="Description"
            fullWidth
            multiline
            rows={2}
            placeholder="Autonomous risk scoring and market volatility analysis."
            value={newAgentDesc}
            onChange={(e) => setNewAgentDesc(e.target.value)}
            sx={{ mb: 2 }}
          />

          <TextField
            margin="dense"
            label="Skills (comma separated)"
            fullWidth
            placeholder="e.g. risk_scoring, market_volatility, portfolio_rebalancing"
            value={newAgentSkills}
            onChange={(e) => setNewAgentSkills(e.target.value)}
          />
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={() => setRegisterModalOpen(false)} color="inherit">
            Cancel
          </Button>
          <Button
            onClick={handleRegisterAgent}
            variant="contained"
            disabled={registering}
            startIcon={registering ? <RefreshIcon className="animate-spin" /> : <AddIcon />}
          >
            {registering ? 'Publishing…' : 'Publish Agent'}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};
