import React, { useState } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Grid,
  Button,
  TextField,
  Alert,
  CircularProgress,
  IconButton,
  Tooltip,
} from '@mui/material';
import BadgeIcon from '@mui/icons-material/Badge';
import VerifiedIcon from '@mui/icons-material/Verified';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import { resolveName, getVerificationInfo } from '../api';

export const NamingView: React.FC = () => {
  // Resolve
  const [resolveNameInput, setResolveNameInput] = useState('');
  const [resolveVersionInput, setResolveVersionInput] = useState('');
  const [resolvedCid, setResolvedCid] = useState<string | null>(null);
  const [resolveLoading, setResolveLoading] = useState(false);
  const [resolveError, setResolveError] = useState<string | null>(null);

  // Verification Info
  const [verNameInput, setVerNameInput] = useState('');
  const [verVersionInput, setVerVersionInput] = useState('');
  const [verInfo, setVerInfo] = useState<any | null>(null);
  const [verLoading, setVerLoading] = useState(false);
  const [verError, setVerError] = useState<string | null>(null);

  const handleResolve = async () => {
    if (!resolveNameInput.trim()) return;
    setResolveLoading(true);
    setResolveError(null);
    setResolvedCid(null);
    try {
      const res = await resolveName(resolveNameInput.trim(), resolveVersionInput.trim() || undefined);
      setResolvedCid(res.cid);
    } catch (e: any) {
      setResolveError(e.response?.data?.detail || 'Failed to resolve agent name.');
    } finally {
      setResolveLoading(false);
    }
  };

  const handleGetVerificationInfo = async () => {
    if (!verNameInput.trim()) return;
    setVerLoading(true);
    setVerError(null);
    setVerInfo(null);
    try {
      const res = await getVerificationInfo(verNameInput.trim(), verVersionInput.trim() || undefined);
      setVerInfo(res.info);
    } catch (e: any) {
      setVerError(e.response?.data?.detail || 'Failed to get verification info.');
    } finally {
      setVerLoading(false);
    }
  };

  return (
    <Box>
      <Box sx={{ mb: 3 }}>
        <Typography variant="h5" gutterBottom sx={{ fontWeight: 700 }}>
          Naming & Identity Service
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Resolve human-readable agent names and semantic versions to cryptographic CIDs, and inspect identity verification metadata.
        </Typography>
      </Box>

      <Grid container spacing={3}>
        {/* Resolve Name to CID */}
        <Grid size={{ xs: 12, md: 6 }}>
          <Card sx={{ height: '100%' }}>
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
                <BadgeIcon color="primary" />
                <Typography variant="h6" sx={{ fontWeight: 700 }}>
                  Resolve Agent Name to CID
                </Typography>
              </Box>

              <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
                Query the Directory's naming authority to resolve a package name and version into its immutable CID.
              </Typography>

              {resolveError && <Alert severity="error" sx={{ mb: 2 }}>{resolveError}</Alert>}

              <TextField
                fullWidth
                size="small"
                label="Agent Name"
                placeholder="e.g. code-review-agent"
                value={resolveNameInput}
                onChange={(e) => setResolveNameInput(e.target.value)}
                sx={{ mb: 2 }}
              />

              <TextField
                fullWidth
                size="small"
                label="Version (Optional)"
                placeholder="e.g. 1.0.0"
                value={resolveVersionInput}
                onChange={(e) => setResolveVersionInput(e.target.value)}
                sx={{ mb: 3 }}
              />

              <Button
                variant="contained"
                onClick={handleResolve}
                disabled={resolveLoading || !resolveNameInput.trim()}
                startIcon={resolveLoading ? <CircularProgress size={16} color="inherit" /> : <BadgeIcon />}
                sx={{ mb: 3 }}
              >
                Resolve Name
              </Button>

              {resolvedCid && (
                <Alert severity="success">
                  <Typography variant="subtitle2" gutterBottom sx={{ fontWeight: 700 }}>
                    Resolved Content Identifier:
                  </Typography>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                    <code style={{ fontSize: '0.85rem' }}>{resolvedCid}</code>
                    <Tooltip title="Copy CID">
                      <IconButton size="small" onClick={() => navigator.clipboard.writeText(resolvedCid)}>
                        <ContentCopyIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  </Box>
                </Alert>
              )}
            </CardContent>
          </Card>
        </Grid>

        {/* Verification Info */}
        <Grid size={{ xs: 12, md: 6 }}>
          <Card sx={{ height: '100%' }}>
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
                <VerifiedIcon color="secondary" />
                <Typography variant="h6" sx={{ fontWeight: 700 }}>
                  Verification Info & Signature
                </Typography>
              </Box>

              <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
                Fetch cryptographic attestations, signing identities, and SPIFFE / OIDC verification metadata.
              </Typography>

              {verError && <Alert severity="error" sx={{ mb: 2 }}>{verError}</Alert>}

              <TextField
                fullWidth
                size="small"
                label="Agent Name"
                placeholder="e.g. my-agent"
                value={verNameInput}
                onChange={(e) => setVerNameInput(e.target.value)}
                sx={{ mb: 2 }}
              />

              <TextField
                fullWidth
                size="small"
                label="Version (Optional)"
                placeholder="e.g. 1.0.0"
                value={verVersionInput}
                onChange={(e) => setVerVersionInput(e.target.value)}
                sx={{ mb: 3 }}
              />

              <Button
                variant="contained"
                color="secondary"
                onClick={handleGetVerificationInfo}
                disabled={verLoading || !verNameInput.trim()}
                startIcon={verLoading ? <CircularProgress size={16} color="inherit" /> : <VerifiedIcon />}
                sx={{ mb: 3 }}
              >
                Inspect Verification
              </Button>

              {verInfo && (
                <Box
                  sx={{
                    p: 2,
                    borderRadius: 1,
                    backgroundColor: (theme) =>
                      theme.palette.mode === 'dark' ? '#0f172a' : '#f8fafc',
                    overflowX: 'auto',
                  }}
                >
                  <pre style={{ margin: 0, fontSize: '0.85rem' }}>
                    {JSON.stringify(verInfo, null, 2)}
                  </pre>
                </Box>
              )}
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
};
