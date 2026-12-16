import React from 'react';
import {
  AppBar,
  Toolbar,
  Typography,
  IconButton,
  Box,
  Chip,
  Tooltip,
  Button,
} from '@mui/material';
import Brightness4Icon from '@mui/icons-material/Brightness4';
import Brightness7Icon from '@mui/icons-material/Brightness7';
import RefreshIcon from '@mui/icons-material/Refresh';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import ErrorIcon from '@mui/icons-material/Error';
import MenuIcon from '@mui/icons-material/Menu';
import ExploreIcon from '@mui/icons-material/Explore';
import SyncIcon from '@mui/icons-material/Sync';
import AssessmentIcon from '@mui/icons-material/Assessment';
import StorageIcon from '@mui/icons-material/Storage';
import AutoFixHighIcon from '@mui/icons-material/AutoFixHigh';
import type { HealthStatus } from '../types';
import type { ViewType } from './Sidebar';

interface NavbarProps {
  currentView: ViewType;
  onSelectView: (view: ViewType) => void;
  onToggleSidebar: () => void;
  themeMode: 'dark' | 'light';
  onToggleTheme: () => void;
  health: HealthStatus | null;
  onRefreshHealth: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  currentView,
  onSelectView,
  onToggleSidebar,
  themeMode,
  onToggleTheme,
  health,
  onRefreshHealth,
}) => {
  const isHealthy = health?.status === 'healthy';

  const navItems = [
    { id: 'dashboard' as ViewType, label: 'Explore & Search', icon: <ExploreIcon sx={{ fontSize: 18 }} /> },
    { id: 'foundry' as ViewType, label: 'Azure Sync', icon: <SyncIcon sx={{ fontSize: 18 }} /> },
    { id: 'observability' as ViewType, label: 'Observability', icon: <AssessmentIcon sx={{ fontSize: 18 }} /> },
    { id: 'agentgym' as ViewType, label: 'AgentGym', icon: <AutoFixHighIcon sx={{ fontSize: 18 }} /> },
    { id: 'store' as ViewType, label: 'Store (OASF)', icon: <StorageIcon sx={{ fontSize: 18 }} /> },
  ];

  return (
    <AppBar
      position="sticky"
      elevation={0}
      sx={{
        width: '100%',
        backgroundColor: (theme) =>
          theme.palette.mode === 'dark' ? 'rgba(15, 23, 42, 0.85)' : 'rgba(255, 255, 255, 0.85)',
        backdropFilter: 'blur(16px)',
        borderBottom: (theme) => `1px solid ${theme.palette.divider}`,
        color: 'text.primary',
        zIndex: (theme) => theme.zIndex.drawer + 1,
      }}
    >
      <Toolbar sx={{ justifyContent: 'space-between', px: { xs: 2, md: 3 } }}>
        {/* Left: Brand & Mobile Sidebar Toggle */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          <Tooltip title="All Modules">
            <IconButton onClick={onToggleSidebar} size="small" sx={{ mr: 0.5 }}>
              <MenuIcon />
            </IconButton>
          </Tooltip>

          <Box
            onClick={() => onSelectView('dashboard')}
            sx={{
              display: 'flex',
              alignItems: 'center',
              gap: 1.2,
              cursor: 'pointer',
              userSelect: 'none',
            }}
          >
            <Box
              sx={{
                width: 32,
                height: 32,
                borderRadius: '8px',
                background: 'linear-gradient(135deg, #0284c7 0%, #8b5cf6 100%)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#fff',
                fontWeight: 900,
                fontSize: '1rem',
                boxShadow: '0 2px 10px rgba(2, 132, 199, 0.4)',
              }}
            >
              A
            </Box>
            <Typography variant="h6" sx={{ fontWeight: 800, letterSpacing: '-0.02em', display: 'flex', gap: 0.5 }}>
              AGNTCY
              <Typography
                component="span"
                variant="h6"
                sx={{
                  fontWeight: 500,
                  color: 'primary.main',
                  display: { xs: 'none', sm: 'inline' },
                }}
              >
                Directory
              </Typography>
            </Typography>
          </Box>
        </Box>

        {/* Center: Top Navigation Pills (Option 1 Header) */}
        <Box
          sx={{
            display: { xs: 'none', md: 'flex' },
            alignItems: 'center',
            gap: 0.8,
            p: 0.5,
            borderRadius: 3,
            backgroundColor: (theme) =>
              theme.palette.mode === 'dark' ? 'rgba(30, 41, 59, 0.6)' : 'rgba(241, 245, 249, 0.8)',
            border: (theme) => `1px solid ${theme.palette.divider}`,
          }}
        >
          {navItems.map((item) => {
            const isActive = currentView === item.id;
            return (
              <Button
                key={item.id}
                size="small"
                startIcon={item.icon}
                onClick={() => onSelectView(item.id)}
                variant={isActive ? 'contained' : 'text'}
                color={isActive ? 'primary' : 'inherit'}
                sx={{
                  borderRadius: 2,
                  px: 1.8,
                  py: 0.6,
                  fontSize: '0.82rem',
                  fontWeight: isActive ? 700 : 500,
                  boxShadow: isActive ? '0 2px 8px rgba(2, 132, 199, 0.3)' : 'none',
                  color: isActive ? '#fff' : 'text.secondary',
                  '&:hover': {
                    color: 'text.primary',
                    backgroundColor: isActive ? undefined : 'action.hover',
                  },
                }}
              >
                {item.label}
              </Button>
            );
          })}
        </Box>

        {/* Right: Cluster Health & Theme Toggle */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          {health ? (
            <Chip
              icon={
                isHealthy ? (
                  <CheckCircleIcon sx={{ fontSize: 16 }} />
                ) : (
                  <ErrorIcon sx={{ fontSize: 16 }} />
                )
              }
              label={health.server_address}
              color={isHealthy ? 'success' : 'warning'}
              variant="outlined"
              size="small"
              sx={{ fontWeight: 600, display: { xs: 'none', sm: 'inline-flex' } }}
            />
          ) : (
            <Chip label="Connecting…" size="small" variant="outlined" sx={{ display: { xs: 'none', sm: 'inline-flex' } }} />
          )}

          <Tooltip title="Refresh Cluster State">
            <IconButton onClick={onRefreshHealth} size="small">
              <RefreshIcon fontSize="small" />
            </IconButton>
          </Tooltip>

          <Tooltip title={themeMode === 'dark' ? 'Light mode' : 'Dark mode'}>
            <IconButton onClick={onToggleTheme} size="small">
              {themeMode === 'dark' ? <Brightness7Icon /> : <Brightness4Icon />}
            </IconButton>
          </Tooltip>
        </Box>
      </Toolbar>
    </AppBar>
  );
};
