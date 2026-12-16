import React from 'react';
import {
  Drawer,
  List,
  ListItem,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Toolbar,
  Typography,
  Box,
  Divider,
  Chip,
  IconButton,
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import DashboardIcon from '@mui/icons-material/Dashboard';
import SyncIcon from '@mui/icons-material/Sync';
import StorageIcon from '@mui/icons-material/Storage';
import AltRouteIcon from '@mui/icons-material/AltRoute';
import SearchIcon from '@mui/icons-material/Search';
import BadgeIcon from '@mui/icons-material/Badge';
import VerifiedUserIcon from '@mui/icons-material/VerifiedUser';
import StreamIcon from '@mui/icons-material/Stream';
import AssessmentIcon from '@mui/icons-material/Assessment';
import AutoFixHighIcon from '@mui/icons-material/AutoFixHigh';

export const DRAWER_WIDTH = 280;

export type ViewType =
  | 'dashboard'
  | 'observability'
  | 'agentgym'
  | 'foundry'
  | 'store'
  | 'routing'
  | 'search'
  | 'naming'
  | 'signing'
  | 'events';

interface SidebarProps {
  open: boolean;
  onClose: () => void;
  currentView: ViewType;
  onSelectView: (view: ViewType) => void;
  autoSyncActive?: boolean;
}

const menuItems = [
  { id: 'dashboard', label: 'Explore & Search', icon: <DashboardIcon /> },
  {
    id: 'observability',
    label: 'Observability & Eval',
    icon: <AssessmentIcon />,
    badge: 'OTel/MAS',
  },
  {
    id: 'agentgym',
    label: 'AgentGym Optimize',
    icon: <AutoFixHighIcon />,
    badge: 'Auto',
  },
  {
    id: 'foundry',
    label: 'MS Foundry Sync',
    icon: <SyncIcon />,
    badge: 'Auto/Manual',
  },
  { id: 'store', label: 'Store (OASF)', icon: <StorageIcon /> },
  { id: 'routing', label: 'Routing Layer', icon: <AltRouteIcon /> },
  { id: 'search', label: 'Search Engine', icon: <SearchIcon /> },
  { id: 'naming', label: 'Naming & Identity', icon: <BadgeIcon /> },
  { id: 'signing', label: 'Sign & Verify', icon: <VerifiedUserIcon /> },
  { id: 'events', label: 'Live Events (SSE)', icon: <StreamIcon />, badge: 'Live' },
];

export const Sidebar: React.FC<SidebarProps> = ({
  open,
  onClose,
  currentView,
  onSelectView,
  autoSyncActive,
}) => {
  return (
    <Drawer
      anchor="left"
      open={open}
      onClose={onClose}
      ModalProps={{ keepMounted: true }}
      sx={{
        [`& .MuiDrawer-paper`]: {
          width: DRAWER_WIDTH,
          boxSizing: 'border-box',
          backgroundColor: (theme) =>
            theme.palette.mode === 'dark' ? '#0f172a' : '#f8fafc',
          borderRight: (theme) => `1px solid ${theme.palette.divider}`,
        },
      }}
    >
      <Toolbar sx={{ px: 2, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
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
              fontWeight: 800,
            }}
          >
            A
          </Box>
          <Typography variant="subtitle1" sx={{ fontWeight: 800 }}>
            Directory Modules
          </Typography>
        </Box>
        <IconButton size="small" onClick={onClose}>
          <CloseIcon fontSize="small" />
        </IconButton>
      </Toolbar>

      <Divider />

      <Box sx={{ px: 2, py: 1.5 }}>
        <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.5 }}>
          Core Views
        </Typography>
      </Box>

      <List sx={{ px: 1 }}>
        {menuItems.map((item) => {
          const isSelected = currentView === item.id;
          return (
            <ListItem key={item.id} disablePadding sx={{ mb: 0.5 }}>
              <ListItemButton
                selected={isSelected}
                onClick={() => {
                  onSelectView(item.id as ViewType);
                  onClose();
                }}
                sx={{
                  borderRadius: 2,
                  py: 1,
                  '&.Mui-selected': {
                    backgroundColor: (theme) =>
                      theme.palette.mode === 'dark'
                        ? 'rgba(2, 132, 199, 0.2)'
                        : 'rgba(2, 132, 199, 0.1)',
                    color: 'primary.main',
                    fontWeight: 700,
                    '& .MuiListItemIcon-root': {
                      color: 'primary.main',
                    },
                  },
                }}
              >
                <ListItemIcon
                  sx={{
                    minWidth: 38,
                    color: isSelected ? 'primary.main' : 'text.secondary',
                  }}
                >
                  {item.icon}
                </ListItemIcon>
                <ListItemText
                  primary={
                    <Typography sx={{ fontSize: '0.9rem', fontWeight: isSelected ? 700 : 500 }}>
                      {item.label}
                    </Typography>
                  }
                />
                {item.badge && (
                  <Chip
                    label={item.badge}
                    size="small"
                    color={
                      item.id === 'foundry' && autoSyncActive
                        ? 'success'
                        : item.id === 'events'
                        ? 'error'
                        : 'default'
                    }
                    variant={isSelected ? 'filled' : 'outlined'}
                    sx={{ height: 20, fontSize: '0.65rem', fontWeight: 600 }}
                  />
                )}
              </ListItemButton>
            </ListItem>
          );
        })}
      </List>

      <Box sx={{ mt: 'auto', p: 2 }}>
        <Box
          sx={{
            p: 2,
            borderRadius: 2,
            backgroundColor: (theme) =>
              theme.palette.mode === 'dark' ? 'rgba(30, 41, 59, 0.6)' : 'rgba(255, 255, 255, 0.8)',
            border: (theme) => `1px solid ${theme.palette.divider}`,
          }}
        >
          <Typography variant="caption" sx={{ fontWeight: 700, display: 'block' }}>
            AGNTCY Directory 1.8.1
          </Typography>
          <Typography variant="caption" color="text.secondary">
            Open Agent Schema Framework (OASF)
          </Typography>
        </Box>
      </Box>
    </Drawer>
  );
};
