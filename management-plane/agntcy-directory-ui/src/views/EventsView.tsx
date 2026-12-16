import React, { useState, useEffect, useRef } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Button,
  Chip,
  IconButton,
  Tooltip,
} from '@mui/material';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import PauseIcon from '@mui/icons-material/Pause';
import DeleteIcon from '@mui/icons-material/Delete';
import StreamIcon from '@mui/icons-material/Stream';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import { getEventsStreamUrl } from '../api';

interface EventItem {
  id: string;
  time: string;
  data: any;
}

export const EventsView: React.FC = () => {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [connected, setConnected] = useState(false);
  const [paused, setPaused] = useState(false);
  const eventSourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    const url = getEventsStreamUrl();
    const es = new EventSource(url);
    eventSourceRef.current = es;

    es.onopen = () => {
      setConnected(true);
    };

    es.onmessage = (e) => {
      if (paused) return;
      try {
        const parsed = JSON.parse(e.data);
        const item: EventItem = {
          id: Math.random().toString(36).substring(7),
          time: new Date().toLocaleTimeString(),
          data: parsed,
        };
        setEvents((prev) => [item, ...prev.slice(0, 99)]);
      } catch (err) {
        console.error('Error parsing SSE event:', err);
      }
    };

    es.onerror = () => {
      setConnected(false);
    };

    return () => {
      es.close();
    };
  }, [paused]);

  const handleClear = () => {
    setEvents([]);
  };

  return (
    <Box>
      <Box sx={{ mb: 3 }}>
        <Typography variant="h5" gutterBottom sx={{ fontWeight: 700 }}>
          Directory Real-Time Event Stream (SSE)
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Server-Sent Events streaming live Directory changes, publications, routing updates, and mutations.
        </Typography>
      </Box>

      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Box
            sx={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: 2,
              mb: 2,
            }}
          >
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
              <StreamIcon color={connected ? 'success' : 'disabled'} />
              <Typography variant="h6" sx={{ fontWeight: 700 }}>
                Live Event Console
              </Typography>
              <Chip
                label={connected ? 'CONNECTED (STREAMING)' : 'DISCONNECTED'}
                color={connected ? 'success' : 'default'}
                size="small"
                sx={{ fontWeight: 700 }}
              />
            </Box>

            <Box sx={{ display: 'flex', gap: 1 }}>
              <Button
                variant="outlined"
                size="small"
                startIcon={paused ? <PlayArrowIcon /> : <PauseIcon />}
                onClick={() => setPaused(!paused)}
              >
                {paused ? 'Resume Stream' : 'Pause Stream'}
              </Button>
              <Button
                variant="outlined"
                size="small"
                color="error"
                startIcon={<DeleteIcon />}
                onClick={handleClear}
                disabled={events.length === 0}
              >
                Clear Log
              </Button>
            </Box>
          </Box>

          <Box
            sx={{
              p: 2,
              borderRadius: 2,
              backgroundColor: (theme) =>
                theme.palette.mode === 'dark' ? '#090d16' : '#f1f5f9',
              border: '1px solid rgba(255,255,255,0.06)',
              minHeight: 400,
              maxHeight: 600,
              overflowY: 'auto',
              fontFamily: 'monospace',
            }}
          >
            {events.length === 0 ? (
              <Box
                sx={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  height: 360,
                  color: 'text.secondary',
                }}
              >
                <Typography variant="body2" color="text.secondary">
                  {connected
                    ? 'Listening for events from /events/listen… (Trigger an action in Store, Routing, or Foundry Sync to see events live)'
                    : 'Connecting to Directory event stream…'}
                </Typography>
              </Box>
            ) : (
              events.map((ev) => (
                <Box
                  key={ev.id}
                  sx={{
                    mb: 1.5,
                    p: 1.5,
                    borderRadius: 1,
                    backgroundColor: (theme) =>
                      theme.palette.mode === 'dark' ? '#131b2e' : '#ffffff',
                    border: '1px solid rgba(255,255,255,0.04)',
                  }}
                >
                  <Box
                    sx={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      mb: 0.5,
                    }}
                  >
                    <Chip label={ev.time} size="small" variant="outlined" sx={{ fontSize: '0.75rem' }} />
                    <Tooltip title="Copy event JSON">
                      <IconButton
                        size="small"
                        onClick={() => navigator.clipboard.writeText(JSON.stringify(ev.data, null, 2))}
                      >
                        <ContentCopyIcon sx={{ fontSize: 14 }} />
                      </IconButton>
                    </Tooltip>
                  </Box>
                  <pre style={{ margin: 0, fontSize: '0.8rem', whiteSpace: 'pre-wrap' }}>
                    {JSON.stringify(ev.data, null, 2)}
                  </pre>
                </Box>
              ))
            )}
          </Box>
        </CardContent>
      </Card>
    </Box>
  );
};
