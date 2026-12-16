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
} from '@mui/material';
import LockIcon from '@mui/icons-material/Lock';
import VerifiedUserIcon from '@mui/icons-material/VerifiedUser';
import { signRecord, verifyRecord } from '../api';

export const SigningView: React.FC = () => {
  // Sign
  const [signCid, setSignCid] = useState('');
  const [signLoading, setSignLoading] = useState(false);
  const [signSuccess, setSignSuccess] = useState<string | null>(null);
  const [signError, setSignError] = useState<string | null>(null);

  // Verify
  const [verifyCid, setVerifyCid] = useState('');
  const [verifyLoading, setVerifyLoading] = useState(false);
  const [verifyResult, setVerifyResult] = useState<boolean | null>(null);
  const [verifyError, setVerifyError] = useState<string | null>(null);

  const handleSign = async () => {
    if (!signCid.trim()) return;
    setSignLoading(true);
    setSignError(null);
    setSignSuccess(null);
    try {
      await signRecord(signCid.trim());
      setSignSuccess(`Record ${signCid.trim()} signed successfully via dirctl.`);
    } catch (e: any) {
      setSignError(
        e.response?.data?.detail ||
          'Signing failed. Ensure the dirctl CLI binary is installed and DIRCTL_PATH is configured.'
      );
    } finally {
      setSignLoading(false);
    }
  };

  const handleVerify = async () => {
    if (!verifyCid.trim()) return;
    setVerifyLoading(true);
    setVerifyError(null);
    setVerifyResult(null);
    try {
      const res = await verifyRecord(verifyCid.trim());
      setVerifyResult(res.valid);
    } catch (e: any) {
      setVerifyError(e.response?.data?.detail || 'Signature verification failed.');
    } finally {
      setVerifyLoading(false);
    }
  };

  return (
    <Box>
      <Box sx={{ mb: 3 }}>
        <Typography variant="h5" gutterBottom sx={{ fontWeight: 700 }}>
          Cryptographic Signing & Verification
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Sign records locally using the dirctl CLI binary and verify cryptographic signatures remotely over gRPC.
        </Typography>
      </Box>

      <Grid container spacing={3}>
        {/* Sign */}
        <Grid size={{ xs: 12, md: 6 }}>
          <Card sx={{ height: '100%' }}>
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
                <LockIcon color="primary" />
                <Typography variant="h6" sx={{ fontWeight: 700 }}>
                  Sign Record Locally
                </Typography>
              </Box>

              <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
                Signs the record CID using your configured local key material or OIDC identity via the <code>dirctl</code> CLI.
              </Typography>

              {signError && <Alert severity="error" sx={{ mb: 2 }}>{signError}</Alert>}
              {signSuccess && <Alert severity="success" sx={{ mb: 2 }}>{signSuccess}</Alert>}

              <TextField
                fullWidth
                size="small"
                label="Record CID to Sign"
                placeholder="bafy..."
                value={signCid}
                onChange={(e) => setSignCid(e.target.value)}
                sx={{ mb: 3 }}
              />

              <Button
                variant="contained"
                onClick={handleSign}
                disabled={signLoading || !signCid.trim()}
                startIcon={signLoading ? <CircularProgress size={16} color="inherit" /> : <LockIcon />}
              >
                Sign Record
              </Button>
            </CardContent>
          </Card>
        </Grid>

        {/* Verify */}
        <Grid size={{ xs: 12, md: 6 }}>
          <Card sx={{ height: '100%' }}>
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
                <VerifiedUserIcon color="secondary" />
                <Typography variant="h6" sx={{ fontWeight: 700 }}>
                  Verify Signature via gRPC
                </Typography>
              </Box>

              <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
                Validates whether the record referenced by CID has a trusted signature and has not been tampered with.
              </Typography>

              {verifyError && <Alert severity="error" sx={{ mb: 2 }}>{verifyError}</Alert>}

              <TextField
                fullWidth
                size="small"
                label="Record CID to Verify"
                placeholder="bafy..."
                value={verifyCid}
                onChange={(e) => setVerifyCid(e.target.value)}
                sx={{ mb: 3 }}
              />

              <Button
                variant="contained"
                color="secondary"
                onClick={handleVerify}
                disabled={verifyLoading || !verifyCid.trim()}
                startIcon={verifyLoading ? <CircularProgress size={16} color="inherit" /> : <VerifiedUserIcon />}
                sx={{ mb: 3 }}
              >
                Verify Signature
              </Button>

              {verifyResult !== null && (
                <Alert severity={verifyResult ? 'success' : 'error'}>
                  <strong>Signature Status:</strong> {verifyResult ? 'VALID (Trusted signature verified)' : 'INVALID or Unsigned'}
                </Alert>
              )}
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
};
