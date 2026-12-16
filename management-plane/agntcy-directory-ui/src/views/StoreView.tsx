import React, { useState } from 'react';
import {
  Box,
  Typography,
  Tabs,
  Tab,
  Card,
  CardContent,
  Button,
  TextField,
  Alert,
  CircularProgress,
  IconButton,
  Tooltip,
  Divider,
} from '@mui/material';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import DeleteIcon from '@mui/icons-material/Delete';
import {
  pushRecords,
  pullRecords,
  lookupRecords,
  deleteRecords,
  pushReferrers,
  pullReferrers,
  deleteReferrer,
} from '../api';

const DEFAULT_OASF_TEMPLATE = {
  name: '',
  version: 'v1.0.0',
  schema_version: '1.1.0',
  description: '',
  authors: [],
  skills: [],
  locators: [],
  domains: [],
  annotations: {},
};

export const StoreView: React.FC = () => {
  const [activeTab, setActiveTab] = useState(0);

  // Push Tab
  const [pushJson, setPushJson] = useState(JSON.stringify(DEFAULT_OASF_TEMPLATE, null, 2));
  const [pushedCids, setPushedCids] = useState<string[]>([]);
  const [pushLoading, setPushLoading] = useState(false);
  const [pushError, setPushError] = useState<string | null>(null);

  // Pull Tab
  const [pullCidInput, setPullCidInput] = useState('');
  const [pulledRecords, setPulledRecords] = useState<any[] | null>(null);
  const [pullLoading, setPullLoading] = useState(false);
  const [pullError, setPullError] = useState<string | null>(null);

  // Lookup Tab
  const [lookupCidInput, setLookupCidInput] = useState('');
  const [lookupMetas, setLookupMetas] = useState<any[] | null>(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [lookupError, setLookupError] = useState<string | null>(null);

  // Delete Tab
  const [deleteCidInput, setDeleteCidInput] = useState('');
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [deleteSuccess, setDeleteSuccess] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  // Referrers Tab
  const [refCid, setRefCid] = useState('');
  const [refType, setRefType] = useState('application/vnd.cyclonedx+json');
  const [refData, setRefData] = useState('{\n  "vulnerabilities": 0,\n  "status": "APPROVED"\n}');
  const [refPushLoading, setRefPushLoading] = useState(false);
  const [refPushResult, setRefPushResult] = useState<any | null>(null);
  const [refPushError, setRefPushError] = useState<string | null>(null);

  const [refPullCid, setRefPullCid] = useState('');
  const [refPulledItems, setRefPulledItems] = useState<any[] | null>(null);
  const [refPullLoading, setRefPullLoading] = useState(false);
  const [refPullError, setRefPullError] = useState<string | null>(null);

  const [refDeleteCid, setRefDeleteCid] = useState('');
  const [refDeleteType, setRefDeleteType] = useState('');
  const [refDeleteLoading, setRefDeleteLoading] = useState(false);
  const [refDeleteSuccess, setRefDeleteSuccess] = useState<string | null>(null);
  const [refDeleteError, setRefDeleteError] = useState<string | null>(null);

  const handlePushReferrer = async () => {
    if (!refCid.trim()) return;
    setRefPushLoading(true);
    setRefPushError(null);
    setRefPushResult(null);
    try {
      const dataObj = JSON.parse(refData);
      const res = await pushReferrers([
        {
          cid: refCid.trim(),
          type: refType.trim(),
          data: dataObj,
          annotations: { env: 'production' },
        },
      ]);
      setRefPushResult(res);
    } catch (e: any) {
      setRefPushError(e?.response?.data?.detail || e.message || 'Failed to push referrer');
    } finally {
      setRefPushLoading(false);
    }
  };

  const handlePullReferrers = async () => {
    if (!refPullCid.trim()) return;
    setRefPullLoading(true);
    setRefPullError(null);
    setRefPulledItems(null);
    try {
      const res = await pullReferrers([{ cid: refPullCid.trim(), referrer_type: refType.trim() }]);
      setRefPulledItems(res.results || []);
    } catch (e: any) {
      setRefPullError(e?.response?.data?.detail || e.message || 'Failed to pull referrers');
    } finally {
      setRefPullLoading(false);
    }
  };

  const handleDeleteReferrer = async () => {
    if (!refDeleteCid.trim()) return;
    setRefDeleteLoading(true);
    setRefDeleteError(null);
    setRefDeleteSuccess(null);
    try {
      await deleteReferrer(refDeleteCid.trim(), refDeleteType.trim() || undefined);
      setRefDeleteSuccess(`Referrer deleted for CID ${refDeleteCid.trim()}`);
    } catch (e: any) {
      setRefDeleteError(e?.response?.data?.detail || e.message || 'Failed to delete referrer');
    } finally {
      setRefDeleteLoading(false);
    }
  };

  const handlePush = async () => {
    setPushLoading(true);
    setPushError(null);
    setPushedCids([]);
    try {
      const parsed = JSON.parse(pushJson);
      const recordsArray = Array.isArray(parsed) ? parsed : [parsed];
      const res = await pushRecords(recordsArray);
      setPushedCids(res.cids);
    } catch (e: any) {
      setPushError(e.message || e.response?.data?.detail || 'Failed to push records.');
    } finally {
      setPushLoading(false);
    }
  };

  const handlePull = async () => {
    if (!pullCidInput.trim()) return;
    setPullLoading(true);
    setPullError(null);
    setPulledRecords(null);
    try {
      const cids = pullCidInput.split(',').map((c) => c.trim()).filter(Boolean);
      const res = await pullRecords(cids);
      setPulledRecords(res.records);
    } catch (e: any) {
      setPullError(e.response?.data?.detail || 'Failed to pull records.');
    } finally {
      setPullLoading(false);
    }
  };

  const handleLookup = async () => {
    if (!lookupCidInput.trim()) return;
    setLookupLoading(true);
    setLookupError(null);
    setLookupMetas(null);
    try {
      const cids = lookupCidInput.split(',').map((c) => c.trim()).filter(Boolean);
      const res = await lookupRecords(cids);
      setLookupMetas(res.metadatas);
    } catch (e: any) {
      setLookupError(e.response?.data?.detail || 'Failed to lookup metadata.');
    } finally {
      setLookupLoading(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteCidInput.trim()) return;
    setDeleteLoading(true);
    setDeleteError(null);
    setDeleteSuccess(null);
    try {
      const cids = deleteCidInput.split(',').map((c) => c.trim()).filter(Boolean);
      await deleteRecords(cids);
      setDeleteSuccess(`Successfully deleted ${cids.length} record(s) from store.`);
      setDeleteCidInput('');
    } catch (e: any) {
      setDeleteError(e.response?.data?.detail || 'Failed to delete records.');
    } finally {
      setDeleteLoading(false);
    }
  };

  return (
    <Box>
      <Box sx={{ mb: 3 }}>
        <Typography variant="h5" gutterBottom sx={{ fontWeight: 700 }}>
          Store & OASF Records
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Store, retrieve, and inspect Open Agent Semantic Framework (OASF) agent definitions in the content-addressable Directory store.
        </Typography>
      </Box>

      <Tabs
        value={activeTab}
        onChange={(_, val) => setActiveTab(val)}
        sx={{ mb: 3, borderBottom: 1, borderColor: 'divider' }}
      >
        <Tab label="Push Record" />
        <Tab label="Pull Record by CID" />
        <Tab label="Lookup Metadata" />
        <Tab label="Delete Record" />
        <Tab label="Referrers & SBOM" />
      </Tabs>

      {/* Tab 0: Push */}
      {activeTab === 0 && (
        <Card>
          <CardContent>
            <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
              Push OASF Record
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              Paste an OASF-compliant JSON dictionary. It will be serialized to a protobuf record, stored, and assigned a cryptographic CID.
            </Typography>

            {pushError && <Alert severity="error" sx={{ mb: 2 }}>{pushError}</Alert>}

            <TextField
              fullWidth
              multiline
              rows={14}
              value={pushJson}
              onChange={(e) => setPushJson(e.target.value)}
              variant="outlined"
              sx={{
                mb: 2,
                fontFamily: 'monospace',
                '& textarea': { fontFamily: 'monospace', fontSize: '0.85rem' },
              }}
            />

            <Button
              variant="contained"
              startIcon={pushLoading ? <CircularProgress size={16} color="inherit" /> : <PlayArrowIcon />}
              onClick={handlePush}
              disabled={pushLoading}
            >
              Push to Store
            </Button>

            {pushedCids.length > 0 && (
              <Alert severity="success" sx={{ mt: 3 }}>
                <Typography variant="subtitle2" sx={{ fontWeight: 700 }}>
                  Record Pushed Successfully!
                </Typography>
                {pushedCids.map((cid) => (
                  <Box key={cid} sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 0.5 }}>
                    <code style={{ fontSize: '0.9rem' }}>{cid}</code>
                    <Tooltip title="Copy CID">
                      <IconButton size="small" onClick={() => navigator.clipboard.writeText(cid)}>
                        <ContentCopyIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  </Box>
                ))}
              </Alert>
            )}
          </CardContent>
        </Card>
      )}

      {/* Tab 1: Pull */}
      {activeTab === 1 && (
        <Card>
          <CardContent>
            <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
              Pull Record by CID
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              Download the full content of one or more records stored under their content-addressable CIDs (comma-separated).
            </Typography>

            {pullError && <Alert severity="error" sx={{ mb: 2 }}>{pullError}</Alert>}

            <Box sx={{ display: 'flex', gap: 1.5, mb: 3 }}>
              <TextField
                fullWidth
                size="small"
                label="CID(s)"
                placeholder="bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"
                value={pullCidInput}
                onChange={(e) => setPullCidInput(e.target.value)}
              />
              <Button
                variant="contained"
                onClick={handlePull}
                disabled={pullLoading || !pullCidInput.trim()}
              >
                {pullLoading ? 'Pulling…' : 'Pull'}
              </Button>
            </Box>

            {pulledRecords && (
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
                  {JSON.stringify(pulledRecords, null, 2)}
                </pre>
              </Box>
            )}
          </CardContent>
        </Card>
      )}

      {/* Tab 2: Lookup */}
      {activeTab === 2 && (
        <Card>
          <CardContent>
            <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
              Lookup Metadata
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              Inspect record headers and metadata without downloading full payload data.
            </Typography>

            {lookupError && <Alert severity="error" sx={{ mb: 2 }}>{lookupError}</Alert>}

            <Box sx={{ display: 'flex', gap: 1.5, mb: 3 }}>
              <TextField
                fullWidth
                size="small"
                label="CID(s)"
                placeholder="bafy..."
                value={lookupCidInput}
                onChange={(e) => setLookupCidInput(e.target.value)}
              />
              <Button
                variant="contained"
                onClick={handleLookup}
                disabled={lookupLoading || !lookupCidInput.trim()}
              >
                {lookupLoading ? 'Looking up…' : 'Lookup'}
              </Button>
            </Box>

            {lookupMetas && (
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
                  {JSON.stringify(lookupMetas, null, 2)}
                </pre>
              </Box>
            )}
          </CardContent>
        </Card>
      )}

      {/* Tab 3: Delete */}
      {activeTab === 3 && (
        <Card>
          <CardContent>
            <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
              Delete Record
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              Permanently remove records from the Directory store by CID.
            </Typography>

            {deleteError && <Alert severity="error" sx={{ mb: 2 }}>{deleteError}</Alert>}
            {deleteSuccess && <Alert severity="success" sx={{ mb: 2 }}>{deleteSuccess}</Alert>}

            <Box sx={{ display: 'flex', gap: 1.5, mb: 3 }}>
              <TextField
                fullWidth
                size="small"
                label="CID(s) to Delete"
                placeholder="bafy..."
                value={deleteCidInput}
                onChange={(e) => setDeleteCidInput(e.target.value)}
              />
              <Button
                variant="contained"
                color="error"
                startIcon={<DeleteIcon />}
                onClick={handleDelete}
                disabled={deleteLoading || !deleteCidInput.trim()}
              >
                {deleteLoading ? 'Deleting…' : 'Delete'}
              </Button>
            </Box>
          </CardContent>
        </Card>
      )}

      {/* Tab 4: Referrers & SBOM */}
      {activeTab === 4 && (
        <Card>
          <CardContent>
            <Typography variant="subtitle1" gutterBottom sx={{ fontWeight: 700 }}>
              Attach & Pull Referrers (SBOM, Attestation, Signatures)
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              Associate auxiliary metadata (such as Software Bill of Materials or supply-chain attestations) with an existing CID.
            </Typography>

            {refPushError && <Alert severity="error" sx={{ mb: 2 }}>{refPushError}</Alert>}
            {refPushResult && (
              <Alert severity="success" sx={{ mb: 2 }}>
                Referrer successfully attached to CID!
              </Alert>
            )}

            <TextField
              fullWidth
              size="small"
              label="Target Record CID"
              placeholder="bafy2bzace..."
              value={refCid}
              onChange={(e) => setRefCid(e.target.value)}
              sx={{ mb: 2 }}
            />

            <TextField
              fullWidth
              size="small"
              label="Referrer Type"
              placeholder="application/vnd.cyclonedx+json"
              value={refType}
              onChange={(e) => setRefType(e.target.value)}
              sx={{ mb: 2 }}
            />

            <TextField
              fullWidth
              multiline
              rows={4}
              label="Referrer JSON Data"
              value={refData}
              onChange={(e) => setRefData(e.target.value)}
              sx={{ mb: 2, '& textarea': { fontFamily: 'monospace', fontSize: '0.85rem' } }}
            />

            <Button
              variant="contained"
              onClick={handlePushReferrer}
              disabled={refPushLoading || !refCid.trim()}
              sx={{ mb: 4 }}
            >
              {refPushLoading ? 'Attaching…' : 'Attach Referrer'}
            </Button>

            <Divider sx={{ my: 3 }} />

            <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1 }}>
              Pull Referrers for CID
            </Typography>
            {refPullError && <Alert severity="error" sx={{ mb: 2 }}>{refPullError}</Alert>}
            <Box sx={{ display: 'flex', gap: 1.5, mb: 2 }}>
              <TextField
                fullWidth
                size="small"
                label="CID to Query"
                placeholder="bafy2bzace..."
                value={refPullCid}
                onChange={(e) => setRefPullCid(e.target.value)}
              />
              <Button
                variant="outlined"
                onClick={handlePullReferrers}
                disabled={refPullLoading || !refPullCid.trim()}
              >
                {refPullLoading ? 'Querying…' : 'Pull Referrers'}
              </Button>
            </Box>

            {refPulledItems && (
              <Box sx={{ mt: 2, p: 2, bgcolor: 'background.default', borderRadius: 1 }}>
                <pre style={{ margin: 0, fontSize: '0.82rem', fontFamily: 'monospace' }}>
                  {JSON.stringify(refPulledItems, null, 2)}
                </pre>
              </Box>
            )}

            <Divider sx={{ my: 3 }} />

            <Typography variant="subtitle2" sx={{ fontWeight: 700, mb: 1, color: 'error.main' }}>
              Delete Referrer for CID
            </Typography>
            {refDeleteError && <Alert severity="error" sx={{ mb: 2 }}>{refDeleteError}</Alert>}
            {refDeleteSuccess && <Alert severity="success" sx={{ mb: 2 }}>{refDeleteSuccess}</Alert>}
            <Box sx={{ display: 'flex', flexDirection: { xs: 'column', md: 'row' }, gap: 1.5, mb: 2 }}>
              <TextField
                fullWidth
                size="small"
                label="CID to Remove Referrer From"
                placeholder="bafy2bzace..."
                value={refDeleteCid}
                onChange={(e) => setRefDeleteCid(e.target.value)}
              />
              <TextField
                fullWidth
                size="small"
                label="Referrer Type (optional)"
                placeholder="application/vnd.cyclonedx+json"
                value={refDeleteType}
                onChange={(e) => setRefDeleteType(e.target.value)}
              />
              <Button
                variant="outlined"
                color="error"
                onClick={handleDeleteReferrer}
                disabled={refDeleteLoading || !refDeleteCid.trim()}
                sx={{ flexShrink: 0 }}
              >
                {refDeleteLoading ? 'Deleting…' : 'Delete Referrer'}
              </Button>
            </Box>
          </CardContent>
        </Card>
      )}
    </Box>
  );
};
