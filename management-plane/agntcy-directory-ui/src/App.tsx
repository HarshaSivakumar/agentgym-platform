import React, { useState, useEffect, useCallback } from 'react';
import { ThemeProvider, CssBaseline, Box } from '@mui/material';
import { createAppTheme } from './theme';
import { Sidebar, type ViewType } from './components/Sidebar';
import { Navbar } from './components/Navbar';
import { DashboardView } from './views/DashboardView';
import { FoundrySyncView } from './views/FoundrySyncView';
import { StoreView } from './views/StoreView';
import { RoutingView } from './views/RoutingView';
import { SearchView } from './views/SearchView';
import { NamingView } from './views/NamingView';
import { SigningView } from './views/SigningView';
import { EventsView } from './views/EventsView';
import { ObservabilityView } from './views/ObservabilityView';
import { AgentGymView } from './views/AgentGymView';
import { getHealth, getAutoSyncStatus, getSyncLedger, syncFoundry, getEventsStreamUrl } from './api';
import type { HealthStatus, AutoSyncStatusResponse, SyncLedgerResponse, AgentGymTargetAgent } from './types';

export const App: React.FC = () => {
  const [themeMode, setThemeMode] = useState<'dark' | 'light'>('dark');
  const [currentView, setCurrentView] = useState<ViewType>('dashboard');
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // Shared state
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [autoSync, setAutoSync] = useState<AutoSyncStatusResponse | null>(null);
  const [ledger, setLedger] = useState<SyncLedgerResponse | null>(null);
  const [quickSyncing, setQuickSyncing] = useState(false);
  const [agentGymTarget, setAgentGymTarget] = useState<AgentGymTargetAgent | null>(null);

  const clearAgentGymTarget = useCallback(() => setAgentGymTarget(null), []);

  const theme = createAppTheme(themeMode);

  const fetchGlobalState = async () => {
    try {
      const [h, a, l] = await Promise.all([
        getHealth().catch(() => null),
        getAutoSyncStatus().catch(() => null),
        getSyncLedger().catch(() => null),
      ]);
      if (h) setHealth(h);
      if (a) setAutoSync(a);
      if (l) setLedger(l);
    } catch (e) {
      console.error('Error fetching global state:', e);
    }
  };

  useEffect(() => {
    fetchGlobalState();
    const interval = setInterval(fetchGlobalState, 15000);

    let es: EventSource | null = null;
    try {
      es = new EventSource(getEventsStreamUrl());
      es.onmessage = (event) => {
        try {
          const parsed = JSON.parse(event.data);
          if (
            parsed?.type &&
            parsed.type !== 'EVENT_TYPE_UNSPECIFIED'
          ) {
            fetchGlobalState();
          }
        } catch {
          // ignore malformed keepalive payloads
        }
      };
    } catch {
      // ignore if EventSource is unavailable
    }

    return () => {
      clearInterval(interval);
      es?.close();
    };
  }, []);

  const handleQuickSync = async () => {
    setQuickSyncing(true);
    try {
      await syncFoundry(true, false);
      await fetchGlobalState();
    } catch (e) {
      console.error(e);
    } finally {
      setQuickSyncing(false);
    }
  };

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <Box sx={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', backgroundColor: 'background.default' }}>
        {/* Option 1 Modern Top Navbar */}
        <Navbar
          currentView={currentView}
          onSelectView={(v) => setCurrentView(v)}
          onToggleSidebar={() => setSidebarOpen(true)}
          themeMode={themeMode}
          onToggleTheme={() => setThemeMode(themeMode === 'dark' ? 'light' : 'dark')}
          health={health}
          onRefreshHealth={fetchGlobalState}
        />

        {/* Slide-out Sidebar Drawer for All Modules */}
        <Sidebar
          open={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          currentView={currentView}
          onSelectView={(v) => setCurrentView(v)}
          autoSyncActive={autoSync?.enabled && autoSync?.status === 'running'}
        />

        {/* Main Content Area - Full Width Minimalist Portal */}
        <Box
          component="main"
          sx={{
            flexGrow: 1,
            width: '100%',
            p: { xs: 1.5, sm: 2, md: 3 },
          }}
        >
          {currentView === 'dashboard' && (
            <DashboardView
              health={health}
              autoSync={autoSync}
              ledger={ledger}
              onNavigate={(v) => setCurrentView(v)}
              onQuickSync={handleQuickSync}
              syncing={quickSyncing}
              onOptimizeInAgentGym={(target) => {
                setAgentGymTarget(target);
                setCurrentView('agentgym');
              }}
              onRefreshLedger={fetchGlobalState}
            />
          )}

          {currentView === 'observability' && <ObservabilityView />}
          {currentView === 'agentgym' && (
            <AgentGymView
              ledger={ledger}
              initialAgent={agentGymTarget}
              onClearInitialAgent={clearAgentGymTarget}
              onRefreshLedger={fetchGlobalState}
            />
          )}
          {currentView === 'foundry' && <FoundrySyncView />}
          {currentView === 'store' && <StoreView />}
          {currentView === 'routing' && <RoutingView />}
          {currentView === 'search' && <SearchView />}
          {currentView === 'naming' && <NamingView />}
          {currentView === 'signing' && <SigningView />}
          {currentView === 'events' && <EventsView />}
        </Box>
      </Box>
    </ThemeProvider>
  );
};

export default App;
